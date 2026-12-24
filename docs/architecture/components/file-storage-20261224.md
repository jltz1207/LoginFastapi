# 元件：檔案儲存

> 查證日期：2026-12-24（commit `24b2b91`，Python 3.12.13）。上傳、讀取、刪除在暫存資料夾實測，其他依閱讀 code 整理。

**職責：** 保存使用者上傳的原檔，讓背景處理可以再讀出來。
**入口：** `upload_file()`、`download_file()`、`delete_file()`（[fileStorage.py:32](../../../app/core/storage/fileStorage.py:32)）
**結論：** 目前只有本機硬碟。函式簽名預留給 S3，但 S3 和切換用的設定都還沒寫。

## 內部結構

```mermaid
flowchart TD
    Up["上傳 ../../etc/report.pdf"] --> Key["_build_storage_key()：只留檔名，加 8 碼隨機字"]
    Key --> K["tenants/t1/users/u1/kb1/c3d21750_report.pdf"]
    K --> Disk[("LOCAL_STORAGE_ROOT=./storages")]
    K -->|"存進 documents.storage_key"| PG[("Postgres")]
    PG -->|"背景處理時讀出 key"| Down["download_file()"]
    Disk --> Down
```

- 圖中的 key 是實測輸出；`../` 會被去掉，不能寫到資料夾外面。
- 這三個函式都是同步的，API 和 ingestion 用 `asyncio.to_thread()` 呼叫，避免卡住 event loop。
- 刪除不存在的檔案不會報錯，所以 DELETE 可以重試。

## 可以換什麼

- `LOCAL_STORAGE_ROOT`：預設 `./storages`。改了之後舊檔要自己搬，因為 `download_file()` 不看 `storage_bucket`，只用目前的 root（[fileStorage.py:69](../../../app/core/storage/fileStorage.py:69)）。`upload_file()` 的 docstring 說 root 改變後仍找得到檔案，和 code 不符。
- 註解提到的 `STORAGE_BACKEND` 不存在，設定了也沒有作用（[client.py:6](../../../app/core/storage/client.py:6)）。
- 這裡的 `ALLOWED_EXTENSIONS` 和 50 MB 上限沒有任何地方使用。真正的限制在上傳 endpoint：`pdf`、`md`，10 MB。

## 誰在用

- 寫入：[上傳文件](../knowledge-base/upload-document-20261218.md)，資料列存檔失敗時會刪掉原檔。
- 讀取：[處理一份文件](../ingestion/process-document-20261218.md)、[補產生文件摘要](../ops/backfill-summaries-20261218.md)。
- 刪除：刪除文件或 knowledge base 的 API（[deletionService.py:58](../../../app/services/deletionService.py:58)）。

## 要換成 S3 時（推論）

- 保留三個函式的簽名，換掉內容即可，呼叫端不用改；`storage_bucket` 到時才真的有用。
- 只換儲存還不能開多個 container：Chroma 和 BM25 cache 仍綁在同一台機器，見 [Vector store](vector-store-20261224.md)。
