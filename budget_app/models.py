"""데이터 구조와 입력값 검증."""
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any

from .errors import AppError

TYPES = ("income", "expense")


def parse_date(value: str) -> str:
    text = value.strip()
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            raise ValueError
        date.fromisoformat(text)
    except ValueError:
        raise AppError(f"날짜 형식 오류: '{value}'", "YYYY-MM-DD 형식의 실제 날짜를 입력하세요.") from None
    return text


def parse_month(value: str) -> str:
    text = value.strip()
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", text):
        raise AppError(f"월 형식 오류: '{value}'", "YYYY-MM 형식으로 입력하세요. 예: 2026-12")
    return text


def parse_type(value: str) -> str:
    text = value.strip().lower()
    if text not in TYPES:
        raise AppError(f"허용되지 않은 타입: '{value}'", "income 또는 expense를 입력하세요.")
    return text


def parse_amount(value: str) -> int:
    text = value.strip()
    if not re.fullmatch(r"[0-9]{1,15}", text) or int(text) <= 0:
        raise AppError(f"금액 오류: '{value}'", "쉼표 없는 양의 정수(최대 15자리)를 입력하세요.")
    return int(text)


def parse_tags(value: str) -> list[str]:
    return list(dict.fromkeys(t.strip() for t in value.split(",") if t.strip()))


@dataclass
class Transaction:
    type: str
    date: str
    amount: int
    category: str
    memo: str = ""
    tags: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    @property
    def sort_key(self) -> tuple[str, str, str]:
        return (self.date, self.created_at, self.id)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Summary:
    month: str
    count: int
    income: int
    expense: int
    top: list[tuple[str, int]]
    budget: int | None

    @property
    def balance(self) -> int:
        return self.income - self.expense

    @property
    def usage(self) -> float | None:
        return None if self.budget is None else self.expense / self.budget * 100
