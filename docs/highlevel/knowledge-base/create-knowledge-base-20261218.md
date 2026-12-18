# 建立 knowledge base

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** `POST /api/v1/knowledgeBases/create`
**結論：** 建立一筆 `AsistantKnowledgeBases`，之後的上傳和發問都要帶它的 id。

```mermaid
flowchart TD
    In["title"] --> Dup{"同一個 user 已有同名 KB？"}
    Dup -->|"是"| E500a["500 Title is used"]
    Dup -->|"否"| Ins["INSERT：tenant_id、user_id 取自登入者"]
    Ins --> Ok["回傳 KB"]
    In -->|"title 為 null"| E500b["500：None 沒有 strip()"]
```

- `tenant_id`、`user_id` 一律取自 token，不讓 client 指定（[knowledgeBases.py:28](../../../app/api/v1/endpoints/knowledgeBases.py:28)）。
- 名稱重複回 500，一般應是 409 或 400；檢查時用去掉空白的 title，寫入時卻用原始 title。
- 目前沒有刪除或改名 KB 的 API。
