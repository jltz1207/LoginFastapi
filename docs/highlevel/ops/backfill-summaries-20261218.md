# 維運：補產生文件摘要

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** `uv run python -m scripts.backfill_document_summaries [--apply] [--limit N]`
**結論：** 替「已 `INDEXED` 但沒有摘要」的文件補摘要，讓 GLOBAL 能用到它們；不碰 Chroma。

```mermaid
flowchart TD
    Q["找 INDEXED、未刪除、summary 為 NULL"] --> Apply{"有 --apply？"}
    Apply -->|"否：dry run"| Count["只列出數量，不呼叫 LLM"]
    Apply -->|"是"| Each["逐筆：讀原檔、重建 raw_text、產生摘要"]
    Each -->|"成功"| W["寫入，期間已有摘要的不覆蓋"]
    Each -->|"失敗"| Skip["記錄後跳過，可重跑"]
```

- 摘要邏輯和 ingestion 相同（`DocumentSummarizer`）。
- 程式碼：[backfill_document_summaries.py](../../../scripts/backfill_document_summaries.py)。
