# Ingestion queue：worker 怎麼領取文件

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** app 啟動後一直執行的 `IngestionWorker.run_forever()`
**結論：** `documents` 表本身就是 queue。worker 中途當掉的文件 30 分鐘後退回重試，最多 3 次。

## Worker loop

```mermaid
flowchart TD
    Re["退回逾時的 PROCESSING"] --> Claim{"領取最舊的一筆 PENDING"}
    Claim -->|"有"| Proc["process_document()"]
    Proc --> Re
    Claim -->|"沒有"| Wait["等上傳通知，最多 5 秒"]
    Wait --> Re
    Re -.->|"DB 連不上等例外"| Wait
```

- 每份文件的處理步驟見 [處理一份文件](process-document-20261218.md)。
- 一次處理一份；有文件就一直處理，沒有才等待（[worker.py:64](../../../app/ingestion/worker.py:64)）。
- 上傳會直接叫醒 worker；5 秒輪詢只是保底。

## 文件狀態

```mermaid
stateDiagram-v2
    [*] --> PENDING: 上傳
    PENDING --> PROCESSING: claim，attempt_count 加 1
    PROCESSING --> INDEXED: 處理成功
    PROCESSING --> FAILED: 處理時丟例外
    PROCESSING --> PENDING: 逾時 30 分鐘，未滿 3 次
    PROCESSING --> FAILED: 逾時 30 分鐘，已滿 3 次
```

- 處理時的例外直接變 `FAILED`，不自動重試；自動重試只給「worker 中途消失」的情況。
- 多個 worker 不會領到同一筆：`FOR UPDATE SKIP LOCKED`（[repository.py:62](../../../app/ingestion/repository.py:62)）。
- 每次寫入都比對 `attempt_count`（fencing）：文件被別人重新領走後，舊 worker 的寫入不會生效。
- 為什麼 worker 在 API process 裡：BM25 cache 失效通知只在同一個 process 有效，Chroma 也是本機資料夾（[worker.py](../../../app/ingestion/worker.py)）。
