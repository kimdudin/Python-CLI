"""업무 규칙. 입출력 화면(print/input)은 다루지 않는다."""
import csv
import heapq
import json
import tempfile
from collections import defaultdict
from dataclasses import dataclass, replace
from itertools import chain, islice
from pathlib import Path
from typing import Any, Iterable, Iterator

from .decorators import measure_time
from .errors import AppError
from .extras import RecurringStore
from .models import (Summary, Transaction, parse_amount, parse_date,
                     parse_tags, parse_type)
from .repository import (BudgetStore, CategoryStore, TransactionRepository,
                         atomic_write)

CSV_FIELDS = ("date", "type", "category", "amount", "memo", "tags")
CHUNK_SIZE = 10_000


@dataclass(frozen=True)
class Filter:
    start: str | None = None
    end: str | None = None
    month: str | None = None
    category: str | None = None
    type: str | None = None
    q: str | None = None
    tag: str | None = None

    def matches(self, tx: Transaction) -> bool:
        return (
            (self.start is None or tx.date >= self.start)
            and (self.end is None or tx.date <= self.end)
            and (self.month is None or tx.date.startswith(self.month))
            and (self.category is None or tx.category == self.category)
            and (self.type is None or tx.type == self.type)
            and (self.q is None or self.q.casefold() in tx.memo.casefold())
            and (self.tag is None or self.tag.casefold() in (t.casefold() for t in tx.tags))
        )


def _read_chunk(path: Path) -> Iterator[Transaction]:
    with path.open(encoding="utf-8") as f:
        for line in f:
            yield Transaction(**json.loads(line))


def sort_latest(items: Iterable[Transaction], chunk_size: int = CHUNK_SIZE) -> Iterator[Transaction]:
    """외부 병합 정렬: 메모리에는 최대 chunk_size건만 올린다."""
    source = iter(items)
    key = lambda tx: tx.sort_key
    with tempfile.TemporaryDirectory() as tmp:
        paths: list[Path] = []
        while chunk := list(islice(source, chunk_size)):
            chunk.sort(key=key, reverse=True)
            if not paths and len(chunk) < chunk_size:
                yield from chunk
                return
            path = Path(tmp) / f"{len(paths)}.jsonl"
            with path.open("w", encoding="utf-8") as f:
                f.writelines(json.dumps(t.to_dict()) + "\n" for t in chunk)
            paths.append(path)
        yield from heapq.merge(*map(_read_chunk, paths), key=key, reverse=True)


class CategoryService:
    def __init__(self, store: CategoryStore, repo: TransactionRepository,
                 recurring: RecurringStore) -> None:
        self.store = store
        self.repo = repo
        self.recurring = recurring

    def names(self) -> list[str]:
        return self.store.names()

    def require(self, name: str) -> str:
        name = name.strip()
        if name not in self.names():
            raise AppError(f"존재하지 않는 카테고리: '{name}'",
                           f"등록된 목록: {', '.join(self.names())} (category add <이름>으로 추가)")
        return name

    def add(self, name: str) -> str:
        name = name.strip()
        if not name:
            raise AppError("카테고리 이름이 비어 있습니다.", "이름을 입력하세요.")
        if name in self.names():
            raise AppError(f"이미 있는 카테고리: '{name}'", "category list로 확인하세요.")
        self.store.save(self.names() + [name])
        return name

    def remove(self, name: str, replacement: str | None = None) -> int:
        """삭제하고, 대체 카테고리로 옮긴 거래 수를 반환한다."""
        name = self.require(name)
        used = sum(tx.category == name for tx in self.repo.iter_all())
        rules = list(self.recurring.iter_all())
        rule_used = sum(r.category == name for r in rules)
        if used or rule_used:
            if replacement is None:
                raise AppError(f"'{name}' 카테고리를 사용하는 거래 {used}건, 반복 내역 {rule_used}건이 있습니다.",
                               "-replace <다른 카테고리> 옵션으로 옮긴 뒤 삭제하세요.")
            new = self.require(replacement)
            if new == name:
                raise AppError("대체 카테고리가 삭제 대상과 같습니다.", "다른 카테고리를 지정하세요.")
            self.repo.save_all(replace(t, category=new) if t.category == name else t
                               for t in self.repo.iter_all())
            self.recurring.save_all([replace(r, category=new) if r.category == name else r
                                     for r in rules])
        self.store.save([n for n in self.names() if n != name])
        return used


