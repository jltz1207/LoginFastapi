---
status: in-progress
---

# Chroma 改成獨立 service，API 用 HttpClient 連線

| | |
|---|---|
| Author | `Jason` |
| Created | 2026-12-31 |
| Branches | `master`<br>`feature/chroma-http-client` |
| Base commit | `afa67d6` |
| Sessions | `c1709d61-92d5-443c-99e9-15b9832584de` |

> 查證日期：2026-12-31。Windows 11、Python 3.12、chromadb 1.5.9、langchain-chroma 1.1.0。
> 實測用臨時資料，沒有碰專案的資料。Server 用 `chroma run` 在本機啟動，**Docker 相關的部分都未實測**（測試機沒有 Docker）。

> 狀態：**Phase 1 的 code 和測試已完成。Docker 驗證尚未進行，見「待辦」。**

## Context

- 現在 `app/vectorstore/client.py` 用 `chromadb.PersistentClient`，Chroma 引擎跑在 API 的 process 裡。
- 因此 `docker-compose.prod.yml` 只能跑一個 process，不能加 `--workers`，ingestion worker 也不能拆出去。
- 多個 process 各自用 `PersistentClient` 開同一個資料夾時，寫入會成功，但其他 process 會**查到舊資料**，而且不報錯（實測）。

**目標**：Chroma 變成獨立的 container，API 用 `HttpClient` 連線。

**現在的好處有限**：目前只有一個 process，沒有查到舊資料的問題。這個改動是為了之後擴展，代價是多維護一個 service。短期內不擴展的話，可以先不做。

**不做的事**：

- 不另外寫一層自己的 vector store API，直接用 Chroma 內建的 server。
- 不開多個 uvicorn worker，見 <u>Phase 2</u>。
- 不改用 `AsyncHttpClient`：LangChain 的 `Chroma` 不支援，而且 `ainvoke` 已經把查詢交給 thread 執行。

---

## 架構

```mermaid
flowchart LR
    subgraph N["現在"]
        A1["loginapi<br>API + ingestion + Chroma 引擎"] --> V1[("volume：loginapi-chroma")]
    end
    subgraph T["Phase 1 之後"]
        A2["loginapi<br>API + ingestion"] -->|"HttpClient，內部網路 chroma:8000"| C["chroma<br>chroma run"]
        C --> V2[("同一個 volume：loginapi-chroma")]
    end
```

- 只有 `chroma` 會碰 volume。`loginapi` 不再掛載它，避免兩個引擎開同一份檔案。
- Embedding 仍然在 `loginapi` 計算，`chroma` 只收到算好的 vector。

---

## 實測結果

| 測試 | 結果 | 對計畫的影響 |
|---|---|---|
| Server 直接開 `PersistentClient` 寫的資料夾 | 20 筆都在，查詢、`$and` filter、`get(where=...)` 正常 | 不用重新 ingest |
| 一次 upsert 3072 維、每筆 1000 字元的 chunk | 500、1000、2000 筆成功；**3000 筆失敗**：`Payload too large` | 要分批寫入（步驟 2） |
| Server 停止後重啟 | 停止時 `ConnectError`，恢復後原本的 `Chroma` handle 可以繼續用 | API 不用跟著重啟 |
| 建立 `HttpClient` | 0.37–0.45 秒 | 要移出 event loop（步驟 3） |
| 建立一個 `Chroma(...)` handle | 5.9 ms（server 在同一台機器） | 可以接受，每個 collection 只發生一次 |
| 預設 timeout | `Timeout(timeout=None)`，沒有上限 | 要自己設定（步驟 1） |

`get_max_batch_size()` 回傳 5461，但 3000 筆就已經失敗，所以**不能用它決定每批的大小**。

---

## Phase 1：換成 HttpClient

### 步驟 1：設定和 client

檔案：`app/core/config.py`、`app/vectorstore/client.py`

| 設定 | 預設值 | 說明 |
|---|---|---|
| `CHROMA_HOST` | `""` | 空字串：用 `PersistentClient`。有值：用 `HttpClient` |
| `CHROMA_PORT` | `8000` | |
| `CHROMA_TIMEOUT_SECONDS` | `30` | 建議值，未實測 |

