# budget_app : 콘솔 가계부

Python 3.10 이상, 표준 라이브러리만 사용합니다. 설치 과정은 없습니다.

## 수행 항목

### 필수 기능
- [x] 거래 추가 (`add`)
- [x] 거래 목록 (`list`)
- [x] 거래 검색 (`search`)
- [x] 월별 요약 (`summary`)
- [x] 예산 설정/조회 (`budget`)
- [x] 카테고리 관리 (`category`)
- [x] 거래 수정 (`update`)
- [x] 거래 삭제 (`delete`)
- [x] 가져오기/내보내기 (`import` / `export`)

### 공통 요구 사항
- [x] JSONL 영구 저장 (파일 3개 이상 분리)
- [x] dataclass 모델과 타입 힌트
- [x] 제너레이터 기반 스트리밍 처리
- [x] 데코레이터 (예외 처리, 시간 측정)
- [x] 입력 검증, 오류 힌트와 종료 코드
- [x] 모듈 분리

### 보너스 과제
- [x] 백업 (`backup`)
- [x] 반복 내역 (`recurring`)
- [x] 테이블 정렬 출력
- [x] 원자적 저장

## 프로젝트 구조

```text
.
├── README.md
└── budget_app/
    ├── __init__.py
    ├── __main__.py      # 실행 시작점
    ├── cli.py           # 명령 해석, 입출력
    ├── services.py      # 검색, 요약, CSV 등 업무 규칙
    ├── repository.py    # 파일 읽기/쓰기
    ├── models.py        # 데이터 구조, 값 검증
    ├── extras.py        # 백업, 반복 내역
    ├── formatter.py     # 표 정렬
    ├── decorators.py    # 예외 처리, 시간 측정
    ├── errors.py        # 사용자 오류 정의
    └── images/          # 실행 화면
```


## 실행

`budget_app` 폴더가 있는 위치에서 실행합니다.

    python -m budget_app <command> [options]
    python -m budget_app -help
    python -m budget_app search -help

- 옵션은 `-limit`, `--limit` 모두 됩니다.
- 저장 폴더 변경: `-data-dir ./mydata`
- 실행 시간 확인: 환경 변수 `BUDGET_DEBUG=1`

## 주요 명령

    python -m budget_app add
    python -m budget_app list -limit 5
    python -m budget_app search -from 2026-12-01 -to 2026-12-31 -type expense -category food -q 점심 -tag work
    python -m budget_app summary -month 2026-12 -top 3
    python -m budget_app budget set -month 2026-12 -amount 500000
    python -m budget_app budget get -month 2026-12
    python -m budget_app category add hobby
    python -m budget_app category list
    python -m budget_app category remove food -replace etc
    python -m budget_app update -id <id> -amount 9000 -memo "저녁"
    python -m budget_app delete -id <id>
    python -m budget_app import -from input.csv
    python -m budget_app export -out out.csv -month 2026-12

`update`는 **옵션 방식**으로 고정합니다. 지정한 항목만 바뀌며 `-memo ""`로 메모를 지웁니다.


## 실행 화면

### 거래 추가
![add](budget_app/images/add.png)

### 목록
![list](budget_app/images/list.png)

### 월별 요약과 예산
![summary](budget_app/images/summary.png)

### 카테고리
![category](budget_app/images/category.png)

### 수정
![update](budget_app/images/update.png)

### 삭제
![delete](budget_app/images/delete.png)

### 검색
![search](budget_app/images/search.png)

### 내보내기
![export](budget_app/images/export.png)

### 가져오기
![import](budget_app/images/import.png)


## 백업 (보너스)

    python -m budget_app backup

`data/backups/`에 `transactions_<타임스탬프>.jsonl` 형식으로 저장 파일 4개를 복사합니다. 복구할 때는 원하는 시점의 파일에서 타임스탬프를 뗀 이름으로 `data/`에 덮어씁니다.

## 반복 내역 (보너스)

    python -m budget_app recurring add -day 25 -type income -category salary -amount 3000000 -memo 월급
    python -m budget_app recurring list
    python -m budget_app recurring apply -month 2026-12
    python -m budget_app recurring remove -id <id>

`apply`를 실행해야 거래가 생성됩니다. 그 달에 없는 날짜는 말일로 맞추고, 같은 달에 다시 실행해도 중복되지 않습니다. 생성한 거래를 삭제한 뒤 다시 `apply`하면 새로 만듭니다.

## 저장 파일 (UTF-8 JSONL, 기본 `./data`)

| 파일 | 한 줄 형식 |
|---|---|
| transactions.jsonl | {"type","date","amount","category","memo","tags":[],"id","created_at"} |
| categories.jsonl | {"name"} |
| budgets.jsonl | {"month","amount"} |
| recurring.jsonl | {"day","type","amount","category","memo","tags":[],"id"} |

파일이 없으면 자동 생성합니다. 카테고리 파일이 비어 있으면 기본값(food, transport, rent, salary, etc)을 만듭니다(안 A).

## CSV 스키마 (UTF-8, 헤더 포함)

