# MCP 새 기능 참고 구현 모음

> 조사일: 2026-12-01 · 기준: MCP `2026-07-28`, 공식 SDK v2

이 문서는 **기능별로 어떤 코드를 참고할지** 정리한 자료입니다. 그대로 가져다 쓸 제품을 추천하는 목록이 아닙니다. 한 프로젝트가 모든 기능을 갖춘 경우는 드물기 때문에, 프로젝트마다 참고할 부분이 다릅니다.

배경과 구현 검토 내용은 [구현 검토 노트](mcp-extensions-implementation-note.md)에 있습니다. 노트에는 아직 고치지 않은 내용이 있으므로, 이 문서와 다르면 공식 스펙을 먼저 확인하세요.

## 읽는 방법

| 표시 | 의미 |
|---|---|
| **코드** | 저장소의 소스에서 해당 코드를 확인함. 배포판에 포함됐는지는 별도로 확인해야 함 |
| **배포** | 배포된 패키지에서 해당 코드를 확인함 |
| **조사** | 프로젝트 문서나 Codex 조사에서 나온 내용. 코드로 다시 확인하지 않음 |

- **실행해 본 구현은 없습니다.** "코드"와 "배포"는 해당 코드가 있다는 뜻입니다. 스펙을 모두 지키거나 정상 동작한다는 뜻은 아닙니다.
- 일부 항목은 주요 이름을 검색하고 관련 부분만 읽어 확인했습니다. 파일 전체를 검토한 것은 아닙니다.
- 소스 링크는 조사 당시의 커밋이나 태그로 고정했습니다. 배포 패키지를 확인한 항목도 소스 링크는 다른 시점의 코드일 수 있습니다.
- "찾지 못함"은 이번 조사 범위에서 찾지 못했다는 뜻입니다.
- 코드를 복사하기 전에 해당 파일의 라이선스를 다시 확인하세요.

## 한눈에 보기

| 만들려는 것 | 먼저 볼 구현 | 참고할 부분 |
|---|---|---|
| `requestState` 보호 | Python SDK, `django-stateless-mcp` | 암호화, 만료, 사용자·요청 바인딩, 키 교체 |
| Elicitation과 LangGraph 연결 | `langchain.mcp`, `@langchain/mcp-adapters` | 질문을 `interrupt()`로 바꾸고 답을 다시 보내는 과정 |
| Tasks 서버와 저장소 | FastMCP, Mastra | 작업 실행, 추가 입력, 사용자별 접근 제한 |
| Tasks와 워크플로 엔진 연결 | Tachyon, `durable-async-mcp`, Conductor | Temporal·Conductor 실행과 Task 연결 |
| LangGraph의 Tasks 클라이언트 | `uipath-langchain` | `taskId`를 저장하고, 재개할 때 도구를 다시 호출하지 않는 방법 |
| Skills 제공 | 공식 TS SDK, FastMCP, `agentskills-mcp-extension` | 파일 목록과 해시 생성, 파일 제공 |
| Skills 설치와 검증 | fast-agent, skillhop, `mcp-skillpin` | 해시 확인, 출처 기록, 테스트용 서버 |
| Files 서버 | Memento, PDF-Tools | 2단계 업로드, 다운로드, S3 저장소 |
| Files 게이트웨이 | Archestra(구조만 참고) | 업로드 중계와 전송 대상 확인 |
| 구버전 서버 연결 | `mcp-uplift` | 기존 stdio 서버를 새 방식으로 변환 |

## 1. 기본 구조와 `requestState`

