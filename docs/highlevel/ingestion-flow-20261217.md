# ingestion/ 模組流程：背景處理文件

> 查證日期：2026-12-17（對照 commit `fe13f99` 的程式碼，Python 3.12.13）。以閱讀 code 為準，未實際執行流程。

**結論：** `documents` 表本身就是 queue。Worker 在 API process 裡輪流領取文件，處理中途當掉也能重試。

上傳 request 本身的步驟見 [module-flow](module-flow-20261217.md)。

---

## 文件的狀態

```mermaid
stateDiagram-v2
    [*] --> PENDING: 上傳
    PENDING --> PROCESSING: worker claim，attempt_count + 1
    PROCESSING --> INDEXED: 處理完成
    PROCESSING --> FAILED: 處理時丟例外
    PROCESSING --> PENDING: 超過 30 分鐘，未滿 3 次
    PROCESSING --> FAILED: 超過 30 分鐘，已滿 3 次
```

- 處理時丟例外會直接變成 `FAILED`，**不會自動重試**；自動重試只用於 worker 中途當掉的情況。
- 多個 worker 不會領到同一筆：claim 用 `FOR UPDATE SKIP LOCKED`。
- 逾時後被別人重新領取的文件，舊 worker 的 DB 寫入會落空，因為每次寫入都要比對 `attempt_count`。
- 程式碼：[repository.py](../../app/ingestion/repository.py)。

## Worker loop

```mermaid
flowchart TD
    Re["退回逾時的文件"] --> Claim{"領取一筆 PENDING"}
    Claim -->|"有"| Proc["process_document()"]
    Proc --> Re
    Claim -->|"沒有"| Wait["等待：上傳通知，或最多 5 秒"]
    Wait --> Re
```

- 一個 worker 一次只處理一份文件。
- 程式碼：[worker.py](../../app/ingestion/worker.py)。

## `process_document()`

```mermaid
flowchart TD
    A["讀取原檔"] --> B["loader：pdf / md"]
    B --> C["切 chunk<br/>500 字元，重疊 100"]
    C --> D["LLM 摘要"]
    D -->|"成功，或失敗但記下 error_message"| S["raw_text、summary 存入 Postgres"]
    S --> X["刪除這份文件的舊 chunk"]
    X --> W["寫入新 chunk<br/>id = document_id:序號"]
    W --> I["標記 INDEXED"]
    B -.->|"任何例外"| F["刪除已寫入的 chunk<br/>標記 FAILED"]
    C -.-> F
    W -.-> F
```

- 摘要失敗不會讓文件失敗，只是 GLOBAL 會略過它。
- 重跑不會產生重複 chunk：先刪除，再用固定 id 寫入。
- 程式碼：[processor.py](../../app/ingestion/processor.py)、[summarizer.py](../../app/ingestion/summarizer.py)。

## 延伸閱讀

- [In-process worker](../worker/in-process-worker-20261014.md)
