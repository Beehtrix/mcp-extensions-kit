# Synthetic account research

The example runs on loopback using two synthetic accounts, a local SQLite file,
and an offline chat model. It needs no external credentials. Use a Unix-like
environment and Python 3.11–3.13.

From the repository root, generate a local key and start the server.

```sh
export RESEARCH_DATA_DIR="$(mktemp -d)"
export RESEARCH_KEY="$(uv run --locked python -c 'import secrets; print(secrets.token_hex(32))')"
uv run --locked python -m examples.research.server
```

The MCP endpoint defaults to `http://127.0.0.1:8765/mcp`. Keep the same key and data
directory in the environment when restarting a waiting task.

The client discovers `scope-account-research` through `skills/list` and verifies the
size and SHA-256 of its `SKILL.md` resource. Use `fixtures/accounts.csv` as the input
to `import_accounts`.

```csv
account_id
A-01
A-02
```

After the upload and retry, pass the returned list ID to `research_accounts`.
The form shows the saved preview and asks “2개 계정에서 어디까지 조사할까요?”
Choose `account` for sectors or `account_and_role` to include the assigned roles.
Declining or cancelling while the form is open stops the workflow before
detailed lookup and report creation. If client polling expires, reconnect and
use the same task ID to answer the pending form.

When the task completes, pass its report ID to `export_report`. The resulting
`report.csv` has rows for `A-01` and `A-02` with source IDs `S-01` and `S-02`.
The account-only columns are `account_id,sector,source_id`. The extended report
appends `role` with values `buyer` and `ops`.

`research-v1` identifies the graph used to resume stored tasks. Change it when
the graph changes in a way that is incompatible with pending tasks.

Use the existing injection point to supply a real `BaseChatModel` instance.

```python
from examples.research.server import create_server

server = create_server(keys=keys, data_dir=data_dir, port=8765, model=chat_model)
```

To run the example with the official SDK client and child server processes:

```sh
uv run --locked pytest tests/test_research_example.py
uv run --locked ruff check .
```