- 沒設定 `CHROMA_HOST` 時行為不變，`uv run uvicorn` 本機開發和 unit test 不需要 server。
- chromadb 1.5.9 沒有公開的 timeout 設定，只能改 client 內部的 `httpx` session。這是 private attribute，所以要加一個測試，升級 chromadb 後失效就會發現。

### 步驟 2：分批寫入

檔案：`app/vectorstore/StoreIndexer.py` 的 `add_documents`

- 每批 500 個 chunk，低於實測成功的 2000 筆。
- `notify_kb_changed()` 維持在 `finally`，全部批次結束後只通知一次。
- 中途失敗會留下部分 chunk。`processor.py` 已經會清掉，而且 chunk id 固定，重跑會覆寫。

### 步驟 3：啟動時先連線

檔案：`app/main.py` 的 `lifespan`

- 現在第一次檢索時才建立 client，而且是在 event loop 上執行（`HybridRetriever.get_retriever()`）。換成 `HttpClient` 後會卡住約 0.4 秒。
- 改成在 `lifespan` 用 `asyncio.to_thread(get_chroma_db)` 先建立，連不上就啟動失敗。
- [0004-get-retriever-stays-sync](../decisions/0004-get-retriever-stays-sync-20261007.md) 已經預期這個情況，結論不變：`get_retriever()` 維持 sync。

### 步驟 4：Chroma 暫時斷線時不要標成 FAILED

檔案：`app/ingestion/worker.py`、`processor.py`、`repository.py`

現在 `process_document()` 遇到任何錯誤都標成 `FAILED`。換成 `HttpClient` 後，`chroma` 重啟的幾秒內處理的文件都會失敗。

```mermaid
flowchart TD
    A["worker 準備撈下一份文件"] --> B{"chroma heartbeat 正常？"}
    B -->|"否"| W["不撈，等下一次 poll（5 秒）<br>attempt_count 不變"]
    B -->|"是"| C["claim：attempt_count + 1"]
    C --> D{"處理結果"}
    D -->|"成功"| I["INDEXED"]
    D -->|"連線錯誤，還有次數"| P["退回 PENDING"]
    D -->|"連線錯誤，已試 3 次"| F["FAILED"]
    D -->|"其他錯誤，例如檔案沒有文字"| F
```

- 撈之前先檢查 heartbeat，否則 `chroma` 停機時，3 次機會會在幾秒內用完。
- 次數上限沿用 `INGESTION_MAX_ATTEMPTS`。
- 退回 `PENDING` 要和其他寫入一樣，帶 `attempt_count` 做 fencing。

### 步驟 5：Compose

檔案：`Dockerfile`、`docker-compose.yml`、`docker-compose.prod.yml`

```mermaid
flowchart LR
    D["deps<br>Python + uv sync 安裝的套件"] --> C["chroma<br>chroma run，沒有 API 的 code"]
    D --> A["api（最後一個 stage，預設）<br>COPY . . + uvicorn"]
    E1["改 app/main.py"] -.->|"只重新 build"| A
    E2["改 uv.lock"] -.->|"兩個都重新 build"| D
```

- 新增 `chroma` service，image 從**同一個 `Dockerfile` 的 `chroma` stage** build 出來：
  - 指令寫在 stage 的 `CMD`：`chroma run --path /app/chroma_data --host 0.0.0.0 --port 8000`
  - chromadb 版本一定和 client 相同，container user（uid 10001）也相同，volume 權限不用改。
  - 不直接沿用 API 的 image：那樣每次改 code 再 `up --build`，image 就會改變，Chroma 會跟著重啟，重啟期間搜尋會失敗。
  - 套件的 layer 由兩個 image 共用，不會安裝兩次。
  - Prod 用 `CHROMA_IMAGE` 指定 image。`API_IMAGE` 指向 registry 時，兩個 image 要**一起 build、一起 push**：`docker build --target chroma ...`。
  - 另一個選擇是官方 image `chromadb/chroma:1.5.9`（tag 存在），但資料路徑、volume 權限要另外處理，版本也要手動同步。
