"""콘솔 가계부 (budget_app).

계층 구조
- models.py     : 데이터 모양(Transaction 등)과 입력 검증
- storage.py    : 파일 읽기/쓰기 (JSONL, 제너레이터 스트리밍, 원자적 저장)
- services.py   : 실제 기능 (추가, 검색, 요약, 예산 계산 등)
- decorators.py : 공통 관심사 (오류 처리, 실행 시간 측정)
- formatters.py : 콘솔 출력 모양 (표 정렬)
- cli.py        : 명령어 해석과 대화형 입력
"""

__version__ = "0.1.0"
