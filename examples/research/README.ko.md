# 가상 계정 조사

루프백 서버, 가상 계정 두 개, 로컬 SQLite 파일, 오프라인 채팅 모델을 사용합니다.
외부 자격 증명이 필요하지 않습니다. 유닉스 계열 환경과 Python 3.11–3.13에서 실행합니다.

저장소 루트에서 로컬 키를 생성하고 서버를 실행합니다.

```sh
export RESEARCH_DATA_DIR="$(mktemp -d)"
export RESEARCH_KEY="$(uv run --locked python -c 'import secrets; print(secrets.token_hex(32))')"
uv run --locked python -m examples.research.server
```

기본 MCP 주소는 `http://127.0.0.1:8765/mcp`입니다. 대기 중인 작업을 재개하려면
다시 실행할 때 환경 변수에 같은 키와 데이터 디렉터리를 설정합니다.

클라이언트는 `skills/list`에서 `scope-account-research`를 찾고
`SKILL.md` 리소스의 크기와 SHA-256을 확인합니다.
`fixtures/accounts.csv`를 `import_accounts`에 사용합니다.

```csv
account_id
A-01
A-02
```

파일을 올리고 도구를 다시 호출해 받은 목록 ID를 `research_accounts`에 전달합니다.
폼은 저장된 미리보기와 함께 “2개 계정에서 어디까지 조사할까요?”라고 묻습니다.
업종만 조사하려면 `account`, 담당 역할도 포함하려면 `account_and_role`을 선택합니다.
질문을 거절하거나 답변 대기 중 작업을 취소하면 상세 조사와 보고서 생성이 중단됩니다.
클라이언트의 조회 기한이 끝나면 다시 연결해 같은 작업 ID로 대기 중인 질문에 답할 수 있습니다.

작업이 완료되면 보고서 ID를 `export_report`에 전달합니다.
`report.csv`에는 `A-01`과 `A-02`의 행과 근거 ID `S-01`과 `S-02`가 있습니다.
기본 열은 `account_id,sector,source_id`입니다. 역할을 포함하면 `role` 열에
`buyer`와 `ops`가 추가됩니다.

`research-v1`은 저장된 작업을 같은 그래프로 재개하기 위한 버전이며, 진행 중인
작업과 호환되지 않는 변경을 하면 이 값을 바꿉니다.

실제 `BaseChatModel` 구현을 사용하려면 서버를 생성할 때 전달합니다.

```python
from examples.research.server import create_server

server = create_server(keys=keys, data_dir=data_dir, port=8765, model=chat_model)
```

공식 SDK 클라이언트와 자식 서버 프로세스로 예제를 확인합니다.

```sh
uv run --locked pytest tests/test_research_example.py
uv run --locked ruff check .
```
