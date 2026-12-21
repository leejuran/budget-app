"""CLI 계층: 명령어와 옵션을 해석하고, 입력을 받아 서비스 계층으로 넘기고, 결과를 출력한다.

옵션은 과제 규칙에 따라 `-limit`처럼 '-' 하나로 쓰며,
리눅스 관례인 `--limit`도 똑같이 받는다.
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable, Sequence
from pathlib import Path

from budget_app.decorators import EXIT_OK, handle_errors, timed
from budget_app.formatters import format_table, format_transactions, won
from budget_app.models import (
    ValidationError,
    parse_amount,
    parse_date,
    parse_month,
    parse_type,
)
from budget_app.services import BudgetService, MonthlySummary, SearchFilter, month_filter

COMMANDS: dict[str, str] = {
    "add": "거래 추가 (대화형 입력)",
    "list": "거래 목록 (최신순)",
    "search": "조건으로 거래 검색 (최신순)",
    "summary": "월별 요약 (수입/지출/잔액, 지출 TOP N, 예산 사용률)",
    "budget": "월 예산 설정/조회",
    "category": "카테고리 관리 (add/list/remove)",
    "update": "거래 수정 (옵션 방식)",
    "delete": "거래 삭제",
    "import": "CSV에서 거래 가져오기",
    "export": "거래를 CSV로 내보내기",
    "recurring": "[보너스] 반복 내역 관리 (add/list/remove/apply)",
    "backup": "[보너스] 저장 파일 백업 / 백업 목록 / 백업으로 되돌리기",
}


# ===========================================================================
# 대화형 입력 도우미: 틀리면 원인+힌트를 보여 주고 다시 묻는다.
# ===========================================================================

def ask(prompt: str, parse: Callable[[str], object], optional: bool = False):
    """올바른 값이 들어올 때까지 다시 묻는다. optional이면 빈 입력을 허용한다."""
    while True:
        text = input(prompt).strip()
        if optional and not text:
            return None
        try:
            return parse(text)
        except ValidationError as e:
            print(f"[오류] {e.message}")
            if e.hint:
                print(f"[힌트] {e.hint}")


# ===========================================================================
# 명령 함수: 각 명령은 서비스를 호출하고 결과를 출력한 뒤 종료 코드를 돌려준다.
# 오류 처리와 시간 기록은 데코레이터가 맡는다.
# ===========================================================================

@handle_errors
@timed
def cmd_add(svc: BudgetService, args: argparse.Namespace) -> int:
    date = ask("날짜(YYYY-MM-DD): ", parse_date)
    tx_type = ask("타입(income/expense): ", parse_type)
    category = ask("카테고리: ", svc.require_category)
    amount = ask("금액(양수): ", parse_amount)
    memo = input("메모(선택): ").strip()
    tags = input("태그(쉼표로 구분, 없으면 엔터): ").strip()
    tx = svc.add_transaction(date=date, type=tx_type, category=category, amount=amount, memo=memo, tags=tags)
    print(f"[저장 완료] id={tx.id}")
    return EXIT_OK


@handle_errors
@timed
def cmd_list(svc: BudgetService, args: argparse.Namespace) -> int:
    txs = svc.list_recent(args.limit)
    if not txs:
        print("거래 내역이 없습니다. 'add'로 첫 거래를 추가해 보세요.")
        return EXIT_OK
    print(format_transactions(txs))
    return EXIT_OK


@handle_errors
@timed
def cmd_search(svc: BudgetService, args: argparse.Namespace) -> int:
    flt = SearchFilter(
        date_from=parse_date(args.date_from) if args.date_from else None,
        date_to=parse_date(args.date_to) if args.date_to else None,
        category=args.category.strip().lower() if args.category else None,
        type=parse_type(args.type) if args.type else None,
        q=args.q,
        tag=args.tag,
    )
    txs = svc.search(flt, limit=args.limit)
    if not txs:
        print("조건에 맞는 거래가 없습니다.")
        return EXIT_OK
    print(format_transactions(txs))
    print(f"\n({len(txs)}건)")
    return EXIT_OK


def print_summary(s: MonthlySummary) -> None:
    if s.count == 0:
        print(f"{s.month}: 데이터 없음")
        if s.budget is not None:
            print(f"예산: {won(s.budget)}원 (사용률 0.0%)")
        return
    print(f"[{s.month} 요약]")
    print(f"총 수입: {won(s.income)}원")
    print(f"총 지출: {won(s.expense)}원")
    print(f"잔액: {won(s.balance)}원")
    if s.budget is not None:
        print(f"예산: {won(s.budget)}원 (사용률 {s.budget_rate:.1f}%)")
        if s.over_budget:
            print(f"[경고] 예산을 {won(s.expense - s.budget)}원 초과했습니다!")
    print(f"\n지출 TOP {len(s.top_expenses)}")
    if not s.top_expenses:
        print("(지출 없음)")
    for rank, (category, amount) in enumerate(s.top_expenses, start=1):
        print(f"{rank}) {category} {won(amount)}원")


@handle_errors
@timed
def cmd_summary(svc: BudgetService, args: argparse.Namespace) -> int:
    print_summary(svc.summary(args.month, args.top))
    return EXIT_OK


@handle_errors
@timed
def cmd_budget(svc: BudgetService, args: argparse.Namespace) -> int:
    if args.action == "set":
        if args.amount is None:
            raise ValidationError("budget set에는 금액이 필요합니다.", "예: budget set -month 2024-01 -amount 500000")
        budget = svc.set_budget(args.month, args.amount)
        print(f"[저장 완료] {budget.month} 예산 {won(budget.amount)}원")
    else:
        budget = svc.get_budget(args.month)
        if budget is None:
            print(f"{parse_month(args.month)} 예산이 설정되어 있지 않습니다.")
        else:
            print(f"{budget.month} 예산 {won(budget.amount)}원")
    return EXIT_OK


@handle_errors
@timed
def cmd_category(svc: BudgetService, args: argparse.Namespace) -> int:
    if args.action == "list":
        for name in svc.list_categories():
            print(f"- {name}")
        return EXIT_OK
    name = args.name or input("카테고리명: ").strip()
    if args.action == "add":
        print(f"[저장 완료] category={svc.add_category(name)}")
    else:
        print(f"[삭제 완료] category={svc.remove_category(name)}")
    return EXIT_OK


@handle_errors
@timed
def cmd_update(svc: BudgetService, args: argparse.Namespace) -> int:
    tx = svc.update_transaction(
        args.id,
        date=args.date,
        type=args.type,
        category=args.category,
        amount=args.amount,
        memo=args.memo,
        tags=args.tags,
    )
    print(f"[수정 완료] id={tx.id}")
    print(format_transactions([tx]))
    return EXIT_OK


@handle_errors
@timed
def cmd_delete(svc: BudgetService, args: argparse.Namespace) -> int:
    svc.delete_transaction(args.id)
    print(f"[삭제 완료] id={args.id}")
    return EXIT_OK


@handle_errors
@timed
def cmd_import(svc: BudgetService, args: argparse.Namespace) -> int:
    result = svc.import_csv(Path(args.src))
    for err in result.errors:
        print(f"  [건너뜀] {err}")
    print(f"[완료] imported={result.imported}, skipped={result.skipped}")
    return EXIT_OK


@handle_errors
@timed
def cmd_export(svc: BudgetService, args: argparse.Namespace) -> int:
    if args.month and (args.date_from or args.date_to):
        raise ValidationError("-month와 -from/-to는 함께 쓸 수 없습니다.", "둘 중 하나만 넣으세요.")
    if args.month:
        flt = month_filter(args.month)
    else:
        flt = SearchFilter(
            date_from=parse_date(args.date_from) if args.date_from else None,
            date_to=parse_date(args.date_to) if args.date_to else None,
        )
    count = svc.export_csv(Path(args.out), flt)
    print(f"[완료] {args.out} ({count} records)")
    return EXIT_OK


@handle_errors
@timed
def cmd_recurring(svc: BudgetService, args: argparse.Namespace) -> int:
    if args.action == "list":
        rules = svc.list_recurring()
        if not rules:
            print("등록된 반복 내역이 없습니다.")
            return EXIT_OK
        rows = [(r.id, r.name, r.type, r.category, won(r.amount), f"매달 {r.day}일", r.memo) for r in rules]
        print(format_table(("id", "name", "type", "category", "amount", "when", "memo"), rows, right=(4,)))
    elif args.action == "add":
        missing = [o for o in ("name", "type", "category", "amount", "day") if getattr(args, o) is None]
        if missing:
            raise ValidationError(
                "필수 옵션이 빠졌습니다: " + ", ".join("-" + m for m in missing),
                "예: recurring add -name 월급 -type income -category salary -amount 3000000 -day 25",
            )
        rule = svc.add_recurring(
            name=args.name, type=args.type, category=args.category, amount=args.amount, day=args.day, memo=args.memo or ""
        )
        print(f"[저장 완료] {rule.id} {rule.name}: 매달 {rule.day}일 {rule.type} {won(rule.amount)}원")
    elif args.action == "remove":
        if not args.id:
            raise ValidationError("삭제할 반복 내역 id가 필요합니다.", "예: recurring remove -id RC-001")
        svc.remove_recurring(args.id)
        print(f"[삭제 완료] {args.id.upper()} (이미 만들어진 거래는 그대로 남습니다)")
    else:  # apply
        if not args.month:
            raise ValidationError("어느 달에 만들지 -month가 필요합니다.", "예: recurring apply -month 2024-02")
        result = svc.apply_recurring(args.month)
        for tx in result.created:
            print(f"  [생성] {tx.id} {tx.date} {tx.category} {won(tx.amount)}원 ({tx.memo})")
        for rule in result.skipped:
            print(f"  [건너뜀] {rule.id} {rule.name}: {result.month}에 이미 만들었습니다.")
        for rule, reason in result.failed:
            print(f"  [실패] {rule.id} {rule.name}: {reason}")
        print(f"[완료] created={len(result.created)}, skipped={len(result.skipped)}, failed={len(result.failed)}")
    return EXIT_OK


@handle_errors
@timed
def cmd_backup(svc: BudgetService, args: argparse.Namespace) -> int:
    if args.restore:
        safety = svc.restore(args.restore)
        print(f"[복구 완료] {args.restore} 시점으로 되돌렸습니다.")
        print(f"[안내] 되돌리기 직전 상태도 {safety.name} 에 백업해 두었습니다.")
    elif args.list:
        backups = svc.list_backups()
        if not backups:
            print("백업이 없습니다. 'backup'으로 만들어 보세요.")
        for path in backups:
            print(f"- {path.name}")
    else:
        path = svc.backup()
        print(f"[백업 완료] {path}")
    return EXIT_OK


HANDLERS: dict[str, Callable[[BudgetService, argparse.Namespace], int]] = {
    "add": cmd_add,
    "list": cmd_list,
    "search": cmd_search,
    "summary": cmd_summary,
    "budget": cmd_budget,
    "category": cmd_category,
    "update": cmd_update,
    "delete": cmd_delete,
    "import": cmd_import,
    "export": cmd_export,
    "recurring": cmd_recurring,
    "backup": cmd_backup,
}


# ===========================================================================
# 명령어 정의 (argparse)
# ===========================================================================

class KoreanArgumentParser(argparse.ArgumentParser):
    """옵션 형식 오류도 '[오류] 원인 + [힌트]' 형식으로 안내한다 (종료 코드 2)."""

    def error(self, message: str):  # type: ignore[override]
        message = (
            message.replace("argument ", "옵션 ")
            .replace("the following arguments are required", "필수 옵션이 빠졌습니다")
            .replace("invalid int value", "숫자가 아닙니다")
            .replace("invalid choice", "없는 값입니다")
            .replace("unrecognized arguments", "알 수 없는 옵션입니다")
            .replace("choose from", "가능한 값")
        )
        self.exit(2, f"[오류] {message}\n[힌트] 사용 방법: {self.prog} -help\n")


def _opt(parser: argparse.ArgumentParser, name: str, **kwargs) -> None:
    """`-name`과 `--name`을 같은 옵션으로 등록한다."""
    parser.add_argument(f"-{name}", f"--{name}", **kwargs)


def _new_parser(sub: argparse._SubParsersAction, name: str, common: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser = sub.add_parser(
        name, help=COMMANDS[name], description=COMMANDS[name], add_help=False, parents=[common]
    )
    parser.add_argument("-h", "-help", "--help", action="help", help="사용 방법 보기")
    return parser


def build_parser() -> argparse.ArgumentParser:
    # -data-dir은 명령 앞뒤 어디에 써도 되도록 공통 부모로 만든다.
    common = argparse.ArgumentParser(add_help=False)
    _opt(common, "data-dir", dest="data_dir", default=argparse.SUPPRESS, help="저장 폴더 (기본: ./data)")

    parser = KoreanArgumentParser(
        prog="python -m budget_app",
        description="파일 기반 콘솔 가계부",
        add_help=False,
        parents=[common],
    )
    parser.add_argument("-h", "-help", "--help", action="help", help="사용 방법 보기")
    sub = parser.add_subparsers(dest="command", metavar="<command>", parser_class=KoreanArgumentParser)

    _new_parser(sub, "add", common)

    p = _new_parser(sub, "list", common)
    _opt(p, "limit", type=int, default=10, help="출력할 개수 (기본: 10)")

    p = _new_parser(sub, "search", common)
    _opt(p, "from", dest="date_from", metavar="YYYY-MM-DD", help="시작 날짜")
    _opt(p, "to", dest="date_to", metavar="YYYY-MM-DD", help="끝 날짜")
    _opt(p, "category", help="카테고리")
    _opt(p, "type", help="타입 (income/expense)")
    _opt(p, "q", help="메모 키워드")
    _opt(p, "tag", help="태그")
    _opt(p, "limit", type=int, default=None, help="최대 출력 개수 (기본: 전부)")

    p = _new_parser(sub, "summary", common)
    _opt(p, "month", required=True, metavar="YYYY-MM", help="요약할 달")
    _opt(p, "top", type=int, default=3, help="지출 TOP N (기본: 3)")

    p = _new_parser(sub, "budget", common)
    p.add_argument("action", choices=["set", "show"], help="set: 설정, show: 조회")
    _opt(p, "month", required=True, metavar="YYYY-MM", help="대상 달")
    _opt(p, "amount", help="예산 금액 (set에서 필수)")

    p = _new_parser(sub, "category", common)
    p.add_argument("action", choices=["add", "list", "remove"], help="add/list/remove")
    p.add_argument("name", nargs="?", help="카테고리명 (생략하면 물어봄)")

    p = _new_parser(sub, "update", common)
    _opt(p, "id", required=True, help="수정할 거래 id")
    _opt(p, "date", metavar="YYYY-MM-DD", help="새 날짜")
    _opt(p, "type", help="새 타입 (income/expense)")
    _opt(p, "category", help="새 카테고리")
    _opt(p, "amount", help="새 금액")
    _opt(p, "memo", help="새 메모")
    _opt(p, "tags", help="새 태그 (쉼표로 구분)")

    p = _new_parser(sub, "delete", common)
    _opt(p, "id", required=True, help="삭제할 거래 id")

    p = _new_parser(sub, "import", common)
    _opt(p, "from", dest="src", required=True, metavar="CSV", help="가져올 CSV 파일")

    p = _new_parser(sub, "export", common)
    _opt(p, "out", required=True, metavar="CSV", help="저장할 CSV 파일")
    _opt(p, "month", metavar="YYYY-MM", help="대상 달")
    _opt(p, "from", dest="date_from", metavar="YYYY-MM-DD", help="시작 날짜")
    _opt(p, "to", dest="date_to", metavar="YYYY-MM-DD", help="끝 날짜")

    p = _new_parser(sub, "recurring", common)
    p.add_argument("action", choices=["add", "list", "remove", "apply"], help="add/list/remove/apply")
    _opt(p, "name", help="이름 (add)")
    _opt(p, "type", help="income/expense (add)")
    _opt(p, "category", help="카테고리 (add)")
    _opt(p, "amount", help="금액 (add)")
    _opt(p, "day", help="매달 며칠 (1~31, add)")
    _opt(p, "memo", help="메모 (add, 선택)")
    _opt(p, "id", help="반복 내역 id (remove)")
    _opt(p, "month", metavar="YYYY-MM", help="거래를 만들 달 (apply)")

    p = _new_parser(sub, "backup", common)
    _opt(p, "list", action="store_true", help="백업 목록 보기")
    _opt(p, "restore", metavar="NAME", help="이 백업으로 되돌리기 (예: 20241221-150102)")

    return parser


def setup_logging(data_dir: Path) -> None:
    """실행 기록은 화면이 아니라 data/app.log 파일에 남긴다."""
    logger = logging.getLogger("budget_app")
    if logger.handlers:
        return
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = logging.FileHandler(data_dir / "app.log", encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()  # 로그를 못 남겨도 프로그램은 계속 동작
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)


@handle_errors
def run(args: argparse.Namespace) -> int:
    data_dir = Path(getattr(args, "data_dir", "./data"))
    setup_logging(data_dir)
    svc = BudgetService(data_dir)
    if svc.created_default_categories:
        print(f"[안내] {data_dir}에 저장 파일을 새로 만들고 기본 카테고리를 등록했습니다: "
              + ", ".join(svc.list_categories()))
    return HANDLERS[args.command](svc, args)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)  # 옵션 오류는 argparse가 안내하고 종료 코드 2로 끝낸다
    if args.command is None:
        parser.print_help()
        return EXIT_OK
    return run(args)

