# budget-app: 파일 기반 콘솔 가계부

코디세이 과제: Python 표준 라이브러리만으로 만드는 콘솔 가계부입니다.
제너레이터 스트리밍, 데코레이터, 타입 힌트, 모듈 분리를 적용합니다.

> 진행 상황: 5단계 (서비스: 추가·목록·검색·요약·예산·카테고리·CSV). 기능은 단계별로 채워 갑니다.

테스트 실행: `python -m unittest -v`

## 실행 방법

Python 3.10 이상이 필요하며, 따로 설치할 라이브러리는 없습니다.

```bash
python -m budget_app -help            # 전체 명령 보기
python -m budget_app list -help       # 명령별 사용 방법 보기
```

옵션은 `-limit`처럼 `-` 하나로 씁니다. `--limit`도 똑같이 동작합니다.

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
