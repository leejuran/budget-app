"""데이터 모델: 가계부 데이터의 모양과 입력 검증을 정의한다.

이 모듈은 파일도 화면도 모른다. 값이 올바른지만 판단하고,
틀리면 '원인 + 해결 힌트'를 담은 ValidationError를 던진다.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

TX_TYPES: tuple[str, ...] = ("income", "expense")
DEFAULT_CATEGORIES: tuple[str, ...] = ("food", "transport", "rent", "salary", "etc")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
_CATEGORY_RE = re.compile(r"^[\w\-가-힣]{1,30}$")


class AppError(Exception):
    """사용자에게 보여 줄 오류. 원인(message)과 해결 힌트(hint)를 함께 가진다."""

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class ValidationError(AppError):
    """입력값이 규칙에 맞지 않을 때 쓰는 오류."""


# ---------------------------------------------------------------------------
# 값 하나씩 검증하는 함수들: 문자열을 받아 올바른 값으로 바꿔 돌려준다.
# ---------------------------------------------------------------------------

def parse_date(text: str) -> str:
    """'YYYY-MM-DD' 형식이면서 실제로 있는 날짜인지 확인한다."""
    value = text.strip()
    if not _DATE_RE.match(value):
        raise ValidationError("날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", "예: 2024-01-15")
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValidationError(f"존재하지 않는 날짜입니다: {value}", "월은 01~12, 일은 그 달의 마지막 날까지 입력하세요.") from None
    return value


def parse_month(text: str) -> str:
    """'YYYY-MM' 형식이면서 월이 01~12인지 확인한다."""
    value = text.strip()
    if not _MONTH_RE.match(value) or not 1 <= int(value[5:]) <= 12:
        raise ValidationError("월 형식이 올바르지 않습니다 (YYYY-MM).", "예: 2024-01")
    return value


def parse_amount(text: str | int) -> int:
    """양의 정수 금액인지 확인한다. '15,000'처럼 쉼표가 있어도 받는다."""
    raw = str(text).strip().replace(",", "")
    if raw.startswith("-") and raw[1:].isdigit():
        raise ValidationError("금액은 0보다 커야 합니다.", "수입/지출 구분은 금액 부호가 아니라 type으로 합니다.")
    if not raw.isdigit():
        raise ValidationError(f"금액은 숫자로 입력해야 합니다: {text}", "예: 15000 (원 단위, 소수점 없이)")
    amount = int(raw)
    if amount <= 0:
        raise ValidationError("금액은 0보다 커야 합니다.", "수입/지출 구분은 금액 부호가 아니라 type으로 합니다.")
    return amount


def parse_type(text: str) -> str:
    """income 또는 expense인지 확인한다."""
    value = text.strip().lower()
    if value not in TX_TYPES:
        raise ValidationError(f"허용되지 않은 타입입니다: {text}", "income 또는 expense 중 하나를 입력하세요.")
    return value


def parse_category_name(text: str) -> str:
    """카테고리 이름 모양만 확인한다. (등록 여부는 서비스 계층에서 확인)"""
    value = text.strip().lower()
    if not _CATEGORY_RE.match(value):
        raise ValidationError(
            f"카테고리 이름이 올바르지 않습니다: {text!r}",
            "공백 없이 영문/한글/숫자/_/- 로 30자 이내로 입력하세요. 예: food",
        )
    return value


def parse_tags(text: str | None) -> list[str]:
    """'a, b,,c' → ['a', 'b', 'c'] (빈 값과 중복은 버린다)."""
    if not text:
        return []
    tags: list[str] = []
    for part in text.split(","):
        tag = part.strip()
        if tag and tag not in tags:
            tags.append(tag)
    return tags


# ---------------------------------------------------------------------------
# 데이터 클래스
# ---------------------------------------------------------------------------

@dataclass
class Transaction:
    """거래 1건.

    id       : 유일한 번호 (예: TX-000012)
    type     : income(수입) 또는 expense(지출)
    date     : YYYY-MM-DD
    amount   : 양의 정수 (원)
    category : 등록된 카테고리 이름
    memo     : 메모 (선택)
    tags     : 태그 목록 (선택)
    """

    id: str
    type: str
    date: str
    amount: int
    category: str
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        # 어디서 만들어지든(입력, 파일, CSV) 같은 규칙을 통과해야 한다.
        self.type = parse_type(self.type)
        self.date = parse_date(self.date)
        self.amount = parse_amount(self.amount)
        self.category = parse_category_name(self.category)
        self.memo = (self.memo or "").strip()
        if isinstance(self.tags, str):
            self.tags = parse_tags(self.tags)

    @property
    def month(self) -> str:
        """'2024-01-15' → '2024-01'"""
        return self.date[:7]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transaction:
        return cls(
            id=str(data["id"]),
            type=data["type"],
            date=data["date"],
            amount=data["amount"],
            category=data["category"],
            memo=data.get("memo", ""),
            tags=list(data.get("tags") or []),
        )


@dataclass
class Budget:
    """월 예산 1건."""

    month: str
    amount: int

    def __post_init__(self) -> None:
        self.month = parse_month(self.month)
        self.amount = parse_amount(self.amount)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Budget:
        return cls(month=data["month"], amount=data["amount"])


def format_tx_id(number: int) -> str:
    """1 → 'TX-000001'"""
    return f"TX-{number:06d}"


def tx_id_number(tx_id: str) -> int:
    """'TX-000012' → 12 (형식이 다르면 0)"""
    try:
        return int(tx_id.split("-", 1)[1])
    except (IndexError, ValueError):
        return 0


@dataclass
class RecurringRule:
    """반복 내역 규칙 (보너스). 예: 매달 25일 월급, 매달 1일 월세.

    day가 그 달의 마지막 날보다 크면(예: 31일인데 2월) 그 달의 마지막 날에 만든다.
    """

    id: str
    name: str
    type: str
    category: str
    amount: int
    day: int
    memo: str = ""

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if not self.name:
            raise ValidationError("반복 내역 이름이 비어 있습니다.", "예: -name 월급")
        self.type = parse_type(self.type)
        self.category = parse_category_name(self.category)
        self.amount = parse_amount(self.amount)
        self.day = parse_day(self.day)
        self.memo = (self.memo or "").strip()

    def date_in(self, month: str) -> str:
        """'2024-02'에서 이 규칙이 생성될 날짜. day=31이면 2024-02-29."""
        year, mon = int(month[:4]), int(month[5:])
        last_day = calendar.monthrange(year, mon)[1]
        return f"{month}-{min(self.day, last_day):02d}"

    @property
    def tag(self) -> str:
        """이 규칙으로 만든 거래에 붙는 표식. 같은 달에 두 번 만들지 않는 데 쓴다."""
        return f"recurring:{self.id}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RecurringRule:
        return cls(**{k: data[k] for k in ("id", "name", "type", "category", "amount", "day")}, memo=data.get("memo", ""))


def parse_day(text: str | int) -> int:
    """1~31 사이의 날(일)인지 확인한다."""
    raw = str(text).strip()
    if not raw.isdigit() or not 1 <= int(raw) <= 31:
        raise ValidationError(f"날(일)은 1~31 사이 숫자여야 합니다: {text}", "예: -day 25 (31로 하면 짧은 달은 마지막 날에 생성)")
    return int(raw)
