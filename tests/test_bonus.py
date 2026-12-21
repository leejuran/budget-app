"""보너스 과제 테스트: 반복 내역, 백업/복구."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from budget_app.models import AppError, RecurringRule, ValidationError
from budget_app.services import BudgetService


class RecurringTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.svc = BudgetService(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_day_clamped_to_month_end(self):
        rule = RecurringRule("RC-001", "월세", "expense", "rent", 500000, 31)
        self.assertEqual(rule.date_in("2024-02"), "2024-02-29")  # 윤년
        self.assertEqual(rule.date_in("2023-02"), "2023-02-28")
        self.assertEqual(rule.date_in("2024-04"), "2024-04-30")
        with self.assertRaises(ValidationError):
            RecurringRule("RC-001", "x", "expense", "rent", 1, 32)

    def test_apply_once_per_month(self):
        self.svc.add_recurring(name="월급", type="income", category="salary", amount=3000000, day=25)
        self.svc.add_recurring(name="월세", type="expense", category="rent", amount=500000, day=1)
        first = self.svc.apply_recurring("2024-03")
        self.assertEqual(len(first.created), 2)
        again = self.svc.apply_recurring("2024-03")
        self.assertEqual((len(again.created), len(again.skipped)), (0, 2))
        self.assertEqual(len(self.svc.apply_recurring("2024-04").created), 2)
        s = self.svc.summary("2024-03")
        self.assertEqual((s.income, s.expense), (3000000, 500000))

    def test_errors(self):
        with self.assertRaises(AppError):
            self.svc.apply_recurring("2024-03")  # 규칙 없음
        with self.assertRaises(ValidationError):
            self.svc.add_recurring(name="x", type="expense", category="pet", amount=1, day=1)
        with self.assertRaises(AppError):
            self.svc.remove_recurring("RC-999")

    def test_deleted_category_reported_not_crash(self):
        self.svc.add_category("gym")
        self.svc.add_recurring(name="헬스", type="expense", category="gym", amount=50000, day=5)
        self.svc.remove_category("gym")  # 거래가 없으니 삭제 가능
        result = self.svc.apply_recurring("2024-05")
        self.assertEqual(len(result.failed), 1)


class BackupTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.svc = BudgetService(self.dir)
        self.svc.add_transaction(date="2024-01-01", type="expense", category="food", amount=1000)

    def tearDown(self):
        self._tmp.cleanup()

    def test_backup_and_restore(self):
        b = self.svc.backups.create(datetime(2024, 1, 1, 9, 0, 0))
        self.assertEqual(b.name, "20240101-090000")
        self.assertTrue((b / "transactions.jsonl").exists())
        self.assertEqual(self.svc.backups.create(datetime(2024, 1, 1, 9, 0, 0)).name, "20240101-090000-2")

        self.svc.add_transaction(date="2024-01-02", type="expense", category="food", amount=2000)
        self.svc.delete_transaction("TX-000001")
        safety = self.svc.restore("20240101-090000")
        self.assertEqual([tx.id for tx in self.svc.transactions.iter_all()], ["TX-000001"])
        self.assertTrue(safety.exists())  # 되돌리기 직전 상태도 남음
        # 백업 이후 발급했던 TX-000002는 다시 쓰지 않는다
        self.assertEqual(self.svc.transactions.next_id(), "TX-000003")

    def test_restore_rejects_unknown_or_path(self):
        self.svc.backup()
        for bad in ("nope", "..", "../x", ""):
            with self.subTest(bad=bad), self.assertRaises(AppError):
                self.svc.restore(bad)


if __name__ == "__main__":
    unittest.main()
