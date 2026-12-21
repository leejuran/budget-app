"""데이터 모델: 거래 내역의 모양을 정의한다. (3단계에서 검증 로직을 채운다)"""

from __future__ import annotations

from dataclasses import dataclass, field

TX_TYPES: tuple[str, ...] = ("income", "expense")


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
