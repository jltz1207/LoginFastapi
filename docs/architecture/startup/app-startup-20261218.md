# App 啟動與關閉

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** `uv run uvicorn app.main:app --reload`，或 `python run.py`（Windows debug 用）
**結論：** import 時載入環境變數和 logging；server 接 request 前，先連上 checkpointer 的 Postgres 並啟動 ingestion worker。

## 啟動

```mermaid
sequenceDiagram
    participant U as uvicorn
    participant M as app/main.py
    participant C as checkpointer_lifespan
    participant W as ingestion_worker_lifespan
    participant PG as Postgres
    U->>M: import app.main
    M->>M: load_dotenv(.env.dev)
    M->>M: setup_logging()
    M->>M: FastAPI() + middleware + router
    U->>C: lifespan 開始
    loop 最多 5 次，間隔 5 秒
        C->>PG: 開 connection pool
    end
    C->>PG: saver.setup() 建 checkpoint 表
    U->>W: lifespan 開始
    W->>W: asyncio.create_task(run_forever)
    Note over U: 開始接收 request
```

- `load_dotenv()` 必須在 LangChain import 之前，`LANGCHAIN_*` 才會生效（[main.py:5](../../../app/main.py:5)）。
- 5 次都連不上就讓啟動失敗，而不是等到第一個 request 才出錯（[client.py:25](../../../app/agent/persistence/client.py:25)）。
- `INGESTION_WORKER_ENABLED=false` 時不啟動 worker。

## 關閉

```mermaid
flowchart TD
    Stop["收到關閉訊號"] --> W["取消 worker task"]
    W --> Doc{"正在處理文件？"}
    Doc -->|"是"| Keep["文件停在 PROCESSING，30 分鐘後退回 PENDING"]
    Doc -->|"否"| C["關閉 checkpointer pool"]
    Keep --> C
```

- 被中斷的文件靠 lease 機制重試，見 [Ingestion queue：worker 怎麼領取文件](../ingestion/ingestion-queue-20261218.md)。
- [docker-compose.yml:18](../../../docker-compose.yml:18) 用 `uvicorn main:app`，但根目錄沒有 `main.py`，應是 `app.main:app`（推論，未實測）。
