# 조사 예제에서 확인한 인터페이스

## 그래프 입출력과 질문 재실행

`server.py:108`의 `preview`, `server.py:120`의 `choose_scope`,
`server.py:156`의 `to_input`, `server.py:162`의 `to_result`에서
MCP 인자를 메시지 상태로 변환하고 미리보기가 포함된 폼을 구성합니다.
메시지와 업무 결과가 SDK에 전달되도록 변환해야 합니다. 질문 노드는 재개할 때
처음부터 실행되므로 모델 호출을 앞 노드에 두고 그 응답을 체크포인트에 남깁니다.
현재 코드는 직접 `HumanMessage`를 만들고 `content`와 `structuredContent`를 반환합니다.

현행 API

```python
server.graph_tool(name, graph, to_input=to_input, to_result=to_result, **options)
```

제안 API

```python
server.graph_tool(name, graph, adapter=message_state_adapter, **options)
```

여러 예제가 같은 입출력 변환기를 재사용할 수 있습니다. 질문을 재실행하는 방식은 그대로 적용됩니다.

`tests/test_research_example.py:359`의 `test_question_replay_through_langchain_tool`은
읽기 전용 도구 호출 직후와 도구 호출 도중에 같은 질문을 하는 경로를 비교합니다.
두 경로 모두 노드 재실행으로 읽기가 두 번 일어나는지, 첫 메시지의 타입과 내용이
유지되는지, 최종 답변에서 메시지가 두 개로 계산되는지 확인합니다.
이 테스트의 루프백 동작은 유닉스 계열 환경에서 확인해야 합니다.

## 확장 클라이언트 요청

`tests/test_research_example.py:68`의 `CLAIMS`와 `:131`의 `request`에서 공식 SDK로 배정된
Task ID를 조회하고 확장 결과를 읽습니다. SDK는 명시적으로 등록한 결과 모델을
사용하고 `name_param`으로 `Mcp-Name`을 설정합니다. 예제마다 이 코드를 작성해야
하므로 공통 클라이언트에 관한 [#51](https://github.com/lsmman/mcp-extensions-kit/issues/51)에
관련 맥락을 제공합니다.

현행 API

```python
await client.send_request(TaskRequest(method="tasks/get", params={"taskId": task_id}), ExtensionResult)
```

제안 API

```python
await tasks.get(client, task_id)
```

확장 요청 모델과 이름 헤더 설정을 공통 어댑터에서 관리할 수 있습니다.

## LangChain 직접 import

`server.py:11`에서 모델, 메시지, 도구를 직접 가져옵니다. 현재 잠금 파일은
전이 의존성으로 `langchain-core==1.8.5`를 설치합니다. 직접 사용하는 패키지이므로
명시적 의존성으로 선언할지 [#72](https://github.com/lsmman/mcp-extensions-kit/issues/72)에서
결정합니다.

현행 API

```python
from langchain_core.language_models import BaseChatModel
```

제안된 설치 구성에서 사용하는 API

```python
# A direct, declared langchain-core dependency supplies this same import.
from langchain_core.language_models import BaseChatModel
```

그래프 코드의 사용법은 같습니다. 의존 관계가 명시되어 전이 의존성이 바뀌어도
예제 import의 요구 사항을 알 수 있습니다.
