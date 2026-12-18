# 發問：`POST /chats/chat` 與 SSE

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** `POST /api/v1/chats/chat`（`question`、`knowledge_base_id`）
**結論：** API 執行 graph，邊跑邊用 SSE 傳出進度和 token；結束後把問答存進 `AsistantMessages`。

## 一輪對話

```mermaid
sequenceDiagram
    participant FE as 前端
    participant API as chats.py
    participant G as RoutedGraph
    participant PG as Postgres
    FE->>API: question、knowledge_base_id
    API->>PG: KB 屬於自己？
    API->>G: astream_events，thread_id = user_id::kb_id
    G-->>API: 節點開始
    API-->>FE: status，例如 retrieve_docs
    G-->>API: route 節點結束
    API-->>FE: route，例如 LOOKUP
    G-->>API: 答案 token
    API-->>FE: token
    G-->>API: respond 結束
    API->>PG: 存 USER、AI 兩則訊息與 token 數
    API-->>FE: done
```

- 不同 Route 的答案來源不同：LOOKUP 串流 `generate` / `finalize` 的 token；其他 branch 只串流帶 `FINAL_ANSWER_TAG` 的 LLM 呼叫；META、METADATA 由 `respond` 一次送出（[chats.py:60](../../../app/api/v1/endpoints/chats.py:60)）。
- Token 數加總這一輪**每一次** LLM 呼叫，包含改寫、分類、評分（[chats.py:123](../../../app/api/v1/endpoints/chats.py:123)）。
- 對話存兩份：`AsistantMessages` 給 API 查詢；checkpoint 給 agent 當記憶。

## 失敗時

```mermaid
flowchart TD
    E["graph 丟例外"] --> Log["log chat.graph_failed"]
    Log --> Msg["SSE error：The assistant failed to answer"]
    Msg --> Save{"有答案嗎？"}
    Save -->|"沒有"| Q["只存 USER 訊息"]
    Save -->|"有部分答案"| Both["存 USER 和 AI 訊息"]
    Q --> Done["SSE done"]
    Both --> Done
```

- 例外細節只寫 log，不傳給使用者（[chats.py:137](../../../app/api/v1/endpoints/chats.py:137)）。
- `sequence_number` 用 `MAX + 1` 計算，同一個 KB 同時送出兩個問題可能拿到相同編號（推論，未實測）。