| column | 필수 | 설명 |
|---|---|---|
| date | Y | YYYY-MM-DD |
| type | Y | income / expense |
| category | Y | 등록된 카테고리 |
| amount | Y | 양의 정수 |
| memo | N | 문자열 |
| tags | N | 쉼표 구분. 쉼표가 있으면 따옴표로 감쌉니다 |

    date,type,category,amount,memo,tags
    2026-12-01,expense,food,8000,점심,"work,lunch"

가져오기는 잘못된 행이 하나라도 있으면 전부 취소합니다. 같은 파일을 두 번 가져오면 거래가 중복됩니다.

## 종료 코드

0 정상 / 1 처리 오류 / 2 명령 형식 오류 / 130 입력 중단

## 구조

| 모듈 | 책임 |
|---|---|
| models.py | 데이터 구조(dataclass), 값 검증 |
| repository.py | 파일 읽기/쓰기, 원자적 교체 |
| services.py | 검색, 요약, 카테고리 규칙, CSV 처리 |
| cli.py | 인자 해석, 대화형 입력, 출력 |
| extras.py | 백업, 반복 내역 |
| formatter.py | 표 정렬 |
| decorators.py, errors.py | 예외 처리, 시간 측정 |

## 설계 설명 (과제 목표)

- **영구 저장**: 한 줄이 한 레코드인 JSONL이라 추가는 끝에 덧붙이면 됩니다. 수정/삭제는 임시 파일에 전부 쓴 뒤 `os.replace`로 교체해, 중간에 실패해도 원본이 남습니다.
- **제너레이터**: `rows()`와 `iter_all()`은 `yield`로 한 건씩 넘깁니다. 다음 값을 요청할 때만 다음 줄을 읽습니다.
- **최신순 정렬**: 파일은 입력 순서라 정렬이 필요합니다. `list`는 `heapq.nlargest`로 N건만 보관합니다. `search`와 `export`는 10,000건씩 정렬해 임시 파일에 쓴 뒤 `heapq.merge`로 합칩니다.
- **데코레이터**: `handle_errors`는 오류 메시지와 종료 코드를 한곳에서 정합니다. `measure_time`은 업무 코드를 바꾸지 않고 시간을 잽니다.
- **타입 힌트**: `summary(month: str, top: int) -> Summary`처럼 입력과 반환 구조가 선언에 드러나 편집기와 타입 검사기가 잘못된 사용을 찾을 수 있습니다. 실행 중 검증은 `parse_*` 함수가 맡습니다.

## 클래스 책임 경계

| 클래스 | 맡는 일 | 맡지 않는 일 |
|---|---|---|
| TransactionRepository | 거래 파일 읽기, 추가, 다시 쓰기 | 입력값 검증, 요약 계산 |
| BudgetService | 거래 검증, 검색, 요약, CSV 처리 | 거래 파일 형식 해석 |
| CategoryStore | 카테고리 파일 읽기/쓰기 | 삭제 가능 여부 판단 |
| CategoryService | 중복 확인, 사용 중인 카테고리 삭제 규칙 | 화면 입력 |

**나눈 이유**: 저장 형식이 바뀌면 저장소를, 업무 규칙이 바뀌면 서비스를 고치면 됩니다. 예를 들어 카테고리 삭제는 거래와 반복 내역까지 확인해야 하므로 CategoryStore가 아닌 CategoryService가 담당합니다.

## 수정/삭제와 동시 쓰기 충돌

- **중간 실패**: 수정/삭제는 임시 파일에 다 쓴 뒤 `os.replace`로 교체하므로, 교체 전에 실패하면 원본이 남습니다.
- **추가(add)**: 파일 끝에 바로 덧붙입니다. 중간에 끊겨 깨진 줄이 생기면 다음에 읽을 때 줄 번호와 함께 오류를 알립니다.
- **동시 쓰기**: 파일 잠금은 구현하지 않았습니다. 두 터미널에서 동시에 수정하면 나중에 저장한 쪽이 먼저 한 변경을 덮어쓸 수 있습니다.
- **대응 방식**: 한 번에 한 명령만 실행하는 것을 전제로 합니다. 중요한 작업 전에는 `backup`을 실행합니다.
- **개선 방향**: 잠금 파일을 만들어, 읽기부터 교체까지 한 프로그램만 쓰도록 할 수 있습니다.

## JSONL과 CSV 비교

| 항목 | JSONL | CSV |
|---|---|---|
| 자료형 | 숫자, 문자열, 목록을 구분 | 모두 문자열 |
| 태그 | 배열로 저장 | 구분자로 합쳐야 함 |
| 용량 | 줄마다 키가 반복되어 큼 | 작음 |
| 사람이 편집 | 문법 실수가 나기 쉬움 | 엑셀로 편함 |
| 스트리밍 | 한 줄씩 가능 | 한 행씩 가능 |

**선택**: 내부 저장은 태그 목록과 금액의 자료형을 유지하려고 JSONL을 썼습니다. 가져오기/내보내기는 엑셀 등과 주고받기 쉬운 CSV를 썼습니다.
