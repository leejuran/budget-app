"""출력 포맷터: 콘솔에 보여 줄 모양만 담당한다. (보너스: 표 정렬)

한글은 콘솔에서 영문 두 글자만큼 자리를 차지하므로,
글자 수가 아니라 '화면 폭'을 계산해서 칸을 맞춘다.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence

from budget_app.models import Transaction


def display_width(text: str) -> int:
    """화면에서 차지하는 폭. 한글·전각 문자는 2칸, 나머지는 1칸."""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def pad(text: str, width: int, align: str = "left") -> str:
    gap = max(width - display_width(text), 0)
    return " " * gap + text if align == "right" else text + " " * gap


def won(amount: int) -> str:
    """15000 → '15,000'"""
    return f"{amount:,}"


def format_table(headers: Sequence[str], rows: Sequence[Sequence[str]], right: Sequence[int] = ()) -> str:
    """헤더와 행을 받아 칸이 맞춰진 표 문자열을 만든다. right: 오른쪽 정렬할 열 번호."""
    widths = [display_width(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], display_width(cell))

    def line(cells: Sequence[str]) -> str:
        parts = [pad(c, widths[i], "right" if i in right else "left") for i, c in enumerate(cells)]
        return " | ".join(parts).rstrip()

    sep = "-+-".join("-" * w for w in widths)
    return "\n".join([line(headers), sep, *(line(r) for r in rows)])


def format_transactions(txs: Sequence[Transaction]) -> str:
    headers = ("id", "date", "type", "category", "amount", "memo", "tags")
    rows = [
        (tx.id, tx.date, tx.type, tx.category, won(tx.amount), tx.memo, ",".join(tx.tags))
        for tx in txs
    ]
    return format_table(headers, rows, right=(4,))
