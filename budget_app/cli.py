"""CLI 계층: 명령어와 옵션을 해석해서 서비스 계층으로 넘긴다.

옵션은 과제 규칙에 따라 `-limit`처럼 '-' 하나로 쓰며,
리눅스 관례인 `--limit`도 똑같이 받는다.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

COMMANDS: dict[str, str] = {
    "add": "거래 추가 (대화형 입력)",
    "list": "거래 목록 (최신순)",
    "search": "조건으로 거래 검색",
    "summary": "월별 요약 (수입/지출/잔액, 지출 TOP N, 예산 사용률)",
    "budget": "월 예산 설정/조회",
    "category": "카테고리 관리 (add/list/remove)",
    "update": "거래 수정 (옵션 방식)",
    "delete": "거래 삭제",
    "import": "CSV에서 거래 가져오기",
    "export": "거래를 CSV로 내보내기",
}


def _opt(parser: argparse.ArgumentParser, name: str, **kwargs) -> None:
    """`-name`과 `--name`을 같은 옵션으로 등록한다."""
    parser.add_argument(f"-{name}", f"--{name}", **kwargs)


def _new_parser(sub: argparse._SubParsersAction, name: str) -> argparse.ArgumentParser:
    parser = sub.add_parser(name, help=COMMANDS[name], description=COMMANDS[name], add_help=False)
    parser.add_argument("-h", "-help", "--help", action="help", help="사용 방법 보기")
    return parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m budget_app",
        description="파일 기반 콘솔 가계부",
        add_help=False,
    )
    parser.add_argument("-h", "-help", "--help", action="help", help="사용 방법 보기")
    _opt(parser, "data-dir", dest="data_dir", default="./data", help="저장 폴더 (기본: ./data)")

    sub = parser.add_subparsers(dest="command", metavar="<command>")

    _new_parser(sub, "add")

    p = _new_parser(sub, "list")
    _opt(p, "limit", type=int, default=10, help="출력할 개수 (기본: 10)")

    p = _new_parser(sub, "search")
    _opt(p, "from", dest="date_from", metavar="YYYY-MM-DD", help="시작 날짜")
    _opt(p, "to", dest="date_to", metavar="YYYY-MM-DD", help="끝 날짜")
    _opt(p, "category", help="카테고리")
    _opt(p, "type", choices=["income", "expense"], help="타입")
    _opt(p, "q", help="메모 키워드")
    _opt(p, "tag", help="태그")

    p = _new_parser(sub, "summary")
    _opt(p, "month", required=True, metavar="YYYY-MM", help="요약할 달")
    _opt(p, "top", type=int, default=3, help="지출 TOP N (기본: 3)")

    p = _new_parser(sub, "budget")
    p.add_argument("action", choices=["set", "show"], help="set: 설정, show: 조회")
    _opt(p, "month", required=True, metavar="YYYY-MM", help="대상 달")
    _opt(p, "amount", type=int, help="예산 금액 (set에서 필수)")

    p = _new_parser(sub, "category")
    p.add_argument("action", choices=["add", "list", "remove"], help="add/list/remove")

    p = _new_parser(sub, "update")
    _opt(p, "id", required=True, help="수정할 거래 id")
    _opt(p, "date", metavar="YYYY-MM-DD", help="새 날짜")
    _opt(p, "type", choices=["income", "expense"], help="새 타입")
    _opt(p, "category", help="새 카테고리")
    _opt(p, "amount", type=int, help="새 금액")
    _opt(p, "memo", help="새 메모")
    _opt(p, "tags", help="새 태그 (쉼표로 구분)")

    p = _new_parser(sub, "delete")
    _opt(p, "id", required=True, help="삭제할 거래 id")

    p = _new_parser(sub, "import")
    _opt(p, "from", dest="src", required=True, metavar="CSV", help="가져올 CSV 파일")

    p = _new_parser(sub, "export")
    _opt(p, "out", required=True, metavar="CSV", help="저장할 CSV 파일")
    _opt(p, "month", metavar="YYYY-MM", help="대상 달")
    _opt(p, "from", dest="date_from", metavar="YYYY-MM-DD", help="시작 날짜")
    _opt(p, "to", dest="date_to", metavar="YYYY-MM-DD", help="끝 날짜")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    # 2단계(뼈대): 명령 연결만 확인한다. 실제 동작은 다음 단계에서 채운다.
    print(f"[준비 중] '{args.command}' 명령은 아직 구현 전입니다.")
    return 0
