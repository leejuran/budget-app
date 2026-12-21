"""decorators.py 테스트."""

import io
import logging
import unittest
from contextlib import redirect_stderr

from budget_app.decorators import EXIT_ERROR, EXIT_OK, EXIT_UNEXPECTED, handle_errors, timed
from budget_app.models import AppError


class DecoratorTest(unittest.TestCase):
    def test_ok_passthrough(self):
        @handle_errors
        def cmd() -> int:
            return EXIT_OK

        self.assertEqual(cmd(), 0)
        self.assertEqual(cmd.__name__, "cmd")  # functools.wraps로 이름 유지

    def test_app_error_prints_cause_and_hint(self):
        @handle_errors
        def cmd() -> int:
            raise AppError("없는 거래입니다: TX-1", "list로 확인하세요.")

        buf = io.StringIO()
        with redirect_stderr(buf):
            code = cmd()
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("[오류] 없는 거래입니다", buf.getvalue())
        self.assertIn("[힌트] list로 확인하세요.", buf.getvalue())

    def test_unexpected_error_no_traceback(self):
        @handle_errors
        def cmd() -> int:
            return 1 // 0

        buf = io.StringIO()
        logging.getLogger("budget_app").disabled = True
        try:
            with redirect_stderr(buf):
                code = cmd()
        finally:
            logging.getLogger("budget_app").disabled = False
        self.assertEqual(code, EXIT_UNEXPECTED)
        self.assertNotIn("Traceback", buf.getvalue())
        self.assertIn("ZeroDivisionError", buf.getvalue())

    def test_timed_logs(self):
        @timed
        def cmd() -> int:
            return 0

        with self.assertLogs("budget_app", level="INFO") as logs:
            self.assertEqual(cmd(), 0)
        self.assertIn("cmd 실행", logs.output[0])


if __name__ == "__main__":
    unittest.main()
