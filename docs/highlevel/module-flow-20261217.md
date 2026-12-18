# High-level 模組流程：發問與上傳文件

> 查證日期：2026-12-17（對照 commit `fe13f99` 的程式碼，以閱讀 code 為準，未實際執行流程）。預設 `GRAPH_STRATEGY=4`（ROUTED）。

**結論：** `rag/`、`llm/`、`vectorstore/` 兩條路線都會用到，差別在於指揮者不同：發問是 `agent/`，上傳是 `ingestion/`。

圖中省略 `core/`、`db/`、`models/`、`schemas/`、`services/`。箭頭表示「呼叫或存取」，不代表執行順序；有編號的才有順序。

---

## 發問（`POST /api/v1/chats/chat`）

```mermaid
flowchart TD
    User["User"] -->|"問題"| API["api/"]
    API -->|"檢查 KB 權限、存問答訊息"| PG[("Postgres")]
    API -->|"執行 graph"| Agent["agent/"]
    Agent -->|"checkpoint：對話狀態"| PG
    Agent -->|"改寫問題、分類、選 branch"| Routing["routing/"]
    Agent -->|"LOOKUP"| RAG["rag/"]
    Agent -->|"評分、生成答案"| LLM["llm/"]
    Routing -->|"例如 MULTI_HOP"| RAG
    Routing -->|"改寫、分類、生成答案"| LLM
    Routing -->|"METADATA / GLOBAL"| PG
    RAG -->|"搜尋"| VS["vectorstore/"]
    VS --> Chroma[("Chroma")]
```

- `agent/` 是指揮者，`routing/` 決定這題走哪個 branch，見 [routed_rag.py](../../app/agent/graphs/routed_rag.py)。
- 不是每題都會用到 Chroma：METADATA 和 GLOBAL 查的是 Postgres，見 [metadata.py](../../app/routing/branches/metadata.py)、[global_summary.py](../../app/routing/branches/global_summary.py)。
- 對話存了兩份：`AsistantMessages` 是訊息紀錄（[chats.py](../../app/api/v1/endpoints/chats.py)），checkpoint 是 agent 的記憶。

## 上傳文件（`POST /api/v1/knowledgeBases/upload`）

```mermaid
flowchart TD
    User["User"] -->|"PDF / md"| API["api/"]
    API -->|"1. 存原檔"| Disk[("本機硬碟")]
    API -->|"2. 寫入 PENDING"| PG[("Postgres")]
    API -->|"3. 通知 worker"| Ing["ingestion/"]
    API -.->|"4. 回傳 202"| User
    Ing -->|"5. claim：PROCESSING"| PG
    Ing -->|"6. 讀取原檔"| Disk
    Ing -->|"7. 載入、切 chunk"| RAG["rag/"]
    Ing -->|"8. 產生摘要"| LLM["llm/"]
    Ing -->|"9. 寫入 chunk"| VS["vectorstore/"]
    VS --> Chroma[("Chroma")]
    Ing -->|"10. 標記 INDEXED"| PG
```

- 步驟 1–4 在 request 內完成，5–10 在背景執行。worker 收到通知就會開始，所以 4 和 5 的先後不一定。
- `ingestion/` 是指揮者，分別呼叫 `rag/`、`llm/`、`vectorstore/`，見 [processor.py](../../app/ingestion/processor.py)。
- Chroma 放在最後才寫，緊接著就標記 `INDEXED`。中途失敗會標記 `FAILED`，並刪掉這份文件的 chunk；只有摘要失敗時，文件仍會是 `INDEXED`。

## 延伸閱讀

- [Router 架構](../route/architecture/router-architecture-20261010.md)
- [In-process worker](../worker/in-process-worker-20261014.md)
- [Vector store 與 retriever 結構](../vectorstore/vectorstore-retriever-structure-20261009.md)
