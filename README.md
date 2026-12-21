# budget-app: 파일 기반 콘솔 가계부

코디세이 과제: Python 표준 라이브러리만으로 만드는 콘솔 가계부입니다.
제너레이터 스트리밍, 데코레이터, 타입 힌트, 모듈 분리를 적용합니다.

> 진행 상황: 8단계 완료 (예외 상황 점검). 10개 명령이 모두 동작합니다.

테스트 실행: `python -m unittest -v`

## 실행 방법

Python 3.10 이상이 필요하며, 따로 설치할 라이브러리는 없습니다.

```bash
python -m budget_app -help            # 전체 명령 보기
python -m budget_app list -help       # 명령별 사용 방법 보기
python -m unittest -v                 # 테스트 실행
```

옵션은 `-limit`처럼 `-` 하나로 씁니다. `--limit`도 똑같이 동작합니다.
저장 폴더를 바꾸려면 `-data-dir <폴더>`를 붙입니다 (명령 앞뒤 어디든 가능).

## 저장 파일 위치와 형식

- 위치: 기본 `./data/` (처음 실행할 때 자동으로 만들고 기본 카테고리를 등록합니다)
- 형식: JSONL (UTF-8, 한 줄에 JSON 객체 하나)

| 파일 | 한 줄 예시 |
|---|---|
| `transactions.jsonl` | `{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "food", "memo": "점심", "tags": ["meal"]}` |
| `categories.jsonl` | `{"name": "food"}` |
| `budgets.jsonl` | `{"month": "2024-01", "amount": 500000}` |
| `meta.jsonl` | `{"last_tx_id": 12}` (마지막 발급 번호: 삭제한 거래의 id를 다시 쓰지 않기 위함) |
| `app.log` | 명령 실행 시간과 오류 기록 (데코레이터가 남김) |

## 주요 명령 예시

```text
$ python -m budget_app add
날짜(YYYY-MM-DD): 2024-13-40
[오류] 존재하지 않는 날짜입니다: 2024-13-40
[힌트] 월은 01~12, 일은 그 달의 마지막 날까지 입력하세요.
날짜(YYYY-MM-DD): 2024-01-15
타입(income/expense): expense
카테고리: food
금액(양수): 15000
메모(선택): 점심
태그(쉼표로 구분, 없으면 엔터): meal
[저장 완료] id=TX-000001

$ python -m budget_app list -limit 3
id        | date       | type    | category |    amount | memo | tags
----------+------------+---------+----------+-----------+------+-----
TX-000001 | 2024-01-15 | expense | food     |    15,000 | 점심 | meal
TX-000002 | 2024-01-14 | income  | salary   | 3,000,000 |      |

$ python -m budget_app search -category food -from 2024-01-01 -to 2024-01-31 -q 점심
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

$ python -m budget_app category add cafe        # 이름을 생략하면 대화형으로 물어봄
$ python -m budget_app category remove food
[오류] 'food' 카테고리를 쓰는 거래가 2건 있어 삭제할 수 없습니다.
[힌트] 먼저 해당 거래를 update -id <id> -category <다른 카테고리>로 옮기세요. 찾기: search -category food

$ python -m budget_app update -id TX-000001 -amount 18000 -memo "점심(수정)"
$ python -m budget_app delete -id TX-000001
$ python -m budget_app export -out export.csv -month 2024-01
[완료] export.csv (4 records)
$ python -m budget_app import -from import.csv
[완료] imported=4, skipped=0
```

## 스트리밍 처리 효과 (실측)

거래 30만 건(38.4MB) 파일로 측정한 결과입니다.

| 방법 | 최대 메모리 |
|---|---|
| 전부 리스트로 읽고 정렬 | 167.0 MB |
| 제너레이터 + `heapq.nlargest` (`list -limit 10`) | 0.1 MB |
| 제너레이터 (`summary`) | 0.0 MB |

## 종료 코드

| 코드 | 의미 |
|---|---|
| 0 | 정상 종료 |
| 1 | 사용자가 고칠 수 있는 오류 (잘못된 입력, 없는 id 등) |
| 2 | 명령어/옵션 형식 오류 (argparse) |
| 3 | 예상하지 못한 오류 (자세한 내용은 `data/app.log`) |
| 130 | Ctrl+C로 중단 |

## 설계 결정 (고정)

| 항목 | 결정 |
|---|---|
| 저장 형식 | JSONL (한 줄에 JSON 객체 하나) |
| 저장 파일 | `transactions.jsonl`, `categories.jsonl`, `budgets.jsonl` |
| 저장 폴더 | 기본 `./data`, `-data-dir`로 변경 가능 |
| 카테고리 파일이 비었을 때 | 기본 카테고리 자동 생성 (food, transport, rent, salary, etc) |
| update 방식 | 옵션 방식: `update -id <id> [-date ...] [-type ...] [-category ...] [-amount ...] [-memo ...] [-tags ...]` |
| 사용 중인 카테고리 삭제 | 삭제를 막고 안내 메시지 출력 |
| 수정/삭제 저장 | 임시 파일에 쓴 뒤 `os.replace`로 원자적 교체 |

## 폴더 구조

```
budget_app/
├── __main__.py    # 시작점 (python -m budget_app)
├── cli.py         # 명령어 해석, 대화형 입력
├── models.py      # Transaction 데이터 모양 + 입력 검증
├── storage.py     # 파일 읽기/쓰기 (제너레이터, 원자적 저장)
├── services.py    # 실제 기능 (검색, 요약, 예산 계산 등)
├── decorators.py  # 오류 처리, 실행 시간 측정
└── formatters.py  # 출력 표 정렬
```

## 명령 목록

| 명령 | 설명 |
|---|---|
| `add` | 거래 추가 (대화형 입력) |
| `list -limit N` | 거래 목록 (최신순) |
| `search -from -to -category -type -q -tag` | 조건 검색 (최신순) |
| `summary -month YYYY-MM -top N` | 월별 요약 + 예산 사용률 |
| `budget set -month YYYY-MM -amount 금액` | 월 예산 설정 |
| `category add/list/remove` | 카테고리 관리 |
| `update -id <id> [...]` | 거래 수정 |
| `delete -id <id>` | 거래 삭제 |
| `import -from <csv>` | CSV 가져오기 |
| `export -out <csv> -month YYYY-MM` 또는 `-from -to` | CSV 내보내기 |

## import/export CSV 스키마

UTF-8, 헤더 포함.

| column | required | 설명 |
|---|---|---|
| date | Y | YYYY-MM-DD |
| type | Y | income / expense |
| category | Y | 등록된 카테고리 |
| amount | Y | 양수 정수 |
| memo | N | 문자열 |
| tags | N | 쉼표(,) 구분 문자열 |
