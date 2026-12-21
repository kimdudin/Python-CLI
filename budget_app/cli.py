"""명령 해석과 사용자 입출력."""
import argparse
from pathlib import Path
from typing import Any, Callable, TypeVar

from .decorators import handle_errors, measure_time
from .errors import AppError
from .extras import RecurringService, RecurringStore, Rule, backup
from .formatter import print_transactions
from .models import (Summary, parse_amount, parse_date, parse_month,
                     parse_tags, parse_type)
from .repository import BudgetStore, CategoryStore, TransactionRepository
from .services import BudgetService, CategoryService, Filter

T = TypeVar("T")
UPDATE_FIELDS = ("date", "type", "category", "amount", "memo", "tags")


class Parser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.update(add_help=False, allow_abbrev=False)
        super().__init__(*args, **kwargs)
        self.add_argument("-help", "--help", "-h", action="help", help="사용법 출력")
        self.add_argument("-data-dir", "--data-dir", dest="data_dir",
                          default=argparse.SUPPRESS, help="저장 폴더(기본 ./data)")

    def error(self, message: str) -> None:
        raise AppError(f"명령 형식 오류: {message}", f"{self.prog} -help 로 사용법을 확인하세요.", 2)


def option(p: argparse.ArgumentParser, name: str, **kwargs: Any) -> None:
    """-name 과 --name 을 모두 허용한다."""
    kwargs.setdefault("dest", name)
    p.add_argument(f"-{name}", f"--{name}", **kwargs)


def build_parser() -> Parser:
    parser = Parser(prog="python -m budget_app", description="콘솔 가계부")
    sub = parser.add_subparsers(dest="command", required=True, metavar="<command>")

    def command(group: Any, name: str, text: str) -> argparse.ArgumentParser:
        return group.add_parser(name, help=text, description=text)

    command(sub, "add", "거래 추가(대화형)")
    p = command(sub, "list", "최신 거래 목록")
    option(p, "limit", type=int, default=10, help="출력 건수(기본 10)")

    search = command(sub, "search", "거래 검색")
    export = command(sub, "export", "CSV 내보내기(-month, -from, -to 중 하나 이상 필수)")
    for p in (search, export):
        option(p, "from", dest="start", help="YYYY-MM-DD 부터")
        option(p, "to", dest="end", help="YYYY-MM-DD 까지")
    for name in ("category", "type", "q", "tag"):
        option(search, name)
    option(export, "out", required=True, help="저장할 CSV 경로")
    option(export, "month", help="YYYY-MM")

    p = command(sub, "summary", "월별 요약")
    option(p, "month", required=True, help="YYYY-MM")
    option(p, "top", type=int, default=3, help="지출 상위 N(기본 3)")

    budget = command(sub, "budget", "월 예산 설정/조회")
    bsub = budget.add_subparsers(dest="action", required=True)
    p = command(bsub, "set", "예산 저장")
    option(p, "month", required=True, help="YYYY-MM")
    option(p, "amount", required=True, help="양의 정수")
    p = command(bsub, "get", "예산 조회")
    option(p, "month", help="YYYY-MM(생략하면 전체)")

    category = command(sub, "category", "카테고리 관리")
    csub = category.add_subparsers(dest="action", required=True)
    command(csub, "add", "추가").add_argument("name")
    command(csub, "list", "목록")
    p = command(csub, "remove", "삭제")
    p.add_argument("name")
    option(p, "replace", help="기존 거래를 옮길 카테고리")

    p = command(sub, "update", "거래 수정(옵션 방식)")
    option(p, "id", required=True)
    for name in UPDATE_FIELDS:
        option(p, name)
    p = command(sub, "delete", "거래 삭제")
    option(p, "id", required=True)
    p = command(sub, "import", "CSV 가져오기")
    option(p, "from", dest="source", required=True, help="읽을 CSV 경로")
    command(sub, "backup", "데이터 파일 백업")
    recurring = command(sub, "recurring", "반복 내역(월급, 월세 등)")
    rsub = recurring.add_subparsers(dest="action", required=True)
    p = command(rsub, "add", "반복 규칙 등록")
    for name in ("day", "type", "category", "amount"):
        option(p, name, required=True)
    option(p, "memo", default="")
    option(p, "tags", default="")
    command(rsub, "list", "규칙 목록")
    option(command(rsub, "remove", "규칙 삭제"), "id", required=True)
    option(command(rsub, "apply", "해당 월 거래 생성"), "month", required=True)
    return parser


def ask(label: str, parse: Callable[[str], T]) -> T:
    """유효한 값이 들어올 때까지 다시 묻는다."""
    while True:
        try:
            return parse(input(f"{label}: "))
        except AppError as e:
            print(f"  {e} - {e.hint}")


def prompt_add(service: BudgetService) -> None:
    categories = service.categories
    raw: dict[str, str] = {}
    raw["date"] = ask("날짜(YYYY-MM-DD)", parse_date)
    raw["type"] = ask("타입(income/expense)", parse_type)
    print(f"카테고리: {', '.join(categories.names())}")
    while True:
        name = input("카테고리: ").strip()
        if name in categories.names():
            break
        if name and input(f"'{name}'이(가) 없습니다. 등록할까요? (y/N): ").strip().lower() == "y":
            categories.add(name)
            break
        print("  등록된 카테고리를 입력하세요.")
    raw["category"] = name
    raw["amount"] = str(ask("금액", parse_amount))
    raw["memo"] = input("메모(선택): ")
    raw["tags"] = ",".join(parse_tags(input("태그(선택, 쉼표 구분): ")))
    print(f"저장 완료: id={service.add(service.build(raw))}")


