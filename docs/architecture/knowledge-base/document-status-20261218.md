# 查詢文件處理狀態

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** `GET /api/v1/knowledgeBases/documents/{document_id}`
**結論：** 上傳回 202 之後，前端用這個 endpoint 輪詢，直到 `INDEXED` 或 `FAILED`。

```mermaid
sequenceDiagram
    participant FE as 前端
    participant API as API
    participant W as worker
    FE->>API: POST /upload
    API-->>FE: 202，status PENDING
    W->>W: claim，處理中
    FE->>API: GET /documents/{id}
    API-->>FE: PROCESSING
    W->>W: 完成，INDEXED
    FE->>API: GET /documents/{id}
    API-->>FE: INDEXED，chunk_count、has_summary
```

- 查詢條件包含 `tenant_id`、`user_id`、未刪除；別人的文件回 404（[knowledgeBases.py:117](../../../app/api/v1/endpoints/knowledgeBases.py:117)）。
- `INDEXED` 但 `error_message` 是 `summary failed: ...`，代表可搜尋但沒有摘要。
- 列出某個 KB 所有文件的 API 目前沒有。
