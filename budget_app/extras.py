"""보너스 기능: 백업, 반복 내역."""
import calendar
import shutil
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from itertools import chain
from pathlib import Path
from typing import Iterator

from .errors import AppError
from .models import Transaction
from .repository import JsonlStore, TransactionRepository


@dataclass
class Rule:
    day: int
    type: str
    amount: int
    category: str
    memo: str = ""
    tags: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    def to_transaction(self, month: str) -> Transaction:
        """해당 월에 없는 날짜(예: 2월 31일)는 말일로 맞춘다."""
        year, number = map(int, month.split("-"))
        day = min(self.day, calendar.monthrange(year, number)[1])
        # id를 규칙+월로 고정해 같은 달에 두 번 생성되지 않게 한다.
        return Transaction(self.type, f"{month}-{day:02}", self.amount, self.category,
                           self.memo, list(self.tags), id=f"r-{self.id}-{month}")


class RecurringStore(JsonlStore):
    def iter_all(self) -> Iterator[Rule]:
        for row in self.rows():
            try:
                yield Rule(**row)
            except TypeError:
                raise self.corrupt("필드 구성 오류") from None

    def save_all(self, rules: list[Rule]) -> None:
        self.rewrite(asdict(r) for r in rules)


class RecurringService:
    def __init__(self, rules: RecurringStore, repo: TransactionRepository) -> None:
        self.rules = rules
        self.repo = repo

    def add(self, rule: Rule) -> str:
        self.rules.save_all([*self.rules.iter_all(), rule])
        return rule.id

    def remove(self, rule_id: str) -> None:
        rules = list(self.rules.iter_all())
        kept = [r for r in rules if r.id != rule_id]
        if len(kept) == len(rules):
            raise AppError(f"없는 반복 내역입니다: id={rule_id}", "recurring list로 확인하세요.")
        self.rules.save_all(kept)

    def apply(self, month: str) -> tuple[int, int]:
        """(생성 건수, 이미 있어 건너뛴 건수)"""
        pending = {t.id: t for t in (r.to_transaction(month) for r in self.rules.iter_all())}
        total = len(pending)
        for tx in self.repo.iter_all():
            pending.pop(tx.id, None)
        if pending:
            self.repo.save_all(chain(self.repo.iter_all(), pending.values()))
        return len(pending), total - len(pending)


def backup(files: list[Path], folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    return [Path(shutil.copy2(f, folder / f"{f.stem}_{stamp}{f.suffix}")) for f in files]
