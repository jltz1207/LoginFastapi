# 處理一份文件：從原檔到可搜尋

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。chunk 數字是實際執行 `RecursiveChunks` 的結果，其他依閱讀 code 整理。

**觸發：** worker 領到文件後呼叫 `process_document(document_id, attempt)`
**結論：** 讀原檔 → 切 chunk → 產生摘要 → 寫入 Chroma → `INDEXED`。只有摘要失敗不會讓文件失敗。

## 成功路線

```mermaid
flowchart TD
    A["讀原檔"] --> B["loader：PyMuPDF 或 Unstructured"]
    B --> C["清理文字，產生 raw_text"]
    C --> D["切 chunk：500 字元，重疊 100"]
    D --> S["LLM 摘要：map-reduce"]
    S --> P["raw_text、summary 存入 Postgres"]
    P --> X["刪除這份文件的舊 chunk"]
    X --> W["寫入 chunk：id 為 document_id:0、:1..."]
    W --> I["標記 INDEXED"]
```

- 例：約 1,300 字的繁中段落切成 4 個 chunk，長度 495、486、486、123。
- 摘要長度隨文件長度變化：5,000 字 → 300 字、60,000 字 → 600 字、500,000 字 → 1,500 字（上限），見 [summarizer.py](../../../app/ingestion/summarizer.py)。
- Chroma 最後才寫，接著就標記 `INDEXED`，「可搜尋但還不是 `INDEXED`」的時間只有一次 DB commit。

## 失敗路線

```mermaid
flowchart TD
    Err{"哪一步出錯？"} -->|"摘要"| Soft["照樣 INDEXED，summary 為 NULL，error_message 記原因"]
    Err -->|"讀檔、loader、沒有 chunk"| F["標記 FAILED"]
    Err -->|"寫 Chroma 時"| Clean["刪除已寫入的 chunk"]
    Clean --> F
    Err -->|"lease 已被別人取走"| Lost["放棄，不寫任何狀態"]
```

- 沒有摘要的文件仍然可以用 LOOKUP 找到，只是 GLOBAL 會略過它，見 [GLOBAL：整個知識庫的摘要題](../branches/global-20261218.md)。
- 重跑不會產生重複 chunk：先刪除，再用固定 id 寫入（[processor.py:67](../../../app/ingestion/processor.py:67)）。
- 寫入 Chroma 會通知 BM25 cache 失效，見 [Hybrid 檢索：BM25 + dense + rerank](../shared/hybrid-retrieval-20261218.md)。
