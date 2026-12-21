"""서비스 계층: 가계부의 실제 기능을 담당한다.

CLI(cli.py)는 입력을 받아 이 계층을 호출하고,
이 계층은 저장소(storage.py)를 통해서만 파일에 접근한다.
화면 출력(print)은 하지 않고, 결과를 값으로 돌려준다.
"""

from __future__ import annotations

import csv
import heapq
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from budget_app.models import (
    AppError,
    Budget,
    RecurringRule,
    Transaction,
    ValidationError,
    parse_amount,
    parse_category_name,
    parse_date,
    parse_month,
    parse_tags,
    parse_type,
    tx_id_number,
)
from budget_app.storage import BackupManager, BudgetStore, CategoryStore, RecurringStore, TransactionRepository

CSV_COLUMNS: tuple[str, ...] = ("date", "type", "category", "amount", "memo", "tags")


def newest_key(tx: Transaction) -> tuple[str, int]:
    """최신순 기준: 날짜가 늦을수록, 같은 날이면 나중에 등록한(id가 큰) 것이 먼저."""
    return (tx.date, tx_id_number(tx.id))


@dataclass
class SearchFilter:
    """search/export 조건. 비어 있는 조건은 검사하지 않는다."""

    date_from: str | None = None
    date_to: str | None = None
    category: str | None = None
    type: str | None = None
    q: str | None = None
    tag: str | None = None

    def matches(self, tx: Transaction) -> bool:
        if self.date_from and tx.date < self.date_from:
            return False
        if self.date_to and tx.date > self.date_to:
            return False
        if self.category and tx.category != self.category:
            return False
        if self.type and tx.type != self.type:
            return False
        if self.q and self.q.lower() not in tx.memo.lower():
            return False
        if self.tag and self.tag not in tx.tags:
            return False
        return True


@dataclass
class MonthlySummary:
    month: str
    income: int = 0
    expense: int = 0
    count: int = 0
    top_expenses: list[tuple[str, int]] = field(default_factory=list)
    budget: int | None = None

    @property
    def balance(self) -> int:
        return self.income - self.expense

    @property
    def budget_rate(self) -> float | None:
        """예산 대비 지출 비율(%). 예산이 없으면 None."""
        if not self.budget:
            return None
        return self.expense / self.budget * 100

    @property
    def over_budget(self) -> bool:
        return self.budget is not None and self.expense > self.budget


@dataclass
class ImportResult:
    imported: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class RecurringResult:
    month: str
    created: list[Transaction] = field(default_factory=list)
    skipped: list[RecurringRule] = field(default_factory=list)
    failed: list[tuple[RecurringRule, str]] = field(default_factory=list)


