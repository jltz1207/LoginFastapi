# 元件：Vector store

> 查證日期：2026-12-24（commit `24b2b91`，Python 3.12.13、chromadb 1.5.9、langchain-chroma 1.1.0）。分區、命名、過濾用 in-memory Chroma 和假 embedding 實測，其他依閱讀 code 整理。

**職責：** 存 chunk 和向量，並保證查詢只看得到自己的 tenant、user、knowledge base。
**入口：** `get_vector_store_indexer()` 回傳 process 內唯一的 `StoreIndexer`（[StoreIndexer.py:95](../../../app/vectorstore/StoreIndexer.py:95)）
**結論：** 隔離靠 metadata filter，不是靠 collection 名稱；所有寫入都要經過 `StoreIndexer`，BM25 cache 才會更新。

## 內部結構

```mermaid
flowchart TD
    Caller["ingestion、retriever、刪除 API"] --> SI["StoreIndexer：讀寫 chunk、加上 scope_filter()"]
    SI --> CM["Collection_manager：決定 collection 名稱，cache 最多 256 個 handle"]
    CM --> Emb["EmbeddingFactory：文字轉向量"]
    CM --> Client["get_chroma_db()：PersistentClient singleton"]
    Client --> Disk[("CHROMA_PERSIST_DIRECTORY=./chroma_data")]
    SI -->|"每次寫入或刪除後"| Ev["notify_kb_changed()"]
    Ev --> BM["BM25 cache 作廢"]
```

- `scope_filter()` 是租戶邊界的唯一來源，dense 和 BM25 兩邊都用它（[StoreIndexer.py:13](../../../app/vectorstore/StoreIndexer.py:13)）。
- 通知只在同一個 process 內有效，Chroma 也是本機資料夾，所以 API 和 ingestion worker 要在同一個 process（[events.py:31](../../../app/vectorstore/events.py:31)）。

## 可以換什麼：分區策略

同樣寫入 `t1/u1`、`t1/u2`、`t2/u3` 三個使用者的 chunk，`PARTITION_METHOD` 決定會有幾個 collection：

```mermaid
flowchart LR
    In["t1/u1、t1/u2、t2/u3"] --> P{"PARTITION_METHOD"}
    P -->|"1：全部共用"| G["user_knowledge_base_v2"]
    P -->|"2：每個 user 一個"| U["user_knowledge_base_v2_u1、_u2、_u3"]
    P -->|"3（預設）：每個 tenant 一個"| T["user_knowledge_base_v2_t1、_t2"]
```

- 名稱是 `{COLLECTION_NAME}_{EMBEDDING_VERSION}` 加上分區 key（[collection_manager.py:39](../../../app/vectorstore/collection_manager.py:39)）。
- 實測三種策略下，`t1/u1` 都只查得到自己的 `kb1`；改查 `u2` 的 `kb2` 得到空結果。

## 誰在用

- 寫入：[處理一份文件](../ingestion/process-document-20261218.md)。
- 查詢：[Hybrid 檢索](../shared/hybrid-retrieval-20261218.md)、[舊的查詢 API](../chat/legacy-query-20261218.md)（只用 dense）。
- 刪除：`deletionService.py` 刪除單一文件或整個 knowledge base 的 chunk（[deletionService.py:94](../../../app/services/deletionService.py:94)）。
- 繞過入口：`scripts/` 的搬移工具直接開 Chroma，見 [搬移 Chroma collection](../ops/migrate-collections-20261218.md)。

## 要換掉或改設定時

- **改 `PARTITION_METHOD`**：名稱會變，舊資料不會自動搬過去，查詢會變成空的。
- **換 embedding model**：要一起改 `EMBEDDING_VERSION`，見 [Embedding](embedding-20261224.md)。
- **換成別的 vector DB**（推論）：主要改 `client.py`、`collection_manager.py`、`StoreIndexer.py`。`StoreIndexer` 用了 Chroma 的 `$and` filter 語法和 `get(where=...)`，也要改。
- 新增會刪除 collection 的功能時，要呼叫 `evict()`；目前只有測試用到它。

## 延伸閱讀

- [分區策略](../../modules/vectorstore/vectorstore-collection-partitioning-20261009.md)
- [Vector store 與 retriever 結構](../../modules/vectorstore/vectorstore-retriever-structure-20261009.md)
- [collection handle 的成本](../../modules/vectorstore/vectorstore-collection-handle-cost-20261009.md)
