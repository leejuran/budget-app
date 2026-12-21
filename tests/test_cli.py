"""cli.py 통합 테스트: 실제 명령처럼 main(argv)를 불러 출력과 종료 코드를 확인한다."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from budget_app.cli import main
from budget_app.formatters import display_width, format_table


def run(argv, stdin_lines=()):
    out, err = io.StringIO(), io.StringIO()
    with patch("builtins.input", side_effect=list(stdin_lines)), redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def cmd(self, *argv, stdin=()):
        return run(["-data-dir", self.dir, *argv], stdin)

    def test_add_reasks_until_valid(self):
        code, out, _ = self.cmd("add", stdin=["2024-13-40", "2024-01-15", "expense", "pet", "food", "0", "15000", "점심", "meal"])
        self.assertEqual(code, 0)
        self.assertIn("[오류] 존재하지 않는 날짜", out)
        self.assertIn("[오류] 등록되지 않은 카테고리", out)
        self.assertIn("[저장 완료] id=TX-000001", out)

    def test_flow_and_exit_codes(self):
        self.cmd("add", stdin=["2024-01-15", "expense", "food", "15000", "", ""])
        code, out, _ = self.cmd("list", "--limit", "5")
        self.assertEqual(code, 0)
        self.assertIn("TX-000001", out)

        code, out, _ = self.cmd("budget", "set", "-month", "2024-01", "-amount", "10000")
        self.assertIn("[저장 완료]", out)
        code, out, _ = self.cmd("summary", "-month", "2024-01")
        self.assertIn("[경고]", out)

        code, _, err = self.cmd("delete", "-id", "TX-999999")
        self.assertNotEqual(code, 0)
        self.assertIn("[힌트]", err)
        self.assertNotIn("Traceback", err)

    def test_data_dir_after_command(self):
        code, out, _ = run(["category", "list", "-data-dir", self.dir])
        self.assertEqual(code, 0)
        self.assertIn("- food", out)
        self.assertTrue((Path(self.dir) / "categories.jsonl").exists())

    def test_option_error_in_korean(self):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as ctx, redirect_stderr(err):
            main(["-data-dir", self.dir, "list", "-limit", "abc"])
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("[오류]", err.getvalue())
        self.assertIn("[힌트]", err.getvalue())

    def test_directory_path_is_user_error(self):
        code, _, err = self.cmd("export", "-out", self.dir, "-month", "2024-01")
        self.assertEqual(code, 1)
        self.assertIn("폴더입니다", err)

    def test_three_files_created(self):
        self.cmd("category", "list")
        names = {p.name for p in Path(self.dir).iterdir()}
        self.assertTrue({"transactions.jsonl", "categories.jsonl", "budgets.jsonl"} <= names)

    def test_help_exits_zero(self):
        with self.assertRaises(SystemExit) as ctx, redirect_stdout(io.StringIO()):
            main(["list", "-help"])
        self.assertEqual(ctx.exception.code, 0)


class FormatterTest(unittest.TestCase):
    def test_korean_width(self):
        self.assertEqual(display_width("점심"), 4)
        table = format_table(["memo", "n"], [["점심", "1"], ["x", "22"]])
        rows = [line for i, line in enumerate(table.splitlines()) if i != 1]
        # 한글이 있어도 두 번째 칸('|' 위치)이 화면에서 같은 자리에 온다
        bars = {display_width(r.split("|")[0]) for r in rows}
        self.assertEqual(len(bars), 1)


if __name__ == "__main__":
    unittest.main()
