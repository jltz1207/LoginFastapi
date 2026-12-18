# Hybrid 檢索：BM25 + dense + rerank

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** LOOKUP 的 `retrieve_docs`，以及 MULTI_HOP 的每個 sub-query
**結論：** 同一個 query 同時做關鍵字和語意搜尋，合併後用本機 cross-encoder 重排，回傳最多 4 個 chunk。

## 檢索

```mermaid
flowchart TD
    Q["query"] --> B["BM25：關鍵字，top 4"]
    Q --> D["Chroma dense：語意，top 4"]
    B -->|"權重 0.6"| E["EnsembleRetriever：依排名加權合併"]
    D -->|"權重 0.4"| E
    E -->|"截到 4 筆"| R["Flashrank：ms-marco-MiniLM-L-12-v2"]
    R --> Out["4 個 chunk"]
```

- 兩條路都套用同一個 `scope_filter()`，BM25 不會看到 dense 看不到的文件。
- 權重對應 `[bm25, dense]`，所以是 **BM25 0.6、dense 0.4**（[hybrid_retriever.py:36](../../../app/rag/retriever/hybrid_retriever.py:36)）；[multi_hop.py](../../../app/routing/branches/multi_hop.py) 的 docstring 寫反了。
- 進 rerank 前已經是 4 筆，rerank 也取 4 筆，所以目前 **rerank 只改變順序，不淘汰任何 chunk**。
- Rerank 在 thread 裡跑，不會卡住 event loop（[reranker.py:76](../../../app/rag/reranker/reranker.py:76)）。

## BM25 index cache

```mermaid
flowchart TD
    Get["查某個 KB"] --> Hit{"cache 有，且未滿 600 秒？"}
    Hit -->|"是"| Use["直接用"]
    Hit -->|"否"| Load["從 Chroma 讀出整個 KB 的 chunk，建 index"]
    Load --> Chg{"建置期間有人寫入？"}
    Chg -->|"否"| Save["存入 cache，最多 64 個 KB"]
    Chg -->|"是"| Once["只給這次用"]
    Write["StoreIndexer 寫入 chunk"] -.->|"notify_kb_changed"| Inv["清掉該 KB 的 cache"]
```

- Cache 只在同一個 process；其他 process 寫入要等 600 秒 TTL 才反映（[bm25_index.py:43](../../../app/rag/retriever/bm25_index.py:43)）。