- Healthcheck：用 Python 的 `urllib` 呼叫 `/api/v2/heartbeat`，寫法和現有的 API healthcheck 相同。
- `loginapi`：
  - 加上 `CHROMA_HOST=chroma`，`depends_on` 設 `condition: service_healthy`。
  - 移除 `loginapi-chroma` volume。
- **Prod 不開放 port**：Chroma server 沒有設定驗證，連得到的人就能讀寫所有 tenant 的資料。
- Dev 只開放 `127.0.0.1`，方便在主機上跑 script。

### 步驟 6：搬移 scripts

檔案：`scripts/migrate_collection_names.py`、`scripts/migrate_to_tenant_collections.py`

- 改用 `client.py` 的同一個設定，否則 script 會另外開一個 `PersistentClient`。
- 只有在用 `PersistentClient` 時，才檢查資料夾是否存在。

### 步驟 7：測試

- Client 選擇：有、沒有 `CHROMA_HOST`，以及 timeout 有生效。
- 分批：1200 個 chunk 分成 3 批（500 + 500 + 200），只通知一次。
- Worker：heartbeat 失敗時不 claim；連線錯誤退回 `PENDING`；用完次數才 `FAILED`。
- 真實 server：測試自己啟動 `chroma run`，驗證接手 `PersistentClient` 的資料、3000 個 chunk、server 重啟後繼續使用。CI 的 unit job 會一起跑。

---

## 上線和還原

上線：

1. 停止 `loginapi`，備份 `loginapi-chroma` volume。
2. 啟動新的 compose。
3. 確認每個 collection 的筆數和上線前相同，再測一次查詢、上傳、刪除。

還原：停止 `chroma`，用回舊的 compose 和 image，掛載同一個 volume。Chroma 版本沒有變，所以資料格式相容（推論，只實測過 `PersistentClient` 寫入、server 讀取這個方向）。

> 不要讓新舊兩個版本同時跑：兩個引擎會開同一份檔案。

---

## Phase 2：多個 process（這次不做）

Phase 1 完成後**還不能**直接加 `--workers`：

| 項目 | 現況 | 要做什麼 |
|---|---|---|
| BM25 cache | 失效通知只在同一個 process 內有效，其他 process 靠 600 秒 TTL | 跨 process 通知，例如 PostgreSQL `LISTEN/NOTIFY` |
| Ingestion 排隊 | `claim_next()` 已經用 `SKIP LOCKED` | 不用改 |
| 叫醒 worker | `notify_ingestion_worker()` 只在同一個 process 內有效 | 可以接受：其他 process 每 5 秒 poll 一次 |
| 檔案儲存 | 本機 volume | 同一台機器可以共用；要多台機器才需要改 S3 |

---

## 完成後可能過時的文件

依 `docs/CLAUDE.md`，實作時不主動修改，只列出來：

- `docs/architecture/components/vector-store-20261224.md`
- `docs/modules/ingestion/in-process-worker-20261014.md`
- `docs/modules/vectorstore/vectorstore-collection-handle-cost-20261009.md`
- `docs/modules/vectorstore/vectorstore-retriever-structure-20261009.md`
- [frontend-and-aws-deployment](./frontend-and-aws-deployment-20261220.md)：Phase 4 的「Chroma 改獨立 server」

`CLAUDE.md` 和 `README.md` 提到 `PersistentClient` 的地方，跟著 code 一起更新。

---

## 待辦

- [x] 步驟 1：設定和 client
- [x] 步驟 2：分批寫入
- [x] 步驟 3：啟動時先連線
- [x] 步驟 4：斷線重試
- [x] 步驟 5：Compose
- [x] 步驟 6：搬移 scripts
- [x] 步驟 7：測試
- [x] 步驟 5 補充：`Dockerfile` 拆成 `deps`、`chroma`、`api` 三個 stage
- [ ] 在有 Docker 的機器驗證：volume 權限、healthcheck、啟動順序、還原
- [ ] 在有 Docker 的機器驗證：只改 `app/` 的 code 再 `docker compose up -d --build`，`chroma` container 沒有重啟
