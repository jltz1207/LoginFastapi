# vectorstore/ 模組流程：Chroma 的唯一入口

> 查證日期：2026-12-17（對照 commit `fe13f99` 的程式碼，Python 3.12.13）。以閱讀 code 為準，未實際執行流程。

**結論：** `StoreIndexer` 是 app 讀寫 chunk 的入口，負責兩件事：強制加上租戶過濾，以及寫入後通知 BM25 cache 失效。

---

## 讀與寫

```mermaid
flowchart TD
    Ing["ingestion/"] -->|"add / delete"| SI["StoreIndexer"]
    Dense["dense retriever"] -->|"語意搜尋"| SI
    BM["BM25 index"] -->|"讀出整個 KB"| SI
    SI --> CM["Collection_manager<br/>決定 collection 名稱"]
    CM --> Emb["EmbeddingFactory<br/>文字轉向量"]
    CM --> C[("Chroma<br/>本機資料夾")]
    SI -.->|"寫入後 notify_kb_changed()"| BM
```

- 虛線是失效通知：`vectorstore/` 不能 import BM25（會變成循環依賴），所以由 BM25 自己向 [events.py](../../app/vectorstore/events.py) 註冊。
- 就算寫入失敗也會通知，因為 Chroma 可能已寫入一部分。
- 程式碼：[StoreIndexer.py](../../app/vectorstore/StoreIndexer.py)、[client.py](../../app/vectorstore/client.py)。

## 租戶隔離

```mermaid
flowchart TD
    Req["tenant_id、user_id、knowledge_base_id"] --> P{"PARTITION_METHOD"}
    P -->|"3（預設）"| T["user_knowledge_base_v1_{tenant_id}"]
    P -->|"2"| U["user_knowledge_base_v1_{user_id}"]
    P -->|"1"| G["user_knowledge_base_v1"]
    T --> F["scope_filter()<br/>三個 ID 都要符合"]
    U --> F
    G --> F
    F --> Out["只回傳這個 KB 的 chunk"]
```

- Collection 名稱只是分區；**真正的隔離靠 `scope_filter()`**，三種策略都會套用。
- 名稱裡的 `v1` 是 `EMBEDDING_VERSION`：換 embedding model 時要改，避免新舊向量混在一起。
- 程式碼：[collection_manager.py](../../app/vectorstore/collection_manager.py)。

## 延伸閱讀

- [Collection 分區策略](../vectorstore/vectorstore-collection-partitioning-20261009.md)
- [Vector store 與 retriever 結構](../vectorstore/vectorstore-retriever-structure-20261009.md)
