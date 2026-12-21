"""저장소 계층: 파일 입출력만 담당한다. (4단계에서 채운다)

저장 형식은 JSONL(한 줄에 JSON 객체 하나)로 고정한다.
- transactions.jsonl : 거래 내역
- categories.jsonl   : 카테고리 목록
- budgets.jsonl      : 월별 예산
"""

from __future__ import annotations

from pathlib import Path

DEFAULT_DATA_DIR = Path("./data")

TRANSACTIONS_FILE = "transactions.jsonl"
CATEGORIES_FILE = "categories.jsonl"
BUDGETS_FILE = "budgets.jsonl"
