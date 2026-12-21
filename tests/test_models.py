"""models.py 입력 검증 테스트. 실행: python -m unittest -v"""

import unittest

from budget_app.models import (
    Budget,
    Transaction,
    ValidationError,
    format_tx_id,
    parse_amount,
    parse_category_name,
    parse_date,
    parse_month,
    parse_tags,
    parse_type,
    tx_id_number,
)


class ParseDateTest(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(parse_date(" 2024-01-15 "), "2024-01-15")
        self.assertEqual(parse_date("2024-02-29"), "2024-02-29")  # 윤년

    def test_bad(self):
        for bad in ["2024-13-40", "2023-02-29", "2024/01/15", "24-01-15", "2024-1-5", "", "abc"]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError) as ctx:
                parse_date(bad)
            self.assertTrue(ctx.exception.hint)


class ParseOtherTest(unittest.TestCase):
    def test_month(self):
        self.assertEqual(parse_month("2024-01"), "2024-01")
        for bad in ["2024-13", "2024-00", "2024-1", "202401"]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                parse_month(bad)

    def test_amount(self):
        self.assertEqual(parse_amount("15000"), 15000)
        self.assertEqual(parse_amount("15,000"), 15000)
        self.assertEqual(parse_amount(500), 500)
        for bad in ["0", "-500", "12.5", "만원", ""]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                parse_amount(bad)

    def test_type(self):
        self.assertEqual(parse_type("Income"), "income")
        with self.assertRaises(ValidationError):
            parse_type("refund")

    def test_category_name(self):
        self.assertEqual(parse_category_name(" Food "), "food")
        self.assertEqual(parse_category_name("식비"), "식비")
        for bad in ["", "eating out", "a" * 31]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                parse_category_name(bad)

    def test_tags(self):
        self.assertEqual(parse_tags("meal, lunch,,meal "), ["meal", "lunch"])
        self.assertEqual(parse_tags(""), [])
        self.assertEqual(parse_tags(None), [])


class TransactionTest(unittest.TestCase):
    def test_roundtrip(self):
        tx = Transaction("TX-000001", "expense", "2024-01-15", "15,000", "food", " 점심 ", "meal")
        self.assertEqual(tx.amount, 15000)
        self.assertEqual(tx.tags, ["meal"])
        self.assertEqual(tx.memo, "점심")
        self.assertEqual(tx.month, "2024-01")
        self.assertEqual(Transaction.from_dict(tx.to_dict()), tx)

    def test_invalid(self):
        with self.assertRaises(ValidationError):
            Transaction("TX-000001", "expense", "2024-01-15", -1, "food")

    def test_budget(self):
        self.assertEqual(Budget("2024-01", "500000").amount, 500000)
        with self.assertRaises(ValidationError):
            Budget("2024-1", 100)

    def test_id(self):
        self.assertEqual(format_tx_id(12), "TX-000012")
        self.assertEqual(tx_id_number("TX-000012"), 12)
        self.assertEqual(tx_id_number("weird"), 0)


if __name__ == "__main__":
    unittest.main()