class BudgetService:
    """가계부 기능 모음. 저장소 3개를 묶어서 사용한다."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.transactions = TransactionRepository(data_dir)
        self.categories = CategoryStore(data_dir)
        self.budgets = BudgetStore(data_dir)
        self.recurring = RecurringStore(data_dir)
        self.backups = BackupManager(data_dir)
        # 처음 실행이라 카테고리가 비어 있으면 기본 카테고리를 만든다(안 A).
        self.created_default_categories = self.categories.ensure_defaults()
        # 저장 파일 3개가 처음부터 보이도록 빈 파일을 만들어 둔다.
        for path in (self.transactions.path, self.budgets.path):
            path.touch(exist_ok=True)

    # ------------------------------------------------------------------ 거래
    def require_category(self, name: str) -> str:
        name = parse_category_name(name)
        if not self.categories.exists(name):
            registered = ", ".join(self.categories.iter_names())
            raise ValidationError(
                f"등록되지 않은 카테고리입니다: {name}",
                f"등록된 카테고리: {registered} / 새로 만들려면: category add",
            )
        return name

    def add_transaction(
        self, *, date: str, type: str, category: str, amount: str | int, memo: str = "", tags: str | list[str] = ""
    ) -> Transaction:
        tx = Transaction(
            id=self.transactions.next_id(),
            type=type,
            date=date,
            amount=amount,
            category=self.require_category(category),
            memo=memo,
            tags=parse_tags(tags) if isinstance(tags, str) else tags,
        )
        self.transactions.add(tx)
        return tx

    def list_recent(self, limit: int) -> list[Transaction]:
        """최신 limit건. 파일을 한 줄씩 넘기며 상위 limit건만 손에 쥔다(heapq)."""
        if limit <= 0:
            raise ValidationError("-limit은 1 이상이어야 합니다.", "예: list -limit 10")
        return heapq.nlargest(limit, self.transactions.iter_all(), key=newest_key)

    def iter_matching(self, flt: SearchFilter) -> Iterator[Transaction]:
        """조건에 맞는 거래만 흘려보내는 제너레이터 (파일 순서 그대로)."""
        return (tx for tx in self.transactions.iter_all() if flt.matches(tx))

    def search(self, flt: SearchFilter, limit: int | None = None) -> list[Transaction]:
        """조건 검색, 최신순.

        파일은 한 줄씩 흘려보내고, 조건에 맞는 것만 모은다.
        limit이 있으면 상위 limit건만 들고 간다.
        """
        if flt.date_from and flt.date_to and flt.date_from > flt.date_to:
            raise ValidationError("-from이 -to보다 늦습니다.", "예: -from 2024-01-01 -to 2024-01-31")
        matches = self.iter_matching(flt)
        if limit is not None:
            return heapq.nlargest(limit, matches, key=newest_key)
        return sorted(matches, key=newest_key, reverse=True)

    def update_transaction(self, tx_id: str, **changes: Any) -> Transaction:
        """옵션으로 들어온 필드만 바꾼다. 없는 id면 오류."""
        clean: dict[str, Any] = {}
        if changes.get("date") is not None:
            clean["date"] = parse_date(changes["date"])
        if changes.get("type") is not None:
            clean["type"] = parse_type(changes["type"])
        if changes.get("category") is not None:
            clean["category"] = self.require_category(changes["category"])
        if changes.get("amount") is not None:
            clean["amount"] = parse_amount(changes["amount"])
        if changes.get("memo") is not None:
            clean["memo"] = changes["memo"]
        if changes.get("tags") is not None:
            clean["tags"] = parse_tags(changes["tags"])
        if not clean:
            raise ValidationError("바꿀 항목이 없습니다.", "예: update -id TX-000001 -amount 18000")

        updated = self.transactions.update(tx_id, lambda tx: replace(tx, **clean))
        if updated is None:
            raise AppError(f"없는 거래입니다: {tx_id}", "list나 search로 id를 확인하세요.")
        return updated

    def delete_transaction(self, tx_id: str) -> None:
        if not self.transactions.delete(tx_id):
            raise AppError(f"없는 거래입니다: {tx_id}", "list나 search로 id를 확인하세요.")

    # ------------------------------------------------------------------ 요약
    def summary(self, month: str, top: int = 3) -> MonthlySummary:
        """한 달 요약. 파일을 한 번만 훑으며 합계를 더해 간다."""
        month = parse_month(month)
        if top <= 0:
            raise ValidationError("-top은 1 이상이어야 합니다.", "예: summary -month 2024-01 -top 3")
        result = MonthlySummary(month=month)
        by_category: Counter[str] = Counter()
        for tx in self.transactions.iter_all():
            if tx.month != month:
                continue
            result.count += 1
            if tx.type == "income":
                result.income += tx.amount
            else:
                result.expense += tx.amount
                by_category[tx.category] += tx.amount
        result.top_expenses = by_category.most_common(top)
        budget = self.budgets.get(month)
        result.budget = budget.amount if budget else None
        return result

    # ------------------------------------------------------------------ 예산
    def set_budget(self, month: str, amount: str | int) -> Budget:
        budget = Budget(month=month, amount=amount)
        self.budgets.set(budget)
        return budget

    def get_budget(self, month: str) -> Budget | None:
        return self.budgets.get(parse_month(month))

    # ------------------------------------------------------------------ 카테고리
    def list_categories(self) -> list[str]:
        return list(self.categories.iter_names())

    def add_category(self, name: str) -> str:
        name = parse_category_name(name)
        if self.categories.exists(name):
            raise ValidationError(f"이미 있는 카테고리입니다: {name}", "category list로 목록을 확인하세요.")
        self.categories.add(name)
        return name

    def count_usage(self, name: str) -> int:
        return sum(1 for tx in self.transactions.iter_all() if tx.category == name)

    def remove_category(self, name: str) -> str:
        """사용 중인 카테고리는 삭제를 막는다."""
        name = parse_category_name(name)
        if not self.categories.exists(name):
            raise AppError(f"없는 카테고리입니다: {name}", "category list로 목록을 확인하세요.")
        used = self.count_usage(name)
        if used:
            raise AppError(
                f"'{name}' 카테고리를 쓰는 거래가 {used}건 있어 삭제할 수 없습니다.",
                f"먼저 해당 거래를 update -id <id> -category <다른 카테고리>로 옮기세요. "
                f"찾기: search -category {name}",
            )
        self.categories.remove(name)
        return name

    # ------------------------------------------------------------------ CSV
    def export_csv(self, out: Path, flt: SearchFilter) -> int:
        """조건에 맞는 거래를 CSV로 저장한다. 한 줄씩 흘려 쓰고 건수를 돌려준다."""
        if not (flt.date_from or flt.date_to):
            raise ValidationError("export에는 기간 조건이 필요합니다.", "-month YYYY-MM 또는 -from/-to 를 넣으세요.")
        out.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with out.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            for tx in self.iter_matching(flt):
                writer.writerow(
                    {
                        "date": tx.date,
                        "type": tx.type,
                        "category": tx.category,
                        "amount": tx.amount,
                        "memo": tx.memo,
                        "tags": ",".join(tx.tags),
                    }
                )
                count += 1
        return count

    def import_csv(self, src: Path) -> ImportResult:
        """CSV에서 거래를 가져온다. 잘못된 줄은 건너뛰고 이유를 모은다."""
        if not src.exists():
            raise AppError(f"파일을 찾을 수 없습니다: {src}", "경로를 확인하세요. 예: import -from import.csv")
        result = ImportResult()
        with src.open("r", encoding="utf-8-sig", newline="") as f:  # -sig: 엑셀 BOM 대응
            reader = csv.DictReader(f)
            missing = [c for c in ("date", "type", "category", "amount") if c not in (reader.fieldnames or [])]
            if missing:
                raise ValidationError(
                    f"CSV 헤더에 필수 열이 없습니다: {', '.join(missing)}",
                    "첫 줄은 date,type,category,amount,memo,tags 여야 합니다.",
                )
            for line_no, row in enumerate(reader, start=2):
                try:
                    self.add_transaction(
                        date=row.get("date") or "",
                        type=row.get("type") or "",
                        category=row.get("category") or "",
                        amount=row.get("amount") or "",
                        memo=row.get("memo") or "",
                        tags=row.get("tags") or "",
                    )
                    result.imported += 1
                except AppError as e:
                    result.skipped += 1
                    result.errors.append(f"{line_no}번째 줄: {e.message}")
        return result

    # ------------------------------------------------------------------ 반복 내역 (보너스)
    def add_recurring(self, *, name: str, type: str, category: str, amount: str | int, day: str | int, memo: str = "") -> RecurringRule:
        rule = RecurringRule(
            id=self.recurring.next_id(),
            name=name,
            type=type,
            category=self.require_category(category),
            amount=amount,
            day=day,
            memo=memo,
        )
        self.recurring.add(rule)
        return rule

    def list_recurring(self) -> list[RecurringRule]:
        return list(self.recurring.iter_all())

    def remove_recurring(self, rule_id: str) -> None:
        if not self.recurring.remove(rule_id.strip().upper()):
            raise AppError(f"없는 반복 내역입니다: {rule_id}", "recurring list로 id를 확인하세요.")

    def apply_recurring(self, month: str) -> RecurringResult:
        """반복 규칙으로 그 달 거래를 만든다. 이미 만든 규칙은 건너뛴다(두 번 실행해도 안전)."""
        month = parse_month(month)
        rules = self.list_recurring()
        if not rules:
            raise AppError("등록된 반복 내역이 없습니다.", "예: recurring add -name 월급 -type income -category salary -amount 3000000 -day 25")
        done = {tag for tx in self.transactions.iter_all() if tx.month == month for tag in tx.tags if tag.startswith("recurring:")}
        result = RecurringResult(month=month)
        for rule in rules:
            if rule.tag in done:
                result.skipped.append(rule)
                continue
            if not self.categories.exists(rule.category):
                result.failed.append((rule, f"카테고리 '{rule.category}'가 삭제되어 만들 수 없습니다."))
                continue
            tx = self.add_transaction(
                date=rule.date_in(month),
                type=rule.type,
                category=rule.category,
                amount=rule.amount,
                memo=rule.memo or rule.name,
                tags=[rule.tag],
            )
            result.created.append(tx)
        return result

    # ------------------------------------------------------------------ 백업 (보너스)
    def backup(self) -> Path:
        return self.backups.create()

    def list_backups(self) -> list[Path]:
        return self.backups.list()

    def restore(self, name: str) -> Path:
        return self.backups.restore(name)


def month_filter(month: str) -> SearchFilter:
    """'2024-01' → 2024-01-01 ~ 2024-01-31 범위 조건 (문자열 비교라 -31로 충분)."""
    month = parse_month(month)
    return SearchFilter(date_from=f"{month}-01", date_to=f"{month}-31")
