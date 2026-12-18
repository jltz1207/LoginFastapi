# 需要登入的 request：三關權限檢查

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** 除了註冊、登入以外的所有 endpoint
**結論：** 每個 request 都重新檢查 token、tenant 狀態，以及 KB 是否屬於自己；不只在登入時檢查。

```mermaid
flowchart TD
    Req["Authorization: Bearer token"] --> D{"JWT 簽章與 exp 有效？"}
    D -->|"否"| E401["401"]
    D -->|"是"| U{"email 對應的 User 存在？"}
    U -->|"否"| E401
    U -->|"是"| T{"tenant ACTIVE 且未刪除？"}
    T -->|"否"| E403["403 Tenant is not active"]
    T -->|"是"| Need{"endpoint 帶 knowledge_base_id？"}
    Need -->|"否"| Run["執行 endpoint"]
    Need -->|"是"| K{"KB 屬於這個 tenant 和 user？"}
    K -->|"否，或 id 格式錯"| E404["404 Knowledge base not found"]
    K -->|"是"| Run
```

- 前三關在 `getCurrentUser()`（[jwtService.py:23](../../../app/services/jwtService.py:23)），第四關在 `get_owned_knowledge_base()`（[knowledgeBaseService.py:11](../../../app/services/knowledgeBaseService.py:11)）。
- 別人的 KB 回 404 不回 403，避免透露 id 存在。
- 改 email 後，舊 token 找不到 User 而失效。

## 進到 endpoint 之後

- Postgres：每個查詢都自己帶 `tenant_id`、`user_id`。
- Chroma：一律經過 `StoreIndexer.scope_filter()`，三個 ID 都要符合（[StoreIndexer.py:13](../../../app/vectorstore/StoreIndexer.py:13)）。
- 各 branch：用 `enforce_knowledge_base_id()` 從 state 取 KB，不信任 router 輸出的 `filters`。
