"""services.py 테스트."""

import tempfile
import unittest
from pathlib import Path

from budget_app.models import AppError, ValidationError
from budget_app.services import BudgetService, SearchFilter, month_filter


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.svc = BudgetService(self.dir)
        add = self.svc.add_transaction
        add(date="2024-01-14", type="income", category="salary", amount=3000000)
        add(date="2024-01-12", type="expense", category="transport", amount=20000)
        add(date="2024-01-15", type="expense", category="food", amount=15000, memo="점심", tags="meal")
        add(date="2024-01-15", type="expense", category="food", amount=30000, memo="저녁 회식", tags="meal,team")
        add(date="2024-01-03", type="expense", category="rent", amount=150000)
        add(date="2024-02-01", type="expense", category="food", amount=9000)

    def tearDown(self):
        self._tmp.cleanup()

    def test_defaults_created(self):
        self.assertTrue(self.svc.created_default_categories)
        self.assertIn("food", self.svc.list_categories())

    def test_add_unknown_category(self):
        with self.assertRaises(ValidationError) as ctx:
            self.svc.add_transaction(date="2024-01-01", type="expense", category="pet", amount=1)
        self.assertIn("category add", ctx.exception.hint)

    def test_list_recent_newest_first(self):
        ids = [tx.id for tx in self.svc.list_recent(3)]
        # 2024-02-01, 그다음 같은 날(01-15)은 나중에 등록한 TX-000004가 먼저
        self.assertEqual(ids, ["TX-000006", "TX-000004", "TX-000003"])

    def test_search(self):
        found = self.svc.search(SearchFilter(category="food", date_to="2024-01-31"))
        self.assertEqual([tx.id for tx in found], ["TX-000004", "TX-000003"])
        self.assertEqual(len(self.svc.search(SearchFilter(q="회식"))), 1)
        self.assertEqual(len(self.svc.search(SearchFilter(tag="meal"))), 2)
        self.assertEqual(len(self.svc.search(SearchFilter(type="income"))), 1)
        with self.assertRaises(ValidationError):
            self.svc.search(SearchFilter(date_from="2024-02-01", date_to="2024-01-01"))

    def test_summary_and_budget(self):
        s = self.svc.summary("2024-01", top=3)
        self.assertEqual((s.income, s.expense, s.balance), (3000000, 215000, 2785000))
        self.assertEqual(s.top_expenses, [("rent", 150000), ("food", 45000), ("transport", 20000)])
        self.assertIsNone(s.budget_rate)

        self.svc.set_budget("2024-01", 500000)
        s = self.svc.summary("2024-01")
        self.assertAlmostEqual(s.budget_rate, 43.0)
        self.assertFalse(s.over_budget)

        self.svc.set_budget("2024-01", 200000)
        self.assertTrue(self.svc.summary("2024-01").over_budget)

        empty = self.svc.summary("2023-12")
        self.assertEqual(empty.count, 0)

    def test_update_delete(self):
        tx = self.svc.update_transaction("TX-000003", amount="18,000", memo="점심(수정)")
        self.assertEqual((tx.amount, tx.memo, tx.category), (18000, "점심(수정)", "food"))
        with self.assertRaises(AppError):
            self.svc.update_transaction("TX-999999", amount=1)
        with self.assertRaises(ValidationError):
            self.svc.update_transaction("TX-000003")  # 바꿀 항목 없음
        self.svc.delete_transaction("TX-000003")
        with self.assertRaises(AppError):
            self.svc.delete_transaction("TX-000003")

    def test_category_remove_blocked_when_used(self):
        with self.assertRaises(AppError) as ctx:
            self.svc.remove_category("food")
        self.assertIn("3건", ctx.exception.message)
        self.svc.add_category("cafe")
        self.svc.remove_category("cafe")
        self.assertNotIn("cafe", self.svc.list_categories())
        with self.assertRaises(ValidationError):
            self.svc.add_category("food")

    def test_export_import_roundtrip(self):
        out = self.dir / "export.csv"
        self.assertEqual(self.svc.export_csv(out, month_filter("2024-01")), 5)
        with self.assertRaises(ValidationError):
            self.svc.export_csv(out, SearchFilter(category="food"))  # 기간 조건 없음

        other = BudgetService(self.dir / "other")
        result = other.import_csv(out)
        self.assertEqual((result.imported, result.skipped), (5, 0))
        self.assertEqual(other.summary("2024-01").expense, 215000)

    def test_import_skips_bad_rows(self):
        src = self.dir / "in.csv"
        src.write_text(
            "date,type,category,amount,memo,tags\n"
            "2024-03-01,expense,food,5000,커피,\n"
            "2024-13-01,expense,food,5000,,\n"
            "2024-03-02,expense,pet,5000,,\n"
            "2024-03-03,expense,food,-1,,\n",
            encoding="utf-8",
        )
        result = self.svc.import_csv(src)
        self.assertEqual((result.imported, result.skipped), (1, 3))
        self.assertTrue(result.errors[0].startswith("3번째 줄"))

        bad_header = self.dir / "bad.csv"
        bad_header.write_text("day,kind\n", encoding="utf-8")
        with self.assertRaises(ValidationError):
            self.svc.import_csv(bad_header)


if __name__ == "__main__":
    unittest.main()
