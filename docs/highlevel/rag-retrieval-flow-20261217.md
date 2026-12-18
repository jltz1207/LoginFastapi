# rag/ 模組流程：hybrid 檢索

> 查證日期：2026-12-17（對照 commit `fe13f99` 的程式碼，Python 3.12.13）。以閱讀 code 為準，未實際執行流程。

**結論：** 同一個問題同時用 BM25（關鍵字）和 dense（語意）搜尋，合併後再用 cross-encoder 重排。LOOKUP 和 MULTI_HOP 共用這套流程。

`rag/` 的另一半（loader、splitter）用在上傳文件，見 [ingestion-flow](ingestion-flow-20261217.md)。

---

## 檢索流程

```mermaid
flowchart TD
    Q["query"] --> B["CachedBM25Retriever<br/>關鍵字，top 4"]
    Q --> D["dense retriever<br/>語意，top 4"]
    B -->|"權重 0.6"| E["EnsembleRetriever<br/>依排名加權合併"]
    D -->|"權重 0.4"| E
    E -->|"取前 4 筆"| R["FlashrankReranker<br/>cross-encoder 重排"]
    R --> Out["最多 4 個 chunk"]
```

- 組裝時不做重活，真正執行檢索時才建 BM25 index。
- 進 rerank 前已經截到 4 筆，`rerank_top_k` 也是 4，所以目前 rerank **只改變順序，不會淘汰任何 chunk**。`reranker.py` 的註解建議先撈 8 筆再收斂到 4 筆，和現況不同。
- 權重順序對應 `[bm25, dense]`，所以 `(0.6, 0.4)` 是 **BM25 0.6、dense 0.4**。`multi_hop.py` 的 docstring 寫成「向量 0.6 / BM25 0.4」，和程式碼相反。
- 程式碼：[hybrid_retriever.py](../../app/rag/retriever/hybrid_retriever.py)、[reranker.py](../../app/rag/reranker/reranker.py)、[retrieval.py](../../app/agent/nodes/retrieval.py)。

## BM25 index 的 cache

```mermaid
flowchart TD
    Get["查詢某個 KB"] --> Hit{"cache 有，且未滿 10 分鐘？"}
    Hit -->|"是"| Use["直接使用"]
    Hit -->|"否"| Load["從 Chroma 讀出整個 KB 的 chunk"]
    Load --> Build["tokenize、建 index"]
    Build --> Gen{"建置期間 KB 有變動？"}
    Gen -->|"沒有"| Save["存入 cache"]
    Gen -->|"有"| Once["只給這次用，不存"]
```

- BM25 index 在記憶體裡，key 是 `(tenant_id, user_id, knowledge_base_id)`，最多 64 個。
- 同一個 process 寫入 Chroma 會立即讓 cache 失效；其他 process 的寫入靠 10 分鐘 TTL 保底。
- 程式碼：[bm25_index.py](../../app/rag/retriever/bm25_index.py)。

## 延伸閱讀

- [Ensemble retriever 與 RRF](../retriever/ensemble-retriever-topk-rrf-walkthrough-20260827.md)
