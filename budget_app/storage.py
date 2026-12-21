"""저장소 계층: 파일 입출력만 담당한다.

저장 형식은 JSONL(한 줄에 JSON 객체 하나)로 고정한다.
- transactions.jsonl : 거래 내역
- categories.jsonl   : 카테고리 목록
- budgets.jsonl      : 월별 예산

핵심 원칙
1. 읽기는 제너레이터(yield)로 한 줄씩 → 파일이 커도 메모리를 조금만 쓴다.
2. 추가는 파일 끝에 한 줄만 덧붙인다(append).
3. 수정/삭제는 임시 파일에 새로 쓴 뒤 os.replace로 바꿔치기한다(원자적 교체).
   → 쓰는 도중 오류가 나도 원본 파일은 그대로 남는다.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

from budget_app.models import (
    DEFAULT_CATEGORIES,
    AppError,
    Budget,
    RecurringRule,
    Transaction,
    ValidationError,
    format_tx_id,
    tx_id_number,
)

DEFAULT_DATA_DIR = Path("./data")

TRANSACTIONS_FILE = "transactions.jsonl"
CATEGORIES_FILE = "categories.jsonl"
BUDGETS_FILE = "budgets.jsonl"
RECURRING_FILE = "recurring.jsonl"  # 보너스: 반복 내역 규칙
META_FILE = "meta.jsonl"  # 마지막으로 발급한 거래 번호 (삭제 후에도 id를 다시 쓰지 않기 위해)


class StorageError(AppError):
    """파일을 읽거나 쓸 수 없을 때 쓰는 오류."""


# ---------------------------------------------------------------------------
# JSONL 공통 도구
# ---------------------------------------------------------------------------

def iter_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    """JSONL 파일을 한 줄씩 읽어 dict로 하나씩 내보낸다(yield).

    파일 전체를 리스트로 만들지 않는다. 호출한 쪽이 다음 값을 달라고 할 때마다
    한 줄을 더 읽는다. 파일이 없으면 아무것도 내보내지 않는다.
    """
    if not path.exists():
        return
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue  # 빈 줄은 건너뛴다
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                raise StorageError(
                    f"{path.name} {line_no}번째 줄이 깨져 있습니다.",
                    "파일을 메모장으로 열어 그 줄을 지우거나 고친 뒤 다시 실행하세요.",
                ) from None


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    """파일 끝에 한 줄을 덧붙인다. 기존 내용은 건드리지 않는다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def rewrite_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> None:
    """파일 전체를 새 내용으로 안전하게 바꾼다(원자적 교체).

    1) 같은 폴더에 임시 파일을 만들어 새 내용을 쓴다.
    2) 다 쓰면 os.replace로 원본과 한 번에 바꿔치기한다.
    중간에 오류가 나면 임시 파일만 지우고, 원본은 그대로 둔다.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for record in records:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())  # 디스크에 확실히 기록
        os.replace(tmp_name, path)  # 바꿔치기: 이 순간에만 원본이 바뀐다
    except BaseException:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
        raise


# ---------------------------------------------------------------------------
# 거래 저장소
# ---------------------------------------------------------------------------

class TransactionRepository:
    """transactions.jsonl을 다루는 저장소."""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / TRANSACTIONS_FILE
        self.meta_path = data_dir / META_FILE

    def iter_all(self) -> Iterator[Transaction]:
        """거래를 파일에 적힌 순서대로 하나씩 내보낸다(스트리밍)."""
        for record in iter_jsonl(self.path):
            try:
                yield Transaction.from_dict(record)
            except (KeyError, ValidationError) as e:
                raise StorageError(
                    f"{self.path.name}에 잘못된 거래가 있습니다: {record.get('id', '?')}",
                    "파일을 직접 고쳤다면 형식을 확인하세요. " + getattr(e, "hint", ""),
                ) from None

    def _last_issued(self) -> int:
        """meta.jsonl에 기록된 마지막 발급 번호 (없으면 0)."""
        return max((int(r.get("last_tx_id", 0)) for r in iter_jsonl(self.meta_path)), default=0)

    def next_id(self) -> str:
        """한 번도 쓰지 않은 다음 번호.

        파일 속 가장 큰 번호와 meta에 기록된 마지막 발급 번호 중 큰 쪽 + 1.
        그래서 가장 최근 거래를 삭제해도 그 id는 다시 쓰이지 않는다.
        """
        in_file = max((tx_id_number(tx.id) for tx in self.iter_all()), default=0)
        return format_tx_id(max(in_file, self._last_issued()) + 1)

    def get(self, tx_id: str) -> Transaction | None:
        """id로 거래 1건을 찾는다. 찾으면 바로 멈춘다."""
        for tx in self.iter_all():
            if tx.id == tx_id:
                return tx
        return None

    def add(self, tx: Transaction) -> None:
        append_jsonl(self.path, tx.to_dict())
        number = tx_id_number(tx.id)
        if number > self._last_issued():
            rewrite_jsonl(self.meta_path, [{"last_tx_id": number}])

    def update(self, tx_id: str, change: Callable[[Transaction], Transaction]) -> Transaction | None:
        """id가 같은 거래에 change를 적용해 파일을 안전하게 다시 쓴다.

        없는 id면 파일을 건드리지 않고 None을 돌려준다.
        """
        if self.get(tx_id) is None:
            return None
        updated: list[Transaction] = []

        def records() -> Iterator[dict[str, Any]]:
            for tx in self.iter_all():
                if tx.id == tx_id:
                    tx = change(tx)
                    updated.append(tx)
                yield tx.to_dict()

        rewrite_jsonl(self.path, records())
        return updated[0]

    def delete(self, tx_id: str) -> bool:
        """id가 같은 거래를 빼고 파일을 안전하게 다시 쓴다. 없으면 False."""
        if self.get(tx_id) is None:
            return False
        rewrite_jsonl(self.path, (tx.to_dict() for tx in self.iter_all() if tx.id != tx_id))
        return True


# ---------------------------------------------------------------------------
# 카테고리 저장소
# ---------------------------------------------------------------------------

class CategoryStore:
    """categories.jsonl을 다루는 저장소. 한 줄 = {"name": "food"}"""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / CATEGORIES_FILE

    def ensure_defaults(self) -> bool:
        """카테고리 파일이 없거나 비어 있으면 기본 카테고리를 만든다. 만들었으면 True."""
        if any(True for _ in iter_jsonl(self.path)):
            return False
        rewrite_jsonl(self.path, ({"name": name} for name in DEFAULT_CATEGORIES))
        return True

    def iter_names(self) -> Iterator[str]:
        for record in iter_jsonl(self.path):
            yield str(record["name"])

    def exists(self, name: str) -> bool:
        return any(n == name for n in self.iter_names())

    def add(self, name: str) -> None:
        append_jsonl(self.path, {"name": name})

    def remove(self, name: str) -> None:
        rewrite_jsonl(self.path, ({"name": n} for n in self.iter_names() if n != name))


# ---------------------------------------------------------------------------
# 예산 저장소
# ---------------------------------------------------------------------------

class BudgetStore:
    """budgets.jsonl을 다루는 저장소. 한 줄 = {"month": "2024-01", "amount": 500000}"""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / BUDGETS_FILE

    def iter_all(self) -> Iterator[Budget]:
        for record in iter_jsonl(self.path):
            yield Budget.from_dict(record)

    def get(self, month: str) -> Budget | None:
        for budget in self.iter_all():
            if budget.month == month:
                return budget
        return None

    def set(self, budget: Budget) -> None:
        """같은 달 예산이 있으면 바꾸고, 없으면 새로 넣는다."""
        others = [b for b in self.iter_all() if b.month != budget.month]  # 달 수만큼이라 작다
        others.append(budget)
        others.sort(key=lambda b: b.month)
        rewrite_jsonl(self.path, (b.to_dict() for b in others))


# ---------------------------------------------------------------------------
# 반복 내역 저장소 (보너스)
# ---------------------------------------------------------------------------

class RecurringStore:
    """recurring.jsonl을 다루는 저장소. 한 줄 = 반복 규칙 하나."""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / RECURRING_FILE

    def iter_all(self) -> Iterator[RecurringRule]:
        for record in iter_jsonl(self.path):
            yield RecurringRule.from_dict(record)

    def next_id(self) -> str:
        biggest = max((int(r.id.split("-")[1]) for r in self.iter_all()), default=0)
        return f"RC-{biggest + 1:03d}"

    def add(self, rule: RecurringRule) -> None:
        append_jsonl(self.path, rule.to_dict())

    def remove(self, rule_id: str) -> bool:
        if not any(r.id == rule_id for r in self.iter_all()):
            return False
        rewrite_jsonl(self.path, (r.to_dict() for r in self.iter_all() if r.id != rule_id))
        return True


# ---------------------------------------------------------------------------
# 백업 (보너스): data 폴더의 저장 파일을 시각이 붙은 폴더로 복사한다.
# ---------------------------------------------------------------------------

BACKUP_DIR_NAME = "backups"
BACKUP_FILES: tuple[str, ...] = (TRANSACTIONS_FILE, CATEGORIES_FILE, BUDGETS_FILE, META_FILE, RECURRING_FILE)


class BackupManager:
    """data/backups/<YYYYMMDD-HHMMSS>/ 에 저장 파일을 복사하고, 그 백업으로 되돌린다."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.root = data_dir / BACKUP_DIR_NAME

    def create(self, now: datetime | None = None) -> Path:
        stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
        target = self.root / stamp
        n = 1
        while target.exists():  # 같은 초에 두 번 만들면 -2, -3 ...
            n += 1
            target = self.root / f"{stamp}-{n}"
        target.mkdir(parents=True)
        for name in BACKUP_FILES:
            src = self.data_dir / name
            if src.exists():
                shutil.copy2(src, target / name)
        return target

    def list(self) -> list[Path]:
        """최근 백업이 먼저 오도록 정렬한다."""
        if not self.root.exists():
            return []
        return sorted((p for p in self.root.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)

    def restore(self, name: str) -> Path:
        """백업으로 되돌린다. 되돌리기 직전 상태도 자동으로 백업해 둔다(되돌리기의 되돌리기)."""
        if name not in {p.name for p in self.list()}:  # 목록에 있는 이름만 허용 (../ 같은 경로 차단)
            raise StorageError(f"없는 백업입니다: {name}", "backup -list로 백업 이름을 확인하세요.")
        source = self.root / name
        issued_before = TransactionRepository(self.data_dir)._last_issued()
        safety = self.create()
        for file in BACKUP_FILES:
            src = source / file
            dst = self.data_dir / file
            if src.exists():
                rewrite_jsonl(dst, iter_jsonl(src))  # 파일마다 원자적으로 교체
            elif dst.exists():
                rewrite_jsonl(dst, [])  # 백업 당시에 없던 파일은 비운다
        # 백업 이후에 발급한 id도 다시 쓰지 않도록 마지막 발급 번호는 줄이지 않는다.
        repo = TransactionRepository(self.data_dir)
        if issued_before > repo._last_issued():
            rewrite_jsonl(repo.meta_path, [{"last_tx_id": issued_before}])
        return safety