세션 없는 서버, `server/discover`, MRTR은 공식 SDK에 있으므로 새로 만들지 않습니다. TypeScript는 SDK v2를 설치하는 것만으로 새 방식이 켜지지 않습니다. [전환 문서](https://ts.sdk.modelcontextprotocol.io/v2/migration/support-2026-07-28)에서 진입점을 확인하세요.

| 구현 | 근거 | 참고할 부분 | 주의할 점 |
|---|---|---|---|
| [공식 Python SDK 2.3.0](https://github.com/modelcontextprotocol/python-sdk/blob/v2.3.0/src/mcp/server/request_state.py) (MIT) | 배포 | 기본 AES-GCM 보호. 만료, 사용자·요청 바인딩, 키 교체 | 한 번만 쓰도록 막는 기능은 서버에서 따로 구현 |
| [공식 TypeScript SDK 2.4.0](https://ts.sdk.modelcontextprotocol.io/v2/servers/input-required) | 배포 | `inputRequired`, 선택해서 쓰는 HMAC 코덱 | HMAC은 변조만 막고 내용은 암호화하지 않음. 사용자·요청 바인딩은 직접 설정. 사용할 파일의 라이선스 확인 필요 |
| [`django-stateless-mcp` 0.1.11](https://github.com/Streamlined-Analytics/django-stateless-mcp/blob/d60a8ef5122f45d0ba2703f5b97a747ab92b04da/src/django_stateless_mcp/security.py) (MIT) | 배포 | Django의 `SECRET_KEY`와 `SECRET_KEY_FALLBACKS`로 이전 키까지 지원 | 공식 Python SDK의 보호 기능을 사용. 별 2개 |
| [`openbao-mcp-requeststate`](https://github.com/Liquid-Reply/openbao-mcp-requeststate/blob/d243def21c70367dd8445efaa95a1f84ca171701/baostate.py) (**라이선스 없음**) | 코드 | 외부 키 저장소를 쓰는 `TransitCodec`, 일회용 처리를 맡는 `SingleUse` | 코드를 복사하지 말고 구조만 참고 |
| [`mcp-uplift` 0.2.6](https://github.com/MohibShaikh/mcp-uplift/blob/0aa401efbf1a5f81df1ea84bfea690524da1a65b/src/mrtr.js) (MIT) | 배포 | 구버전 stdio 서버의 질문을 MRTR로 변환 | 대기 중인 요청을 메모리에만 저장해 재시작하면 사라짐. 8월 15일 이후 업데이트 없음 |

게이트웨이는 [IBM ContextForge](https://github.com/IBM/mcp-context-forge)(Apache-2.0)와 [Microsoft MCP Gateway](https://github.com/microsoft/mcp-gateway)(MIT)도 후보입니다. 두 프로젝트의 지원 기능은 **조사** 단계입니다.

## 2. Elicitation

| 구현 | 근거 | 참고할 부분 | 주의할 점 |
|---|---|---|---|
| [`langchain.mcp` 1.5.2](https://github.com/langchain-ai/langchain/blob/4c8950d6b046daf5dca0e95afd2a9f94317beb32/libs/langchain_v1/langchain/mcp/elicitation.py) (MIT) | 배포 | 질문마다 `interrupt()`를 호출하고, 답과 `requestState`를 다시 보냄 | 베타. 재개하면 도구를 처음부터 다시 호출 |
| [`@langchain/mcp-adapters` 2.0.3](https://github.com/langchain-ai/langchainjs/blob/f8879c4b43152a82ca5282306b19df1b84b3dd65/libs/langchain-mcp-adapters/src/elicitation.ts) (MIT) | 배포 | 같은 과정을 TypeScript로 구현 | 재개하면 도구를 처음부터 다시 호출 |
| [LangGraph Agent Server](https://docs.langchain.com/langsmith/server-mcp-elicitation) (`langgraph-api` 0.19.1, **Elastic-2.0**) | 배포 | `interrupt()`를 `input_required`로 변환. `requestState`를 에이전트·도구·인자와 연결 | MIT가 아님. 코드를 복사하지 말고 구조만 참고 |

**다시 실행될 때의 위험:** 결제나 삭제는 필요한 답을 모두 받은 뒤 실행하고, 중복 실행도 막아야 합니다. [LangGraph 문서](https://docs.langchain.com/langsmith/server-mcp-elicitation)에 따르면 다시 실행할 때 질문이 나오지 않으면, 저장된 답을 쓰지 않고도 오류 없이 끝날 수 있습니다. 승인이 필요한 작업은 실행 직전에 서버에서 승인을 확인해야 합니다.

## 3. Tasks

### 서버, 저장소, 워크플로 엔진

| 구현 | 근거 | 참고할 부분 | 주의할 점 |
|---|---|---|---|
| FastMCP Tasks 4.2.6: [서버](https://github.com/PrefectHQ/fastmcp/blob/b8a520814f68c1321765daed4921ad752475d790/fastmcp_tasks/fastmcp_tasks/extension.py), [추가 입력 저장](https://github.com/PrefectHQ/fastmcp/blob/b8a520814f68c1321765daed4921ad752475d790/fastmcp_tasks/fastmcp_tasks/input_store.py) (Apache-2.0) | 배포 | `tasks/get`, `tasks/update`, `tasks/cancel`, Docket 실행 환경, Redis에 추가 입력 저장 | [#6800](https://github.com/PrefectHQ/fastmcp/issues/6800)에 프록시를 거치면 동기 호출로 바뀐다는 보고가 있음(직접 재현하지 않음) |
| [Mastra `@mastra/mcp` 2.11.0](https://github.com/mastra-ai/mastra/blob/078b6982f3fc49a9d7d53c36fc46c02088d2b88c/packages/mcp/src/server/tasks/store.ts) (npm 기준 Apache-2.0) | 배포 | 작업을 만든 사용자만 접근하게 하는 저장소 API, 작업 수 제한 | 저장소 API는 실험적. 저장소의 `ee/` 코드는 별도 라이선스. 재시작 후 동작은 **조사** 단계 |
| Tachyon Temporal 모듈 1.1.0: [실행 엔진](https://github.com/tachyonmcp/tachyon/blob/60387fcbac049241e8f31022015f6ad971190750/integrations/tachyon-tasks-temporal/src/main/java/dev/tachyonmcp/tasks/temporal/TemporalTaskExecutionEngine.java), [Maven](https://repo1.maven.org/maven2/dev/tachyonmcp/tachyon-tasks-temporal/) (Apache-2.0) | 코드 | Task와 Temporal 실행을 연결하는 모듈 | 파일이 있고 Maven에 배포된 것만 확인. 코드 내용과 세부 동작은 확인하지 않음 |
| `durable-async-mcp`: [서버](https://github.com/temporal-community/durable-async-mcp/blob/e3bb9b883c4cf22461f13ebd4be79c01694b1d2b/mcp_tasks_temporal/server.py), [클라이언트 워크플로](https://github.com/temporal-community/durable-async-mcp/blob/e3bb9b883c4cf22461f13ebd4be79c01694b1d2b/mcp_tasks_temporal/client/workflows.py) | 조사 | Temporal로 서버 작업을 실행하고, 클라이언트에서도 Task를 추적 | `mcp==2.0.0a2`에 고정된 초안 구현. `pyproject.toml`에는 MIT로 나오지만 GitHub가 라이선스를 인식하지 못함. 파일 구조와 README만 확인 |
| [Conductor](https://github.com/conductor-oss/conductor/blob/eb43b9c0d3961cf4d21564552789036a4f6a69fe/ai/src/main/java/org/conductoross/conductor/ai/mcp/MCPMethod.java) (Apache-2.0) | 코드 | 워크플로 실행을 Task로 제공 | 저장소에서 `tasks/update` 관련 파일만 확인. `tasks/update`를 받아도 작업에 반영하지 않으며, 원격 작업의 추가 입력도 처리하지 못한다고 함(**조사**) |

### 클라이언트

| 구현 | 근거 | 참고할 부분 | 주의할 점 |
|---|---|---|---|
| `uipath-langchain` 0.21.5: [Task 조회](https://github.com/UiPath/uipath-langchain-python/blob/2b3b39d7098810772dd1fcb688ceb25c19023d36/src/uipath_langchain/agent/tools/mcp/mcp_tasks.py), [중단과 재개](https://github.com/UiPath/uipath-langchain-python/blob/2b3b39d7098810772dd1fcb688ceb25c19023d36/src/uipath_langchain/agent/tools/mcp/mcp_task_suspension.py) (MIT) | 배포 | Task 정보를 저장하고, 재개하면 도구를 다시 호출하지 않고 `tasks/get`으로 조회 | 중단 후 재개는 UiPath 전용. 추가 입력이 필요한 작업은 오류로 처리 |
| [FastMCP Tasks 클라이언트](https://github.com/PrefectHQ/fastmcp/blob/b8a520814f68c1321765daed4921ad752475d790/fastmcp_tasks/fastmcp_tasks/client.py) (Apache-2.0) | 배포 | 끝날 때까지 기다리는 방식과, Task 핸들을 받아 나중에 조회하는 방식 | `fastmcp_tasks`를 import해야 켜짐 |
| [Mastra Tasks 클라이언트](https://github.com/mastra-ai/mastra/blob/078b6982f3fc49a9d7d53c36fc46c02088d2b88c/packages/mcp/src/client/tasks/suspend.ts) (npm 기준 Apache-2.0) | 조사 | 작업 중단과 대기 처리 | 파일이 있는 것만 확인. 동작은 확인하지 않음 |
| [Pydantic AI 2.77.0](https://github.com/pydantic/pydantic-ai/blob/8085ad743d6b0b1cbb97c445abe2a745119f2524/pydantic_ai_slim/pydantic_ai/mcp.py) (MIT) | 배포 | `use_task=True`로 FastMCP Tasks를 사용 | `mcp-tasks` 추가 설치 필요 |

**`langchain.mcp`와 FastMCP Tasks를 함께 쓸 때:** 코드상으로는 `MCPAdapter`의 기본 `interrupt()` 방식에서 서버가 Task를 반환하면 `UnexpectedClaimedResult` 오류가 납니다. 이는 FastMCP Tasks를 켠 경우입니다. 이때 서버에서는 작업이 이미 시작됐을 수 있으므로 그대로 재시도하면 안 됩니다. 실제 동작은 테스트해야 합니다.

## 4. Skills

Skills를 제공하는 서버는 많습니다. 전체 현황은 [공식 구현 목록](https://github.com/modelcontextprotocol/ext-skills/blob/c040fe23ec084fbb540390f994a50c8c75e72f7b/docs/implementations.md)에서 볼 수 있습니다.

| 구현 | 근거 | 참고할 부분 | 주의할 점 |
|---|---|---|---|
| [공식 TypeScript SDK 2.4.0](https://github.com/modelcontextprotocol/typescript-sdk) | 배포 | 서버용 `loadSkills`, 클라이언트용 `SkillsClient` | 저장소 링크는 특정 버전에 고정되지 않음. 사용할 파일의 라이선스 확인 필요 |
| FastMCP 4.2.6: [서버](https://github.com/PrefectHQ/fastmcp/blob/b8a520814f68c1321765daed4921ad752475d790/fastmcp_slim/fastmcp/skills/extension.py), [클라이언트](https://github.com/PrefectHQ/fastmcp/blob/b8a520814f68c1321765daed4921ad752475d790/fastmcp_slim/fastmcp/skills/client.py) (Apache-2.0) | 배포 | `skills/list`, `skills/get`, 디렉터리에서 Skills 제공 | 공식 구현 목록에는 실험적 기능으로 나옴 |
| [`agentskills-mcp-extension` 0.9.0](https://github.com/pratikxpanda/agentskills-sdk/blob/655658e3e94f979abc38d1529e7a5d493b0c02a5/packages/integrations/agentskills-mcp-extension/agentskills_mcp_extension/native.py) (MIT) | 조사 | 원본 파일을 바꾸지 않고 제공, 게시 전 서명 확인 | README와 배포 파일의 존재만 확인. 클라이언트가 게시자를 확인하는 것과는 다름 |
| [fast-agent 0.10.73](https://github.com/evalstate/fast-agent/blob/f36f1095ee5f621eb2ecf4ac87509ecc5e371c4d/src/fast_agent/mcp/skills_extension.py) (Apache-2.0) | 배포 | Skills 조회, [설치 관리](https://github.com/evalstate/fast-agent/blob/f36f1095ee5f621eb2ecf4ac87509ecc5e371c4d/src/fast_agent/skills/mcp_registry.py) | 모든 파일 검증, 출처 기록, `dynamic` 설치 거부는 **조사** 단계 |
| [skillhop 0.1.1](https://github.com/srikrishnaL/kitforge/blob/6dce4939e5e80deea9449768a562de914da095ee/packages/skillhop/src/skillhop/skills.py) (MIT) | 배포 | Skills 조회, SHA-256 관련 코드, 설치 | 출처와 잠금 파일 기록은 **조사** 단계. 별 0개 |
| `mcp-skillpin` 0.1.2: [검증](https://github.com/LeeGyeongPil/mcp-skillpin/blob/df8e04fd548a3982dc72ae75e23044b6ecab0f13/src/mcp_skillpin/manifest.py), [테스트 서버](https://github.com/LeeGyeongPil/mcp-skillpin/blob/df8e04fd548a3982dc72ae75e23044b6ecab0f13/src/mcp_skillpin/mockserver.py) (MIT) | 배포 | Skills 조회, SHA-256 관련 코드, 테스트용 서버 | 재현할 수 있는 오류의 종류는 **조사** 단계. 별 0개 |

**Deep Agents와 혼동하지 마세요.** [Deep Agents](https://github.com/langchain-ai/deepagents/tree/865eacb852b2a337b619d189bc7bd391e2eec069)에는 백엔드에서 `SKILL.md`를 읽는 기능이 있지만, MCP Skills를 지원하는 코드는 찾지 못했습니다. FastMCP의 Skills 클라이언트와 연결할 수는 있겠지만 아직 시험하지 않았습니다. LangChain에도 [MCP Skills 지원 요청(#42127)](https://github.com/langchain-ai/langchain/issues/42127)이 있습니다.

## 5. Files

Files는 **실험 단계이며 규격이 예고 없이 바뀔 수 있습니다.** 아래 구현을 참고하기 전에 [조사 당시의 초안](https://github.com/modelcontextprotocol/experimental-ext-file-uploads/blob/8a859b8f268926fe4beb84d78565e7cc6f9fa617/specification/draft/file-uploads.md)과 비교하세요. Claude에는 [별도 규칙](https://claude.com/docs/connectors/building/files)도 있습니다.

| 구현 | 근거 | 참고할 부분 | 주의할 점 |
|---|---|---|---|
| Memento v1.2.0: [업로드·다운로드](https://github.com/rcarmo/memento/blob/v1.2.0/internal/service/mcp_files.go), [보안 테스트](https://github.com/rcarmo/memento/blob/v1.2.0/internal/service/mcp_files_security_test.go) (Go, MIT) | 코드 | `upload_required`, 재호출 확인, 다운로드 정보 | ZIP 전용 제품 코드. 기본으로 꺼져 있음. 보안 테스트는 파일이 있는 것만 확인 |
| PDF-Tools: [처리 과정](https://github.com/Open-Document-Alliance/PDF-Tools/blob/ffc4e68195030fe06b500b1a75daa5368b07cdc9/remote/files.mjs), [저장소](https://github.com/Open-Document-Alliance/PDF-Tools/blob/ffc4e68195030fe06b500b1a75daa5368b07cdc9/remote/file-store.mjs) (JavaScript, MIT) | 코드 | 사용자·도구·인자 바인딩, 크기와 해시 확인, S3 주소 발급, 덮어쓰기 방지, 다운로드 해시 | PDF 전용. 운영 환경에서는 아직 켜지지 않았다고 함(**조사**) |
| Archestra: [게이트웨이](https://github.com/archestra-ai/archestra/blob/cb31355437a9119f56b99dee1dad3f09f5ff781e/platform/backend/src/routes/mcp-gateway/files.ts), [업로드 대상](https://github.com/archestra-ai/archestra/blob/cb31355437a9119f56b99dee1dad3f09f5ff781e/platform/backend/src/clients/mcp-files/upload-target.ts) (**AGPL-3.0, 일부 Enterprise**) | 코드 | 업로드를 중계하면서 원래 전송 주소와 `requestState`를 숨기는 구조 | 다운로드 미지원. 코드를 복사하지 말고 구조만 참고. SSRF 방어의 세부 동작은 **조사** 단계 |
| [buildinternet/uploads](https://github.com/buildinternet/uploads/blob/d958a3f674cbcaec15257855a44b028e106098d0/apps/mcp/src/file-uploads.ts) (TypeScript, Apache-2.0) | 코드 | 업로드 주소 발급, 서명된 `requestState` | **실행 순서를 그대로 따라 하면 안 됨.** 파일을 업로드할 때 작업을 실행하고, 재호출하면 저장된 결과를 반환함. 초안은 재호출을 검증한 뒤 실행하도록 요구함 |
| [MacRemote](https://github.com/viticci/MacRemote/blob/8c3804d803cf3d2cdc942ab774a59cbcf6780e55/Services/LocalMCPServer.swift) (Swift, **라이선스 확인 필요**) | 코드 | 재호출과 `requestState` 처리 | GitHub가 표준 라이선스로 인식하지 못함. 크기·해시 확인과 일회용 처리는 **조사** 단계 |
| [stackql](https://github.com/stackql/stackql/blob/b72ab91909e9d89a20541eae4c4b55e4f3dc280f/pkg/mcp_server/files.go) (Go, MIT) | 코드 | 호출에 파일 내용을 직접 담는 방식의 입력 스키마 | 별도 업로드와 확장 다운로드는 찾지 못함 |
| [pi](https://github.com/earendil-works/pi/blob/e44181f237a1fbe641ce71055a79ff214530aba4/packages/mcp/README.md) (TypeScript, MIT) | 코드 | `upload_required`를 앱에 넘기는 클라이언트 훅 | **배포된 1.7.0에는 훅이 없음.** 주소 검사와 파일 전송은 앱에서 구현 |

[mcpkit](https://github.com/panyam/mcpkit/blob/fd6f3d46df9ee812c6869c62af29d547644fe761/core/file_input.go)도 `x-mcp-file`을 쓰지만 폐기된 SEP-2356 방식입니다. 새 Files 구현으로 참고하지 마세요.

## 6. 테스트 도구

- **[MCP Conformance](https://github.com/modelcontextprotocol/conformance):** 기본으로 설치되는 0.1.16에서는 새 기능 관련 이름을 찾지 못했고, `0.2.0-alpha.12`에서는 찾았습니다(**배포**). alpha 버전을 정확히 지정하세요. 두 버전 모두 Files 테스트는 찾지 못했습니다.
- **[MCP Inspector](https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector):** CLI로 Skills를 검증할 수 있고, Web과 TUI에서 Skills와 Tasks를 볼 수 있다고 합니다(**조사**).
- **[Files 테스트 PR #16](https://github.com/modelcontextprotocol/experimental-ext-file-uploads/pull/16):** 테스트용 클라이언트와 서버가 포함돼 있습니다. 조사 당시 아직 병합되지 않았고, 작성자가 보고한 테스트 통과 결과는 직접 확인하지 않았습니다(**조사**).

## 아직 찾지 못한 부분

아래는 **라이브러리로 만들 후보**이며, 수요가 확인됐다는 뜻은 아닙니다. 만들기 전에 최신 구현과 실제 수요를 다시 확인해야 합니다.

1. **LangGraph용 범용 Tasks 클라이언트:** `taskId`를 저장하고 추가 입력, 취소, 재개까지 처리하는 기능. UiPath에 의존하지 않는 구현은 찾지 못했습니다.
2. **범용 Files 전송 라이브러리:** 업로드, 다운로드, 주소 검사, 여러 저장소 연결을 함께 제공하는 라이브러리. 제품에 포함된 구현만 찾았습니다.
3. **게이트웨이를 거치는 Tasks와 파일 다운로드:** 일부 게이트웨이의 제한은 확인했지만, 모든 게이트웨이를 조사한 것은 아닙니다.
4. **`requestState` 일회용 처리:** 여러 SDK와 서버 환경에서 함께 쓸 수 있는 라이브러리를 찾지 못했습니다.
5. **일부 작업 큐 연결:** Celery, BullMQ, Inngest, DBOS를 새 Tasks와 연결하는 어댑터를 찾지 못했습니다(**조사**).
6. **Skills 저장소와 게시자 확인:** S3와 바로 연결되는 패키지, 여러 클라이언트에서 함께 쓰는 게시자 서명 검증 방식을 찾지 못했습니다(**조사**).

## 조사 범위와 다음 확인 사항

공식 자료와 배포 패키지를 확인하고, Codex 에이전트 4개로 새 기본 구조, Tasks·Elicitation, Skills, Files를 나눠 조사했습니다. Codex는 샌드박스에서 웹 검색만 쓸 수 있었습니다. 주요 후보는 GitHub와 배포 패키지로 다시 확인했지만, 모든 프로젝트를 빠짐없이 조사하거나 검증한 것은 아닙니다.

구현체를 채택하기 전에 다음을 확인하세요.

- [ ] 현재 버전과 스펙 또는 초안 버전을 비교합니다.
- [ ] 사용할 파일의 라이선스를 확인합니다.
- [ ] 실제 요청과 응답을 확인합니다.
- [ ] 재시작, 중복 호출, 권한이 없는 사용자의 접근을 시험합니다.
- [ ] 저장소에 있는 기능이 배포판에도 포함됐는지 확인합니다.