class BudgetService:
    def __init__(self, repo: TransactionRepository, budgets: BudgetStore,
                 categories: CategoryService) -> None:
        self.repo = repo
        self.budgets = budgets
        self.categories = categories

    def build(self, raw: dict[str, str]) -> Transaction:
        """문자열 입력을 검증해 Transaction을 만든다."""
        return Transaction(
            date=parse_date(raw.get("date") or ""),
            type=parse_type(raw.get("type") or ""),
            category=self.categories.require(raw.get("category") or ""),
            amount=parse_amount(raw.get("amount") or ""),
            memo=(raw.get("memo") or "").strip(),
            tags=parse_tags(raw.get("tags") or ""),
        )

    def add(self, tx: Transaction) -> str:
        self.repo.add(tx)
        return tx.id

    def recent(self, limit: int) -> list[Transaction]:
        return heapq.nlargest(limit, self.repo.iter_all(), key=lambda t: t.sort_key)

    def search(self, flt: Filter) -> Iterator[Transaction]:
        return sort_latest(t for t in self.repo.iter_all() if flt.matches(t))

    def _require_id(self, tx_id: str) -> None:
        if not any(t.id == tx_id for t in self.repo.iter_all()):
            raise AppError(f"없는 데이터입니다: id={tx_id}", "list 또는 search로 id를 확인하세요.")

    def update(self, tx_id: str, changes: dict[str, str]) -> None:
        if not changes:
            raise AppError("수정할 항목이 없습니다.", "-amount 5000 처럼 하나 이상 지정하세요.")
        self._require_id(tx_id)
        parsers: dict[str, Any] = {
            "date": parse_date, "type": parse_type, "amount": parse_amount,
            "category": self.categories.require, "memo": str.strip, "tags": parse_tags,
        }
        parsed = {k: parsers[k](v) for k, v in changes.items()}
        self.repo.save_all(replace(t, **parsed) if t.id == tx_id else t
                           for t in self.repo.iter_all())

    def delete(self, tx_id: str) -> None:
        self._require_id(tx_id)
        self.repo.save_all(t for t in self.repo.iter_all() if t.id != tx_id)

    def summary(self, month: str, top: int) -> Summary:
        count = income = expense = 0
        by_category: defaultdict[str, int] = defaultdict(int)
        for tx in self.repo.iter_all():
            if not tx.date.startswith(month):
                continue
            count += 1
            if tx.type == "income":
                income += tx.amount
            else:
                expense += tx.amount
                by_category[tx.category] += tx.amount
        ranked = sorted(by_category.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
        return Summary(month, count, income, expense, ranked, self.budgets.all().get(month))

    def _read_csv(self, path: Path) -> Iterator[tuple[int, dict[str, str]]]:
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, strict=True)
            missing = set(CSV_FIELDS[:4]) - set(reader.fieldnames or [])
            if missing:
                raise AppError(f"CSV 필수 열 없음: {', '.join(sorted(missing))}",
                               f"첫 줄 헤더: {','.join(CSV_FIELDS)}")
            for row in reader:
                yield reader.line_num, row

    @measure_time
    def import_csv(self, path: Path) -> int:
        """전부 성공하거나 전부 취소한다(재실행 시 중복 방지)."""
        if not path.is_file():
            raise AppError(f"파일이 없습니다: {path}", "-from 경로를 확인하세요.")
        count = 0
        errors: list[str] = []
        for line, row in self._read_csv(path):
            try:
                self.build(row)
                count += 1
            except AppError as e:
                errors.append(f"{line}행: {e}")
                if len(errors) == 10:
                    break
        if errors:
            raise AppError("가져오기 취소(저장 0건)\n  " + "\n  ".join(errors),
                           "위 행을 고치고 다시 실행하세요. 카테고리는 먼저 등록해야 합니다.")
        new_items = (self.build(row) for _, row in self._read_csv(path))
        self.repo.save_all(chain(self.repo.iter_all(), new_items))
        return count

    @measure_time
    def export_csv(self, path: Path, flt: Filter) -> int:
        stores = (self.repo, self.budgets, self.categories.store, self.categories.recurring)
        if path.resolve() in {s.path.resolve() for s in stores}:
            raise AppError("데이터 저장 파일에는 내보낼 수 없습니다.", "다른 -out 경로를 지정하세요.")
        path.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with atomic_write(path, newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
            writer.writeheader()
            for tx in self.search(flt):
                writer.writerow({**tx.to_dict(), "tags": ",".join(tx.tags)})
                count += 1
        return count
