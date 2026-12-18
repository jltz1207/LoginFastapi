# 維運：搬移 Chroma collection

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** 改了 collection 命名或分區策略之後，依序執行兩支 script，都預設 dry run
**結論：** app 只讀新的 collection 名稱，舊資料要先搬過去，否則搜尋不到。

```mermaid
flowchart TD
    A["user_knowledge_base_u1"] -->|"1. migrate_collection_names"| B["user_knowledge_base_v1_u1"]
    B -->|"2. migrate_to_tenant_collections"| C["user_knowledge_base_v1_t1"]
    C --> Meta["補上 user_id、tenant_id metadata"]
    Meta --> Restart["重啟 app，重建 BM25 cache"]
```

- 兩支都直接複製向量、不重新 embed，所以只在 embedding model 沒換時有效。
- 舊 collection 不會刪除，確認後要手動刪。
- 擁有者以 DB 為準；KB 擁有者和 chunk 的 `user_id` 不一致時跳過並回報，避免資料交給錯的人。
- 程式碼：[migrate_collection_names.py](../../../scripts/migrate_collection_names.py)、[migrate_to_tenant_collections.py](../../../scripts/migrate_to_tenant_collections.py)。
