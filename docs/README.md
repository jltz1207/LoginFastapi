# docs/

依用途分資料夾，`modules/` 底下再依 `app/` 的 module 分。

| 資料夾 | 回答的問題 | 會過時嗎 |
|---|---|---|
| [`architecture/`](architecture/README.md) | 現在整個系統怎麼運作（一個 flow 或一個元件一個檔） | 會，跟著 code 更新 |
| [`modules/`](#modules) | 某個 module 的 code 怎麼讀、有什麼代價或缺陷 | 會 |
| [`decisions/`](#decisions) | 當初為什麼選 A 不選 B（ADR） | 不會，新決定寫新的一篇取代 |
| [`conventions/`](#conventions) | 寫 code 要遵守的慣例 | 慣例改了才改 |
| [`design/`](design/CLAUDE.md) | 要做什麼、做到哪（plans、code reviews） | 用 frontmatter `status` 追蹤 |
| [`learning/`](#learning) | 跟本專案無關的通用技術筆記 | — |

## modules

### `routing/router/`

- [Query Router 架構導讀](modules/routing/router/router-architecture-20261010.md)
- [Rule router 解析](modules/routing/router/rule-router-20261016.md)
- [Embedding router 解析](modules/routing/router/embedding-router-20261016.md)
- [LLM router 解析](modules/routing/router/llm-router-20261016.md)
- [Cascade router 的 LLM 層為什麼永遠不會被採用](modules/routing/router/why-llm-layer-never-wins-20261016.md)

### `routing/branches/`

- [GLOBAL 分支 `_map_reduce` 逐行導讀](modules/routing/branches/global-map-reduce-walkthrough-20261013.md)
- [GLOBAL 分支為什麼讀遍所有摘要，以及代價](modules/routing/branches/global-full-scan-cost-20261013.md)
- [META 分支是做什麼的](modules/routing/branches/meta-what-meta-branch-does-20261015.md)
- [MULTI_HOP 分支 walkthrough](modules/routing/branches/multi-hop-walkthrough-20261007.md)

### `rag/`

- [Hybrid retriever：`EnsembleRetriever` + `[:top_k]` 執行流程](modules/rag/hybrid-retriever-topk-rrf-walkthrough-20261218.md)

### `vectorstore/`

- [Vector store 與 retriever 現況結構](modules/vectorstore/vectorstore-retriever-structure-20261009.md)
- [Vector store 分區策略](modules/vectorstore/vectorstore-collection-partitioning-20261009.md)
- [`get_or_create_collection()` 每次呼叫的成本](modules/vectorstore/vectorstore-collection-handle-cost-20261009.md)

### `ingestion/`

- [Worker 和 API 跑在同一個 process](modules/ingestion/in-process-worker-20261014.md)
- [In-process worker timeline 補充筆記](modules/ingestion/in-process-worker-timeline-notes-20261014.md)

## decisions

- [0001 `documents` 統一成 `Chunk` 而不是 `Document`](decisions/0001-chunk-over-document-20261007.md)
- [0002 文件摘要存 SQL 欄位，不存 vector store](decisions/0002-document-summary-in-sql-20261007.md)
- [0003 Retriever 回傳 `Runnable`（lazy）](decisions/0003-retriever-returns-runnable-20261007.md)
- [0004 `get_retriever` 維持 sync](decisions/0004-get-retriever-stays-sync-20261007.md)

## conventions

- [ID 型別慣例：`UUID` 與 `str`](conventions/id-type-convention-20260827.md)

## learning

- [SQLAlchemy Enum 欄位：五種做法對比](learning/sqlalchemy-enum-column-notes-20261007.md)
