# budget-app: 파일 기반 콘솔 가계부

코디세이 과제: Python 표준 라이브러리만으로 만드는 콘솔 가계부입니다.
수입/지출 추가·수정·삭제, 검색, 월별 요약, 카테고리 관리, 예산 초과 경고, CSV 가져오기/내보내기를 제공하며,
제너레이터 스트리밍, 데코레이터, 타입 힌트, 모듈 분리를 적용했습니다.

- Python 3.10 이상 (3.10, 3.13에서 테스트 46개 통과 확인)
- 외부 라이브러리 없음 (`pip install` 불필요)

## 목차

1. [실행 방법](#실행-방법)
2. [빠른 시연](#빠른-시연)
3. [저장 파일 위치와 형식](#저장-파일-위치와-형식)
4. [명령 목록과 예시](#명령-목록과-예시)
5. [import/export CSV 스키마](#importexport-csv-스키마)
6. [설계 결정 (고정)](#설계-결정-고정)
7. [구조: 계층별 책임](#구조-계층별-책임)
8. [오류 처리와 종료 코드](#오류-처리와-종료-코드)
9. [보너스 과제](#보너스-과제)
10. [과제 목표 답변](#과제-목표-답변)
11. [요구사항 점검표](#요구사항-점검표)

## 실행 방법

```bash
git clone https://github.com/leejuran/budget-app.git
cd budget-app

python -m budget_app -help            # 전체 명령 보기
python -m budget_app list -help       # 명령별 사용 방법 보기
python -m unittest -v                 # 테스트 실행 (46개)
```

- Windows에서 `python`이 안 되면 `py`로 바꿔 실행하세요. 예: `py -m budget_app -help`
- 옵션은 `-limit`처럼 `-` 하나로 씁니다. `--limit`도 똑같이 동작합니다.
- 저장 폴더를 바꾸려면 `-data-dir <폴더>`를 붙입니다 (명령 앞뒤 어디든 가능).

## 빠른 시연

샘플 CSV(`examples/import_sample.csv`)로 바로 확인할 수 있습니다. 마지막 줄은 일부러 잘못 넣은 날짜라서 건너뜁니다.

```text
$ python -m budget_app import -from examples/import_sample.csv
[안내] data에 저장 파일을 새로 만들고 기본 카테고리를 등록했습니다: food, transport, rent, salary, etc
  [건너뜀] 7번째 줄: 존재하지 않는 날짜입니다: 2024-13-01
[완료] imported=5, skipped=1

$ python -m budget_app budget set -month 2024-01 -amount 500000
[저장 완료] 2024-01 예산 500,000원

$ python -m budget_app summary -month 2024-01 -top 3
[2024-01 요약]
총 수입: 3,000,000원
총 지출: 215,000원
잔액: 2,785,000원
예산: 500,000원 (사용률 43.0%)

지출 TOP 3
1) rent 150,000원
2) food 45,000원
3) transport 20,000원
```

## 저장 파일 위치와 형식

- 위치: 기본 `./data/` (처음 실행할 때 폴더와 파일을 자동으로 만들고 기본 카테고리를 등록합니다)
- 형식: **JSONL** (UTF-8, 한 줄에 JSON 객체 하나)

| 파일 | 내용 | 한 줄 예시 |
|---|---|---|
| `transactions.jsonl` | 거래 내역 | `{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "food", "memo": "점심", "tags": ["meal"]}` |
| `categories.jsonl` | 카테고리 | `{"name": "food"}` |
| `budgets.jsonl` | 월 예산 | `{"month": "2024-01", "amount": 500000}` |
| `meta.jsonl` | 마지막 발급 id 번호 | `{"last_tx_id": 12}` |
| `recurring.jsonl` | 반복 내역 규칙 (보너스) | `{"id": "RC-001", "name": "월급", "type": "income", "category": "salary", "amount": 3000000, "day": 25, "memo": ""}` |
| `backups/<시각>/` | 백업 폴더 (보너스) | `backups/20241221-150102/transactions.jsonl` ... |
| `app.log` | 명령 실행 시간과 오류 기록 | `2026-12-21 14:08:43 INFO cmd_list 실행 0.000초` |

JSONL을 고른 이유: 한 줄이 거래 하나라서 **한 줄씩 읽는 스트리밍**과 **끝에 한 줄 덧붙이기**가 자연스럽고, 메모에 쉼표가 들어가도 칸이 헷갈리지 않습니다.

## 명령 목록과 예시

| 명령 | 설명 | 입력 방식 |
|---|---|---|
| `add` | 거래 추가 | 대화형 |
| `list [-limit N]` | 최신순 목록 (기본 10건) | 옵션 |
| `search [-from] [-to] [-category] [-type] [-q] [-tag] [-limit]` | 조건 검색, 최신순 | 옵션 |
| `summary -month YYYY-MM [-top N]` | 월별 요약 + 예산 사용률/초과 경고 | 옵션 |
| `budget set -month YYYY-MM -amount 금액` / `budget show -month YYYY-MM` | 월 예산 설정/조회 | 옵션 |
| `category add/list/remove [이름]` | 카테고리 관리 (이름 생략 시 대화형) | 옵션/대화형 |
| `update -id <id> [-date] [-type] [-category] [-amount] [-memo] [-tags]` | 거래 수정 | 옵션 |
| `delete -id <id>` | 거래 삭제 | 옵션 |
| `import -from <csv>` | CSV 일괄 등록 | 옵션 |
| `export -out <csv> (-month YYYY-MM 또는 -from/-to)` | CSV 내보내기 (기간 조건 필수) | 옵션 |

```text
$ python -m budget_app add
날짜(YYYY-MM-DD): 2024-13-40
[오류] 존재하지 않는 날짜입니다: 2024-13-40
[힌트] 월은 01~12, 일은 그 달의 마지막 날까지 입력하세요.
날짜(YYYY-MM-DD): 2024-01-15
타입(income/expense): expense
카테고리: pet
[오류] 등록되지 않은 카테고리입니다: pet
[힌트] 등록된 카테고리: food, transport, rent, salary, etc / 새로 만들려면: category add
카테고리: food
금액(양수): 15000
메모(선택): 점심
태그(쉼표로 구분, 없으면 엔터): meal
[저장 완료] id=TX-000006

$ python -m budget_app list -limit 3
id        | date       | type    | category | amount | memo       | tags
----------+------------+---------+----------+--------+------------+----------
TX-000005 | 2024-01-20 | expense | food     | 30,000 | 저녁, 회식 | meal,team
TX-000006 | 2024-01-15 | expense | food     | 15,000 | 점심       | meal
TX-000004 | 2024-01-15 | expense | food     | 15,000 | 점심       | meal

$ python -m budget_app search -category food -q 회식
$ python -m budget_app search -from 2024-01-01 -to 2024-01-31 -type expense -tag meal

$ python -m budget_app category add cafe
[저장 완료] category=cafe
$ python -m budget_app category remove food
[오류] 'food' 카테고리를 쓰는 거래가 3건 있어 삭제할 수 없습니다.
[힌트] 먼저 해당 거래를 update -id <id> -category <다른 카테고리>로 옮기세요. 찾기: search -category food

$ python -m budget_app update -id TX-000006 -amount 18000 -memo "점심(수정)"
[수정 완료] id=TX-000006
$ python -m budget_app delete -id TX-999999
[오류] 없는 거래입니다: TX-999999
[힌트] list나 search로 id를 확인하세요.

$ python -m budget_app export -out export.csv -month 2024-01
[완료] export.csv (6 records)
```

예산을 넘기면 summary에 경고가 함께 나옵니다.

```text
예산: 200,000원 (사용률 115.0%)
[경고] 예산을 30,000원 초과했습니다!
```

## import/export CSV 스키마

UTF-8, 헤더 포함 (엑셀에서 저장한 BOM 포함 UTF-8도 읽습니다).

| column | required | 설명 |
|---|---|---|
| date | Y | YYYY-MM-DD |
| type | Y | income / expense |
| category | Y | 등록된 카테고리 |
| amount | Y | 양수 정수 |
| memo | N | 문자열 |
| tags | N | 쉼표(,) 구분 문자열 (CSV 안에서는 `"meal,team"`처럼 따옴표로 감쌈) |

import는 잘못된 줄을 건너뛰고 몇 번째 줄이 왜 건너뛰어졌는지 알려 줍니다. 필수 열이 헤더에 없으면 아무것도 가져오지 않고 오류로 끝냅니다.

## 설계 결정 (고정)

| 항목 | 결정 |
|---|---|
| 저장 형식 | JSONL |
| 저장 파일 | `transactions.jsonl`, `categories.jsonl`, `budgets.jsonl` (+ `meta.jsonl`) |
| 저장 폴더 | 기본 `./data`, `-data-dir`로 변경 |
| 카테고리 파일이 비었을 때 | **(안 A)** 기본 카테고리 자동 생성: food, transport, rent, salary, etc |
| update 방식 | **(안 A) 옵션 방식**: `update -id <id> [-date ...] [-type ...] [-category ...] [-amount ...] [-memo ...] [-tags ...]` (넣은 항목만 바뀜) |
| 사용 중인 카테고리 삭제 | **삭제를 막고** 몇 건이 쓰는지와 옮기는 방법을 안내 |
| 수정/삭제 저장 | 임시 파일에 다 쓴 뒤 `os.replace`로 **원자적 교체** |
| 최신순 기준 | 날짜가 늦은 순, 같은 날이면 나중에 등록한(id 번호가 큰) 순 |
| id | `TX-000001` 형식, 한 번 쓴 번호는 삭제 후에도 다시 쓰지 않음 |

## 구조: 계층별 책임

```
budget_app/
├── __main__.py    # 시작점 (python -m budget_app)
├── cli.py         # [CLI]    명령어 해석, 대화형 입력, 화면 출력
├── services.py    # [서비스] 실제 기능: 추가/검색/요약/예산/카테고리/CSV
├── storage.py     # [저장소] 파일 읽기/쓰기만: 제너레이터, append, 원자적 교체
├── models.py      # [모델]   데이터 모양(dataclass)과 입력 검증
├── decorators.py  # 공통 관심사: 오류 처리, 실행 시간 기록
└── formatters.py  # 출력 표 정렬 (한글 폭 계산)
tests/             # unittest 46개
examples/          # 시연용 CSV
```

| 계층 | 하는 일 | 하지 않는 일 |
|---|---|---|
| CLI | 입력 받기, 출력하기 | 계산, 파일 접근 |
| 서비스 | 기능 계산, 규칙 확인 (예: 사용 중 카테고리 삭제 금지) | `print`, 파일 형식 처리 |
| 저장소 | JSONL 읽기/쓰기 | 업무 규칙 판단 |
| 모델 | 값이 올바른지 판단 | 파일·화면 |

## 오류 처리와 종료 코드

모든 오류는 스택트레이스 대신 `[오류] 원인`과 `[힌트] 해결 방법`으로 출력합니다.

| 코드 | 의미 |
|---|---|
| 0 | 정상 종료 |
| 1 | 사용자가 고칠 수 있는 오류 (잘못된 입력, 없는 id, 깨진 저장 파일, 잘못된 경로 등) |
| 2 | 명령어/옵션 형식 오류 (예: `-limit abc`, 필수 옵션 누락) |
| 3 | 예상하지 못한 오류 (화면에는 짧은 안내만, 자세한 내용은 `data/app.log`) |
| 130 | Ctrl+C로 중단 |

## 보너스 과제

4가지 모두 구현했습니다.

### 1. 백업 (`backup`)

```text
$ python -m budget_app backup
[백업 완료] data/backups/20241221-150102

$ python -m budget_app backup -list
- 20241221-150102

$ python -m budget_app backup -restore 20241221-150102
[복구 완료] 20241221-150102 시점으로 되돌렸습니다.
[안내] 되돌리기 직전 상태도 20241221-150530 에 백업해 두었습니다.
```

- 저장 파일을 시각이 붙은 폴더(`data/backups/YYYYMMDD-HHMMSS/`)에 복사합니다. 같은 초에 두 번 만들면 `-2`가 붙습니다.
- 되돌리기 전에 현재 상태를 **자동으로 한 번 더 백업**해서, 잘못 되돌려도 다시 되돌릴 수 있습니다.
- 되돌릴 때도 파일마다 임시 파일 + `os.replace`로 교체합니다.
- 백업 이름은 목록에 있는 것만 받습니다 (`../` 같은 경로 차단).
- 되돌린 뒤에도 백업 이후에 발급한 id는 다시 쓰지 않습니다.

### 2. 반복 내역 (`recurring`)

```text
$ python -m budget_app recurring add -name 월급 -type income -category salary -amount 3000000 -day 25
[저장 완료] RC-001 월급: 매달 25일 income 3,000,000원
$ python -m budget_app recurring add -name 월세 -type expense -category rent -amount 500000 -day 31 -memo "원룸 월세"
[저장 완료] RC-002 월세: 매달 31일 expense 500,000원

$ python -m budget_app recurring apply -month 2024-02
  [생성] TX-000001 2024-02-25 salary 3,000,000원 (월급)
  [생성] TX-000002 2024-02-29 rent 500,000원 (원룸 월세)
[완료] created=2, skipped=0, failed=0

$ python -m budget_app recurring apply -month 2024-02      # 두 번 실행해도 중복 생성 없음
  [건너뜀] RC-001 월급: 2024-02에 이미 만들었습니다.
  [건너뜀] RC-002 월세: 2024-02에 이미 만들었습니다.
[완료] created=0, skipped=2, failed=0

$ python -m budget_app recurring list
$ python -m budget_app recurring remove -id RC-002
```

- **규칙 기반 생성**: `day=31`이면 2월은 28일(윤년 29일), 4월은 30일처럼 그 달의 마지막 날로 맞춥니다.
- **중복 방지**: 만든 거래에 `recurring:RC-001` 태그를 붙이고, 같은 달에 이 태그가 이미 있으면 건너뜁니다.
- **예외 처리**: 1~31이 아닌 날, 없는 카테고리, 규칙이 없는데 apply, 규칙 등록 후 카테고리가 삭제된 경우(그 규칙만 `[실패]`로 알리고 나머지는 계속)

### 3. 출력 포맷 테이블 정렬

외부 라이브러리 없이 `formatters.py`에서 칸을 맞춥니다. 한글은 콘솔에서 두 칸을 차지하므로
`unicodedata.east_asian_width`로 화면 폭을 계산하고, 금액은 오른쪽 정렬 + 천 단위 쉼표로 표시합니다.

### 4. 저장 원자성 강화

update/delete/카테고리 삭제/예산 변경/복구는 모두 임시 파일에 쓴 뒤 `os.replace`로 교체합니다 (`storage.py` `rewrite_jsonl`).
테스트에서 쓰는 도중 일부러 오류를 내도 원본이 그대로이고 임시 파일도 남지 않는 것을 확인했습니다.

## 과제 목표 답변

### ① 파일 기반 저장으로 CRUD·검색·요약·입출력 구현

데이터를 JSONL 파일 3개(거래·카테고리·예산)로 나눠 `./data`에 영구 저장합니다.

- **추가**는 파일 끝에 한 줄만 덧붙입니다 (`storage.py` `append_jsonl`, `"a"` 모드). `"w"` 모드는 여는 순간 기존 내용을 지우기 때문에 추가에는 쓰지 않습니다.
- **수정·삭제**는 파일 중간을 바꿔야 하므로 전체를 다시 쓰는데, 원본에 바로 쓰다가 중간에 오류가 나면 데이터가 날아갑니다. 그래서 **임시 파일에 새 내용을 다 쓴 뒤 `os.replace`로 한 번에 바꿔치기**합니다 (`storage.py` `rewrite_jsonl`). 테스트에서 쓰는 도중 일부러 오류를 내도 원본이 그대로인 것을 확인했습니다.
- 검색·요약·CSV 입출력은 `services.py`의 `search`, `summary`, `import_csv`, `export_csv`가 담당합니다.

### ② 계층(모델/저장소/서비스/CLI)의 책임

식당에 비유하면 CLI는 주문받는 홀 직원, 서비스는 요리사, 저장소는 창고 관리인, 모델은 레시피 기준표입니다.
`services.py`에는 `print`가 하나도 없습니다. 결과를 값(`MonthlySummary` 등)으로 돌려주고 출력은 `cli.py`만 합니다.
그래서 콘솔 대신 웹 화면을 만들더라도 서비스는 그대로 쓸 수 있고, 테스트도 화면 글자가 아니라 숫자로 바로 확인합니다.
저장 형식을 CSV로 바꾸고 싶으면 `storage.py`만 고치면 됩니다.

### ③ `yield` 제너레이터로 스트리밍 처리하는 이유와 동작

```python
def iter_jsonl(path):                      # storage.py
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            ...
            yield json.loads(line)         # 한 줄을 내보내고 그 자리에서 멈춤
```

`return`은 값을 주고 함수가 끝나지만, `yield`는 값을 하나 주고 그 자리에서 멈췄다가 다음 값을 요청받으면 멈춘 자리부터 이어서 실행합니다.
그래서 메모리에는 항상 한 줄만 있습니다. 최신순 N건은 전체 정렬 대신 `heapq.nlargest(N, 제너레이터)`로 상위 N건만 유지하며 고릅니다 (`services.py` `list_recent`).

거래 30만 건(38.4MB)으로 실측한 결과:

| 방법 | 최대 메모리 |
|---|---|
| 전부 리스트로 읽고 정렬 | 167.0 MB |
| 제너레이터 + `heapq.nlargest` (`list -limit 10`) | 0.1 MB |
| 제너레이터 (`summary`) | 0.0 MB |

### ④ 데코레이터로 공통 관심사 분리

```python
@handle_errors   # 오류 → [오류] 원인 + [힌트], 종료 코드 반환
@timed           # 실행 시간 → data/app.log
def cmd_list(svc: BudgetService, args: argparse.Namespace) -> int:
    ...          # 기능만
```

데코레이터는 원래 함수를 고치지 않고 앞뒤에 공통 기능을 덧붙이는 포장지입니다 (`decorators.py`).
오류 처리를 명령 10개에 복사하면 안내 문구를 바꿀 때 10군데를 고쳐야 하지만, 데코레이터로 모으면 한 곳만 고치면 되고 명령 함수는 기능에만 집중합니다.

### ⑤ 타입 힌트로 입출력 계약 명확히 하기

```python
def parse_amount(text: str | int) -> int:                          # models.py
def cmd_list(svc: BudgetService, args: argparse.Namespace) -> int:  # cli.py
def handle_errors(func: Callable[P, int]) -> Callable[P, int]:     # decorators.py
```

- `parse_amount`는 문자열이나 정수를 받아 **반드시 정수**를 돌려준다고 약속하므로, 쓰는 쪽은 결과를 바로 더할 수 있습니다.
- 모든 명령 함수는 `-> int`(종료 코드)를 약속하고, `handle_errors`도 "int를 돌려주는 함수를 받아 int를 돌려주는 함수로 포장한다"고 약속합니다. 그래서 오류가 나도 `main`은 항상 종료 코드를 받습니다.
- 함수 안을 읽지 않아도 무엇을 넣고 무엇이 나오는지 보이고, 편집기가 약속과 다르게 쓴 곳을 미리 경고해 줍니다.

## 요구사항 점검표

| 요구사항 | 상태 | 위치 |
|---|---|---|
| 10개 기능 (add/list/search/summary/budget/category/update/delete/import/export) | ✅ | `cli.py`, `services.py` |
| 테스트 | ✅ 46개 | `tests/` |
| 모든 명령 `-help` | ✅ | `cli.py` |
| 옵션 `-` 표기 (`--`도 허용) | ✅ | `cli.py` `_opt` |
| add 대화형 입력, 틀리면 재입력 | ✅ | `cli.py` `ask` |
| Transaction 필드 (id/type/date/amount/category/memo/tags), dataclass | ✅ | `models.py` |
| 클래스 2개 이상 | ✅ | Transaction, Budget, TransactionRepository, CategoryStore, BudgetStore, BudgetService 등 |
| 입력 검증 (날짜, 0/음수 금액, type, 없는 category) | ✅ | `models.py`, `services.py` |
| JSONL, 저장 파일 3개 이상, `./data` 기본, `-data-dir` 변경 | ✅ | `storage.py` |
| 첫 실행 시 파일 자동 생성 + 안내 | ✅ | `services.py`, `cli.py` |
| list 최신순, `-limit`, 스트리밍 | ✅ | `services.py` `list_recent` |
| update/delete, 없는 id 처리, 원자적 교체 | ✅ | `storage.py` `rewrite_jsonl` |
| search 6가지 조건, 최신순, 스트리밍 | ✅ | `services.py` `search` |
| summary 수입/지출/잔액/TOP N, 데이터 없음 | ✅ | `services.py` `summary` |
| budget 저장, 사용률(%), 초과 경고 | ✅ | `services.py`, `cli.py` |
| 사용 중 카테고리 삭제 처리 | ✅ (삭제 막음) | `services.py` `remove_category` |
| import/export CSV 스키마, export 기간 조건 필수 | ✅ | `services.py` |
| 데코레이터 1개 이상 적용 | ✅ (2개) | `decorators.py` |
| 스택트레이스 금지, 원인 + 힌트, 오류 시 종료 코드 ≠ 0 | ✅ | `decorators.py` |
| 모듈 3개 이상 | ✅ (7개) | `budget_app/` |
| 표준 라이브러리만, Python 3.10+ | ✅ | |
| 보너스: 백업 (타임스탬프, 복구) | ✅ | `storage.py` `BackupManager` |
| 보너스: 반복 내역 (규칙 기반 생성, 중복 방지) | ✅ | `models.py` `RecurringRule`, `services.py` `apply_recurring` |
| 보너스: 표 정렬 출력 | ✅ | `formatters.py` |
| 보너스: 저장 원자성 강화 (임시 파일 + rename) | ✅ | `storage.py` `rewrite_jsonl` |
