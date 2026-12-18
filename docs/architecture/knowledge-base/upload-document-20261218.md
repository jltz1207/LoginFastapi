# 上傳文件（request 本身）

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** `POST /api/v1/knowledgeBases/upload`（multipart：`file`、`knowledge_base_id`）
**結論：** request 只做檢查、存檔、排隊，回傳 **202**；載入、切 chunk、摘要都在背景，見 [Ingestion queue：worker 怎麼領取文件](../ingestion/ingestion-queue-20261218.md)。

```mermaid
flowchart TD
    In["report.pdf + knowledge_base_id"] --> K{"KB 屬於自己？"}
    K -->|"否"| E404["404"]
    K -->|"是"| X{"副檔名是 pdf 或 md？"}
    X -->|"否，例如 report.docx"| E400a["400 File extension not allowed"]
    X -->|"是"| S{"不超過 10 MB？"}
    S -->|"否"| E400b["400 File size is too large"]
    S -->|"是"| F["存到 tenants/t1/users/u1/kb1/2f3dedf6_report.pdf"]
    F --> R["INSERT documents：PENDING"]
    R --> N["notify_ingestion_worker()"]
    N --> A["202 upload accepted"]
    R -->|"寫 DB 失敗"| Del["刪掉剛存的檔案，500"]
```

- 圖中的路徑是實際執行 `_build_storage_key("t1","u1","kb1","../../etc/report.pdf")` 的結果：前面的 `../../etc/` 被去掉，前綴 8 碼每次隨機。
- 先存檔再寫 DB；DB 失敗就刪檔，避免留下沒人指向的檔案（[knowledgeBases.py:111](../../../app/api/v1/endpoints/knowledgeBases.py:111)）。
- `fileStorage.py` 自己的 `ALLOWED_EXTENSIONS`（含 docx）和 50 MB 上限都沒有被使用；實際規則以 endpoint 為準。
