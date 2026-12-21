"""공통 관심사(예외 처리, 시간 측정)."""
import csv
import os
import sys
import time
from functools import wraps
from typing import Any, Callable

from .errors import AppError


def _report(message: str, hint: str) -> None:
    print(f"[오류] {message}", file=sys.stderr)
    if hint:
        print(f"[힌트] {hint}", file=sys.stderr)


def handle_errors(func: Callable[..., int]) -> Callable[..., int]:
    """예외를 메시지와 종료 코드로 바꾼다. 스택트레이스는 출력하지 않는다."""

    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> int:
        try:
            return func(*args, **kwargs)
        except AppError as e:
            _report(str(e), e.hint)
            return e.code
        except (KeyboardInterrupt, EOFError):
            _report("입력이 중단되었습니다.", "명령을 다시 실행하세요.")
            return 130
        except UnicodeError:
            _report("파일 인코딩을 읽을 수 없습니다.", "UTF-8로 저장한 뒤 다시 시도하세요.")
        except csv.Error as e:
            _report(f"CSV 형식 오류: {e}", "따옴표와 구분자를 확인하세요.")
        except OSError as e:
            _report(f"파일 작업 실패: {e}", "경로, 권한, 디스크 공간을 확인하세요.")
        except Exception as e:  # 마지막 안전망
            _report(f"예상하지 못한 오류: {type(e).__name__}: {e}", "입력값과 데이터 파일을 확인하세요.")
        return 1

    return wrapper


def measure_time(func: Callable[..., Any]) -> Callable[..., Any]:
    """환경 변수 BUDGET_DEBUG=1 이면 실행 시간을 stderr에 출력한다."""

    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            if os.environ.get("BUDGET_DEBUG") == "1":
                elapsed = (time.perf_counter() - start) * 1000
                print(f"[debug] {func.__name__}: {elapsed:.1f}ms", file=sys.stderr)

    return wrapper