def make_filter(args: argparse.Namespace) -> Filter:
    values = vars(args)
    checks = {"start": parse_date, "end": parse_date, "month": parse_month, "type": parse_type}
    picked = {
        key: checks.get(key, str)(values[key])
        for key in ("start", "end", "month", "category", "type", "q", "tag")
        if values.get(key) is not None
    }
    flt = Filter(**picked)
    if flt.start and flt.end and flt.start > flt.end:
        raise AppError("시작일이 종료일보다 늦습니다.", "-from, -to 순서를 확인하세요.")
    return flt


def print_summary(s: Summary) -> None:
    print(f"[{s.month} 요약]")
    if s.count == 0:
        print("데이터 없음")
    else:
        print(f"총 수입: {s.income:,}\n총 지출: {s.expense:,}\n잔액: {s.balance:,}")
        print("카테고리별 지출 TOP")
        for rank, (name, amount) in enumerate(s.top, 1):
            print(f"  {rank}. {name}: {amount:,}")
        if not s.top:
            print("  지출 없음")
    if s.budget is not None:
        print(f"예산: {s.budget:,} / 사용률: {s.usage:.1f}%")
        if s.expense > s.budget:
            print(f"경고: 예산을 {s.expense - s.budget:,} 초과했습니다!")


def positive(value: int, name: str) -> int:
    if value <= 0:
        raise AppError(f"-{name} 값은 1 이상이어야 합니다.", f"예: -{name} 5")
    return value


@measure_time
def run(args: argparse.Namespace) -> None:
    data = Path(getattr(args, "data_dir", "data"))
    if not (data / "transactions.jsonl").exists():
        print(f"초기화: {data} 폴더에 저장 파일을 생성합니다.")
    repo = TransactionRepository(data / "transactions.jsonl")
    budgets = BudgetStore(data / "budgets.jsonl")
    rules = RecurringStore(data / "recurring.jsonl")
    categories = CategoryService(CategoryStore(data / "categories.jsonl"), repo, rules)
    recurring = RecurringService(rules, repo)
    service = BudgetService(repo, budgets, categories)
    cmd = args.command

    if cmd == "add":
        prompt_add(service)
    elif cmd == "list":
        print_transactions(service.recent(positive(args.limit, "limit")))
    elif cmd == "search":
        print_transactions(service.search(make_filter(args)))
    elif cmd == "summary":
        print_summary(service.summary(parse_month(args.month), positive(args.top, "top")))
    elif cmd == "budget" and args.action == "set":
        month, amount = parse_month(args.month), parse_amount(args.amount)
        budgets.set(month, amount)
        print(f"예산 저장 완료: {month} = {amount:,}")
    elif cmd == "budget":
        saved = budgets.all()
        months = [parse_month(args.month)] if args.month else sorted(saved)
        for month in months:
            print(f"{month}: {saved[month]:,}" if month in saved else f"{month}: 예산 없음")
        if not months:
            print("데이터 없음")
    elif cmd == "category":
        if args.action == "add":
            print(f"카테고리 추가: {categories.add(args.name)}")
        elif args.action == "remove":
            moved = categories.remove(args.name, args.replace)
            print(f"카테고리 삭제: {args.name} (이동한 거래 {moved}건)")
        else:
            print("\n".join(categories.names()))
    elif cmd == "backup":
        files = [s.path for s in (repo, budgets, categories.store, rules)]
        for path in backup(files, data / "backups"):
            print(f"백업 생성: {path}")
    elif cmd == "recurring" and args.action == "add":
        if not (args.day.isdecimal() and 1 <= int(args.day) <= 31):
            raise AppError(f"일자 오류: '{args.day}'", "-day는 1~31 정수입니다.")
        rule = Rule(int(args.day), parse_type(args.type), parse_amount(args.amount),
                    categories.require(args.category), args.memo.strip(), parse_tags(args.tags))
        print(f"반복 내역 저장 완료: id={recurring.add(rule)}")
    elif cmd == "recurring" and args.action == "remove":
        recurring.remove(args.id)
        print(f"반복 내역 삭제 완료: id={args.id}")
    elif cmd == "recurring" and args.action == "apply":
        created, skipped = recurring.apply(parse_month(args.month))
        print(f"생성 {created}건, 이미 있어 건너뜀 {skipped}건")
    elif cmd == "recurring":
        count = 0
        for r in rules.iter_all():
            print(f"{r.id} 매월 {r.day}일 {r.type} {r.category} {r.amount:,} {r.memo}")
            count += 1
        if not count:
            print("데이터 없음")
    elif cmd == "update":
        changes = {k: getattr(args, k) for k in UPDATE_FIELDS if getattr(args, k) is not None}
        service.update(args.id, changes)
        print(f"수정 완료: id={args.id}")
    elif cmd == "delete":
        service.delete(args.id)
        print(f"삭제 완료: id={args.id}")
    elif cmd == "import":
        print(f"가져오기 완료: {service.import_csv(Path(args.source))}건")
    elif cmd == "export":
        flt = make_filter(args)
        if not (flt.month or flt.start or flt.end):
            raise AppError("내보내기 조건이 없습니다.", "-month 또는 -from/-to를 지정하세요.")
        print(f"내보내기 완료: {service.export_csv(Path(args.out), flt)}건 -> {args.out}")


@handle_errors
def main(argv: list[str] | None = None) -> int:
    run(build_parser().parse_args(argv))
    return 0
