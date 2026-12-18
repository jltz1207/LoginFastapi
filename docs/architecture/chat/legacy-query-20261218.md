# 舊的查詢 API：`POST /knowledgeBases/query`

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** `POST /api/v1/knowledgeBases/query`（`question`、`knoweldge_base_id`）
**結論：** agent 之前的 LCEL chain：只做 dense 檢索，不串流、不存對話，模型寫死。

```mermaid
flowchart LR
    Q["question，chat_history 為空"] --> C["改寫問題"]
    C --> R["只用 dense 檢索"]
    R --> A["LLM structured output：answer、source"]
    A --> Out["一次回傳"]
```

- 模型寫死為 `gemini-3.5-flash`，沒有 fallback（[pipelines.py:22](../../../app/rag/pipelines.py:22)）。
- 在 async endpoint 裡呼叫同步的 `invoke()`，執行期間會卡住整個 event loop，其他 request 和 ingestion worker 都要等（[knowledgeBases.py:145](../../../app/api/v1/endpoints/knowledgeBases.py:145)，推論，未實測）。
- 欄位名稱是 `knoweldge_base_id`（拼錯），client 必須照這個拼法送。
