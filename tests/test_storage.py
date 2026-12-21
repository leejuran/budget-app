"""storage.py 테스트. 임시 폴더에서만 파일을 만들고 지운다."""

import tempfile
import types
import unittest
from dataclasses import replace
from pathlib import Path

from budget_app.models import Budget, Transaction
from budget_app.storage import (
    BudgetStore,
    CategoryStore,
    StorageError,
    TransactionRepository,
    iter_jsonl,
    rewrite_jsonl,
)


def make_tx(n: int, date: str = "2024-01-15", amount: int = 1000) -> Transaction:
    return Transaction(f"TX-{n:06d}", "expense", date, amount, "food", f"memo{n}")


class StorageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.repo = TransactionRepository(self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def test_iter_is_generator(self):
        self.assertIsInstance(self.repo.iter_all(), types.GeneratorType)
        self.assertEqual(list(self.repo.iter_all()), [])  # 파일이 없어도 오류 없이 빈 결과

    def test_add_get_next_id(self):
        self.assertEqual(self.repo.next_id(), "TX-000001")
        self.repo.add(make_tx(1))
        self.repo.add(make_tx(2))
        self.assertEqual(self.repo.next_id(), "TX-000003")
        self.assertEqual(self.repo.get("TX-000002").memo, "memo2")
        self.assertIsNone(self.repo.get("TX-999999"))

    def test_id_not_reused_after_delete(self):
        self.repo.add(make_tx(1))
        self.repo.add(make_tx(2))
        self.repo.delete("TX-000002")
        self.assertEqual(self.repo.next_id(), "TX-000003")

    def test_update_and_delete(self):
        for n in (1, 2, 3):
            self.repo.add(make_tx(n))
        updated = self.repo.update("TX-000002", lambda tx: replace(tx, amount=5000))
        self.assertEqual(updated.amount, 5000)
        self.assertEqual(self.repo.get("TX-000002").amount, 5000)
        self.assertIsNone(self.repo.update("TX-000999", lambda tx: tx))

        self.assertTrue(self.repo.delete("TX-000001"))
        self.assertFalse(self.repo.delete("TX-000001"))
        self.assertEqual([tx.id for tx in self.repo.iter_all()], ["TX-000002", "TX-000003"])
        self.assertEqual(list(self.dir.glob("*.tmp")), [])  # 임시 파일이 남지 않음

    def test_atomic_rewrite_keeps_original_on_error(self):
        path = self.dir / "x.jsonl"
        rewrite_jsonl(path, [{"a": 1}, {"a": 2}])

        def broken():
            yield {"a": 100}
            raise RuntimeError("쓰는 도중 오류")

        with self.assertRaises(RuntimeError):
            rewrite_jsonl(path, broken())
        self.assertEqual(list(iter_jsonl(path)), [{"a": 1}, {"a": 2}])  # 원본 그대로
        self.assertEqual(list(self.dir.glob("*.tmp")), [])

    def test_broken_line(self):
        self.repo.path.write_text('{"id": "TX-000001"\n', encoding="utf-8")
        with self.assertRaises(StorageError) as ctx:
            list(self.repo.iter_all())
        self.assertIn("1번째 줄", ctx.exception.message)

    def test_categories(self):
        store = CategoryStore(self.dir)
        self.assertTrue(store.ensure_defaults())
        self.assertFalse(store.ensure_defaults())
        self.assertTrue(store.exists("food"))
        store.add("cafe")
        store.remove("food")
        self.assertFalse(store.exists("food"))
        self.assertIn("cafe", list(store.iter_names()))

    def test_budgets(self):
        store = BudgetStore(self.dir)
        store.set(Budget("2024-02", 300000))
        store.set(Budget("2024-01", 500000))
        store.set(Budget("2024-01", 450000))  # 같은 달은 덮어쓰기
        self.assertEqual(store.get("2024-01").amount, 450000)
        self.assertEqual([b.month for b in store.iter_all()], ["2024-01", "2024-02"])
        self.assertIsNone(store.get("2024-03"))


if __name__ == "__main__":
    unittest.main()
