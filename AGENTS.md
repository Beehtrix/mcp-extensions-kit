# AGENTS.md

이 저장소에서 작업하는 에이전트를 위한 안내입니다.

## 먼저 읽을 파일

1. [`docs/design.md`](docs/design.md): 목표, 완료 조건, 모듈 인터페이스, 제외한 기능
2. [`src/mcp_extensions_kit/contracts.py`](src/mcp_extensions_kit/contracts.py): 공용 타입과 프로토콜
3. [`docs/architecture.md`](docs/architecture.md), [`docs/flows.md`](docs/flows.md), [`docs/implementation-basis.md`](docs/implementation-basis.md): 구조, 기능별 흐름, 구현 근거
4. [`HISTORY.md`](HISTORY.md): 결정한 내용과 이유, 진행 상황
5. [`docs/reference-implementations.md`](docs/reference-implementations.md): 참고 구현과 라이선스. 코드를 복사하지 마세요.

## 명령어

```bash
uv sync
uv run pytest
uv run pytest tests/test_state.py
uv run ruff check .
```

## 역할

- **리드**는 `contracts.py`, `pyproject.toml`, `docs/`, `README.md`, `AGENTS.md`, `HISTORY.md`, `examples/`를 관리하고 최종 결과를 검증합니다.
- **개발자 에이전트**는 맡은 모듈과 테스트 파일만 수정합니다. 다른 파일을 바꿔야 하면 직접 고치지 말고 리드에게 알립니다.
- 설계가 모호하거나 서로 맞지 않으면 임의로 바꾸지 않습니다. 더 안전한 방식을 택하고 보고서에 적습니다.

## 코드 규칙

- 코드, 주석, 변수 이름은 영어로 쓰고, 문서는 한국어로 씁니다.
- 필요한 기능만 단순하게 구현합니다. 요청하지 않은 옵션이나 추상화는 추가하지 않습니다.
- 주석에는 코드만으로 알기 어려운 이유를 적습니다.
- 의존성을 추가하지 않습니다. `mcp`는 `2.3.0`으로 고정합니다. 버전을 올리려면 `task`와 `upload_required`의 HTTP 응답을 다시 확인해야 합니다.

## 테스트 규칙

- 테스트를 먼저 작성하고, 기대한 이유로 실패하는지 확인한 뒤 구현합니다.
- 비동기 테스트는 `anyio.run(...)`으로 실행합니다. pytest 플러그인을 추가하지 않습니다.
- 외부 네트워크를 사용하지 않습니다. 파일은 `tmp_path`에 만들고, 시간은 `clock`으로 조절합니다.
- 바뀔 수 있는 기본값은 테스트에 숫자로 다시 적지 않습니다. 스펙에서 정한 값은 그대로 확인합니다.
- 정상 동작과 함께 거부, 경쟁 상태, 재시작도 테스트합니다.

## 반드시 지킬 안전 규칙

- 확장 기능은 **요청할 때마다** 확인합니다. `{}`도 선언한 것이므로 `is not None`으로 확인합니다.
- `requestState`, 파일 정보, 답변, 헤더는 모두 조작될 수 있다고 봅니다.
- 부작용은 모든 검증과 승인이 끝난 뒤 실행합니다.
- Task ID는 저장이 끝난 뒤에만 반환합니다.
- 다른 사용자의 Task와 없는 Task에는 같은 오류를 보냅니다.
- 토큰, 서명된 URL, `requestState`, 파일 내용, 예외 메시지를 응답이나 로그에 노출하지 않습니다. 서버 로그에 예외를 남길 때도 비밀값이 들어가지 않게 합니다.

## 완료 보고

다음 내용을 보고합니다. 실행하지 않은 검사를 통과했다고 쓰지 않습니다.

- 수정한 파일
- 실행한 명령과 실제 결과
- 설계와 다르게 구현한 부분과 남은 문제
- 다른 작업에도 쓸 수 있는 교훈 한 줄(없으면 "없음")

커밋과 push는 사용자가 요청할 때만 합니다.
