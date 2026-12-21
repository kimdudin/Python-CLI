"""콘솔 표 출력(한글 폭 보정)."""
import unicodedata
from typing import Iterable

from .models import Transaction


def _width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def _pad(text: str, size: int) -> str:
    return text + " " * max(0, size - _width(text))


def _row(*cells: str) -> str:
    sizes = (12, 10, 7, 12, 14, 20)
    head = " ".join(_pad(c, s) for c, s in zip(cells, sizes))
    return f"{head} {cells[-1]}".rstrip()


def print_transactions(items: Iterable[Transaction]) -> int:
    count = 0
    for t in items:
        if count == 0:
            print(_row("ID", "날짜", "타입", "카테고리", "금액", "메모", "태그"))
        memo = " ".join(t.memo.split())
        print(_row(t.id, t.date, t.type, t.category, f"{t.amount:,}", memo, ",".join(t.tags)))
        count += 1
    print(f"총 {count}건" if count else "데이터 없음")
    return count
