"""파일 입출력. 읽기는 제너레이터, 재작성은 원자적 교체."""
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator, TextIO

from .errors import AppError
from .models import Transaction


@contextmanager
def atomic_write(path: Path, newline: str | None = None) -> Iterator[TextIO]:
    """같은 폴더의 임시 파일에 다 쓴 뒤 교체한다. 실패하면 원본은 그대로다."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=path.suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline=newline) as f:
            yield f
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _dump(row: dict[str, Any]) -> str:
    return json.dumps(row, ensure_ascii=False) + "\n"


class JsonlStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)

    def rows(self) -> Iterator[dict[str, Any]]:
        with self.path.open(encoding="utf-8") as f:
            for number, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    raise self.corrupt(f"{number}번째 줄") from None

    def corrupt(self, where: str) -> AppError:
        return AppError(f"데이터 파일 손상: {self.path} ({where})", "해당 줄을 고치거나 백업에서 복구하세요.")

    def rewrite(self, rows: Iterable[dict[str, Any]]) -> None:
        with atomic_write(self.path) as f:
            for row in rows:
                f.write(_dump(row))


class TransactionRepository(JsonlStore):
    def iter_all(self) -> Iterator[Transaction]:
        for row in self.rows():
            try:
                yield Transaction(**row)
            except TypeError:
                raise self.corrupt("필드 구성 오류") from None

    def add(self, tx: Transaction) -> None:
        with self.path.open("a", encoding="utf-8") as f:
            f.write(_dump(tx.to_dict()))

    def save_all(self, items: Iterable[Transaction]) -> None:
        self.rewrite(tx.to_dict() for tx in items)


class CategoryStore(JsonlStore):
    DEFAULTS = ("food", "transport", "rent", "salary", "etc")

    def __init__(self, path: Path) -> None:
        super().__init__(path)
        if not self.names():
            self.save(list(self.DEFAULTS))

    def names(self) -> list[str]:
        return [row["name"] for row in self.rows()]

    def save(self, names: list[str]) -> None:
        self.rewrite({"name": n} for n in names)


class BudgetStore(JsonlStore):
    def all(self) -> dict[str, int]:
        return {row["month"]: row["amount"] for row in self.rows()}

    def set(self, month: str, amount: int) -> None:
        budgets = self.all()
        budgets[month] = amount
        self.rewrite({"month": m, "amount": a} for m, a in sorted(budgets.items()))
