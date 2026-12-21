"""데코레이터: 여러 명령에 공통으로 필요한 기능을 분리한다.

- handle_errors : 오류를 스택트레이스 대신 '원인 + 해결 힌트'로 출력하고
                  0이 아닌 종료 코드를 돌려준다.
- timed         : 명령 이름과 실행 시간을 로그 파일에 남긴다.

명령 함수는 자기 일(기능)만 하고, 오류 처리와 시간 측정은 신경 쓰지 않는다.
"""

from __future__ import annotations

import functools
import logging
import sys
import time
from collections.abc import Callable
from typing import ParamSpec

from budget_app.models import AppError

P = ParamSpec("P")

# 종료 코드 약속
EXIT_OK = 0
EXIT_ERROR = 1        # 사용자가 고칠 수 있는 오류 (입력, 없는 id 등)
EXIT_UNEXPECTED = 3   # 예상하지 못한 오류 (버그, 디스크 문제 등)
EXIT_INTERRUPTED = 130  # Ctrl+C

logger = logging.getLogger("budget_app")


def print_error(message: str, hint: str = "") -> None:
    """오류는 표준 에러(stderr)로 출력한다."""
    print(f"[오류] {message}", file=sys.stderr)
    if hint:
        print(f"[힌트] {hint}", file=sys.stderr)


def handle_errors(func: Callable[P, int]) -> Callable[P, int]:
    """명령 함수를 감싸서, 어떤 오류가 나도 스택트레이스 없이 안내하고 종료 코드를 돌려준다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            return func(*args, **kwargs)
        except AppError as e:
            print_error(e.message, e.hint)
            logger.warning("%s 실패: %s", func.__name__, e.message)
            return EXIT_ERROR
        except KeyboardInterrupt:
            print("\n[중단] 입력을 취소했습니다. 저장된 내용은 없습니다.", file=sys.stderr)
            return EXIT_INTERRUPTED
        except EOFError:
            print_error("입력이 끝났습니다.", "대화형 명령은 터미널에서 직접 입력하세요.")
            return EXIT_ERROR
        except PermissionError as e:
            print_error(f"파일에 접근할 권한이 없습니다: {e.filename}", "다른 프로그램(엑셀 등)이 파일을 열고 있는지 확인하세요.")
            return EXIT_ERROR
        except IsADirectoryError as e:
            print_error(f"파일이 아니라 폴더입니다: {e.filename}", "폴더 안의 파일 이름까지 적어 주세요. 예: -out data/export.csv")
            return EXIT_ERROR
        except OSError as e:  # 디스크 가득 참, 잘못된 경로 등 파일 시스템 문제
            print_error(f"파일을 읽거나 쓰지 못했습니다: {e.filename or ''} ({e.strerror})", "경로와 디스크 공간을 확인하세요.")
            logger.warning("%s 파일 오류: %s", func.__name__, e)
            return EXIT_ERROR
        except Exception as e:  # 마지막 안전망: 사용자에게 스택트레이스를 보이지 않는다
            print_error(f"예상하지 못한 오류가 발생했습니다 ({type(e).__name__}).", "data 폴더의 app.log에 자세한 내용이 남아 있습니다.")
            logger.exception("%s 예상하지 못한 오류", func.__name__)  # 자세한 내용은 로그 파일에만
            return EXIT_UNEXPECTED

    return wrapper


def timed(func: Callable[P, int]) -> Callable[P, int]:
    """명령 실행 시간을 재서 로그에 남긴다. 결과는 그대로 돌려준다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:  # 성공하든 실패하든 시간은 기록한다
            elapsed = time.perf_counter() - start
            logger.info("%s 실행 %.3f초", func.__name__, elapsed)

    return wrapper
