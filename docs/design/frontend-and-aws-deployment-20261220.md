---
status: in-progress
---

# 前端 MVP 與 AWS 部署計劃

| | |
|---|---|
| Author | `LAPTOP-I592N3QF\user` |
| Created | 2026-12-20 |
| Updated | 2026-12-21 |
| Branches | `master`<br>`feature/phase0-frontend-prep`<br>`feature/phase1-frontend-1ab5ab` |
| Base commit | `3cd80ac` |
| Sessions | `8d0ef979-8969-4065-8a0f-1860580a6e7f`<br>`339a9990-fa8a-47d3-a87d-894b372800a3`<br>`7b7a7a07-e42d-4ccf-a33e-17d093bc7672` |

> 查證日期：2026-12-20。現況一節來自讀 `master@3cd80ac` 的程式碼；AWS 的 timeout、規格、價錢未實測，標「未查證」的部分上線前要再確認。

## Context

後端（FastAPI + LangGraph + Chroma + Postgres）已可用 docker compose 在本機跑起來，下一步是做一個前端，並部署到 AWS。

---

## 1. 現況：影響架構的事實

| 現況 | 位置 | 影響 |
|---|---|---|
| 沒有 `CORSMiddleware` | [`app/main.py`](../../app/main.py) | 前端若在另一個網域，瀏覽器會擋 |
| 只有 create / upload / get document，沒有「列出 KB、文件、對話」的 endpoint | [`knowledgeBases.py`](../../app/api/v1/endpoints/knowledgeBases.py)、[`chats.py`](../../app/api/v1/endpoints/chats.py) | 前端畫不出側欄、文件列表 |
| `/chat` 是 **POST + SSE**，事件 `status` / `route` / `token` / `error` / `done` | `chats.py:140-208` | 不能用 `EventSource`（只支援 GET），要用 `fetch` 讀 stream |
| JWT Bearer，login / register 回傳 `token` | [`users.py`](../../app/api/v1/endpoints/users.py) | 前端自己保存 token，放 `Authorization` header |
| Chroma 是 `PersistentClient`（本機目錄） | `app/vectorstore/client.py:7` | **有狀態**，不能多 instance |
| 檔案存本機磁碟；S3 版本只在註解提到，還沒實作 | `app/core/storage/` | 同上 |
| Ingestion worker 和 API 同一個 process | `app/ingestion/worker.py` | 只能單 process，不能開多個 uvicorn workers |
| `.env.prod` 的金鑰仍在 origin 的 git history | — | **上線前必須 rotate** |

> 結論：第一版最務實的是「**單台 EC2 跑 container + 持久 EBS**」。要水平擴展（ECS / Fargate）得先把 storage 改 S3、Chroma 換成獨立服務，見 <u>Phase 4</u>。

---

## 2. 目標架構（第一版）

```mermaid
flowchart LR
    U["使用者"] -->|"HTTPS"| CF["CloudFront（自己的網域, ACM 憑證）"]
    CF -->|"/*"| S3["S3 bucket：React build（OAC, 不公開）"]
    CF -->|"/api/*"| EC2["EC2：FastAPI container"]
    EC2 --> EBS["EBS：chroma_data, storages, flashrank cache"]
    EC2 --> RDS["RDS PostgreSQL 16（private subnet）"]
    SSM["SSM Parameter Store"] -.->|"開機時產生 .env.prod"| EC2
    ECR["ECR：asistai-api"] -.->|"docker pull"| EC2
```

- 前端和 API 在同一個 CloudFront 網域下，所以是同源，不用處理 CORS。
- GitHub Actions 用 OIDC role 推 image 到 ECR，不存 AWS access key。

---

## 3. 分階段計劃

### Phase 0：後端準備（本機，約 1–2 天）

- [ ] **Rotate** 所有進過 git 的金鑰（Gemini、Groq、Tavily、`SECRET_KEY`）。要在各服務的 console 由使用者自己做。
- [x] 補前端需要的 endpoint（branch `feature/phase0-frontend-prep`，所有路徑前面都有 `/api/v1`）：
  - `GET /knowledgeBases`：列出自己的 KB，新的在前
  - `GET /knowledgeBases/{id}/documents`：文件和 ingestion 狀態，新的在前
  - `GET /chats/messages?knowledge_base_id=&limit=200`：對話歷史，舊的在前；`limit` 是最多回傳最近幾則（1–500）
  - `DELETE /knowledgeBases/documents/{id}`、`DELETE /knowledgeBases/{id}`：回 204
- [x] 決定 `tenant_slug`：前端預設送 `default`（A），或後端給預設值（B）。選 A：Phase 1 的註冊頁固定送 `default`，後端不改。
- [x] 新增 `docker-compose.prod.yml`：
  - 不 bind mount 程式碼、不用 `--reload`，只跑一個 uvicorn process
  - `restart: unless-stopped`，API 有 healthcheck
  - Postgres 只在 `--profile local-db` 時啟動，port 不對外；用 RDS 時不加這個 profile
  - 保留 `alembic upgrade head` 在啟動指令
  - `ENV_FILE`（預設 `.env.prod`）和 `API_PORT`（預設 80）可以覆蓋
- [x] 確認 `/api/v1/healthcheck` 回 200（給 CloudFront 和監控用）。
- [x] `.dockerignore` 排除 `frontend`；dev compose 改用 `--reload-dir app`，避免 WatchFiles 監看 `frontend/node_modules`。

**完成條件**：本機用 prod compose 跑起來，新 endpoint 都有 test。

> 實測（2026-12-20）：
> - 單元測試 498 passed；新增 12 個在 `tests/api/test_kb_listing_and_deletion.py`。`tests/integration`（要 Postgres）沒跑。
> - 用 prod compose（`--profile local-db`、`API_PORT=8080`、全新 volume）依序測：
>   - register → 建 2 個 KB → list → upload → INDEXED → list docs → messages（空）
>   - 刪文件兩次：都回 204
>   - 刪 KB：回 204，之後查這個 KB 的文件回 404
>   - 刪完後 Chroma collection 的 count 是 0，`/app/storages` 沒有檔案

<br/>

> **刪除的行為**：
> - DB row 是 soft delete（設 `deleted_at`）。Chroma chunks、儲存的檔案、checkpointer thread 是真的刪掉。
>   - `documents.raw_text` 和 `summary` 還留在 DB row 裡。
> - Ingestion worker 正在處理（`PROCESSING`）的文件不能刪，會回 **409**。整個 KB 只要有一份在處理，整個 KB 都不能刪。
> - 先 commit DB，再刪 Chroma 和檔案。如果刪 Chroma 或檔案時失敗，會回 500；再送一次 DELETE 會把剩下的刪完。所以 DELETE 是 idempotent。
> - 已知限制：上傳和刪除 KB 同時發生時，新文件可能會寫進已刪除的 KB。這些文件不會被查到（所有查詢都先檢查 KB 歸屬），但會留下沒用的資料。

### Phase 1：前端 MVP（約 1–2 週）

技術：React + Vite + TypeScript、TanStack Query、React Router、Tailwind（沒有用 shadcn/ui）。
- 純 SPA，不需要 SSR，所以不用 Next.js。
- 放在同一個 repo 的 [`frontend/`](../../frontend/README.md)（branch `feature/phase1-frontend-1ab5ab`）。

- [x] Login / Register：`POST /users/login`、`/users/register`。註冊固定送 `tenant_slug: "default"`。
- [x] KB 列表、建立、刪除：`GET /knowledgeBases`、`POST /knowledgeBases/create`、`DELETE /knowledgeBases/{id}`
- [x] 上傳、文件狀態、刪除：
  - `POST /knowledgeBases/upload`（202）→ 每 2 秒 polling `GET /knowledgeBases/documents/{id}`，到 INDEXED / FAILED 就停
  - 列表用 `GET /knowledgeBases/{id}/documents`；`DELETE /knowledgeBases/documents/{id}`
  - 前端先檢查副檔名（`pdf`、`md`）和 10 MB；`PROCESSING` 時刪除鈕停用（後端會回 409）
- [x] Chat：歷史 `GET /chats/messages?knowledge_base_id=`；送出 `POST /chats/chat`，`fetch` + `ReadableStream` 解析 SSE。每個 KB 只有一條對話 thread。
  - `token`：逐字加到回答，用 `react-markdown` 顯示
  - `status` / `route`：顯示「Searching documents…」之類的進度
  - `error` / `done`：結束這次回答；結束後重新讀歷史
- [x] 帳號設定：`/users/update`、`/users/email`、`/users/password`
- [x] 本機用 Vite proxy 把 `/api` 轉到 `http://localhost:80`，和正式環境一樣是同源。
- [x] 401 → 清 token、回登入頁。403 **不要**登出（後端註解：token 有效但沒權限）。
- [x] 修正：連續上傳兩份文件時，第二份會一直顯示 `PROCESSING`（`111188a`）。原因是列表 refetch 先拿到終態，polling 停止，畫面卻仍用舊的 polling 結果。
- [x] Test mode（`27a1af7`）：`npm run dev` 時右下角的按鈕，用 `frontend/src/dev/mockApi.ts` 的假資料回應所有 API，沒有 backend 也能操作 UI。不會進 production build。
- [x] UI 改版（`ebbf323`）：全站深色主題，照參考圖調整 layout；沒有改 API 和 routing，也沒有新 dependency。
  - `/`、`/account`：深藍 top bar + sidebar；KB 列表改成卡片，帳號設定改成三個分頁
  - `/kb/:kbId`：全螢幕，左側文件、右側 chat，不顯示 sidebar
  - `/login`、`/register`：自製 SVG 夜景背景
  - 參考圖中沒有對應功能的元素都沒做，例如搜尋、通知、Remember me、頭像
- [ ] 改版後接真 backend 再走一次完成條件的流程（目前只在 test mode 測過）。
- [x] 改密碼後 `token_version` +1，舊 token 失效：前端改完密碼直接登出，要求用新密碼登入；其他地方拿到 401 也會回登入頁。

**完成條件**：本機 docker compose 環境走完「註冊 → 建 KB → 上傳 → 等 INDEXED → 聊天看到串流回答」。

> 實測（2026-12-20，Node 26.15.1、Vite 8.4.4、TypeScript 7.0.2）：
> - `npm run build`、`npm run lint`（oxlint）通過。
> - 在 Vite dev server（proxy 到 dev compose 的 port 80）依序測：
>   - register → 建 KB → 上傳 `.md`（202）→ polling 13 次後 INDEXED，停止 polling
>   - 問一題：先後收到 `Searching documents…`、`Checking relevance…`、`Writing the answer…`，再逐段收到 token；重新整理後歷史還在
>   - 改密碼時打錯 current password：顯示 403 訊息，沒有登出
>   - 把 localStorage 的 token 換成無效值：第一個 request 401，清 session、回登入頁；再用登入頁登入成功
>   - 刪文件（204）→ 刪 KB（204），列表變空
> - 沒有用 `openapi-typescript` 產生 types：它要求 TypeScript 5，和 Vite 範本的 TypeScript 7 衝突。改成手寫 `frontend/src/api/types.ts`，對照 `app/schemas/*.py`。

<br/>

> 實測（2026-12-21，只用 test mode，沒有接真 backend）：
> - `npm run build`、`npm run lint` 通過；production build 裡找不到 test mode 的程式碼。
> - 建 KB、上傳兩份文件都到終態（INDEXED / FAILED）、chat 串流、Stop、chat 錯誤、上傳不支援的檔案類型。
> - 帳號頁的 Profile、Email 儲存成功；Password 只測了兩次輸入不一致的提示。
> - 用參考圖的原尺寸截圖比對；375px 寬沒有橫向溢出（修正後量了 login、account、KB 內頁）。

<br/>

> [!warning] 實測到的 SSE 空窗
> 上面那一題，`Writing the answer…` 的 `status` 事件之後約 **42 秒**才收到第一個 token，中間沒有任何 byte。
> - 這比 CloudFront 預設的 30 秒 origin read timeout（未查證）長，上 AWS 前要先處理，見 Phase 2 的 SSE timeout 警告。
> - 慢的原因沒查（可能是 LLM provider 或 fallback）。

### Phase 2：AWS 基礎建設（約 2–3 天）

第一次建議用 console 手動建、每步記錄，之後再考慮 Terraform / CDK。

1. **帳號安全**：root 開 MFA、用 IAM Identity Center 使用者、設 **Budget alarm**（例如 USD 50 / 月）。
2. **網路**：VPC 分 public / private subnet。
   - EC2 security group 只允許 CloudFront managed prefix list 進 80。
   - 不開 22，用 **SSM Session Manager** 登入。
3. **RDS PostgreSQL 16**：例如 `db.t4g.micro`，private subnet，開自動備份。
   - 搬資料：`pg_dump` → `pg_restore`。
4. **EC2**：
   - Amazon Linux 2023，至少 `t3.medium`（4GB RAM；flashrank 和 LangGraph 吃記憶體，跑起來後依實際用量調整，未實測）。
   - EBS 給 `chroma_data`、`storages`，用 DLM 每日 snapshot。
   - 安裝 Docker + compose plugin。
   - IAM role：ECR pull、SSM 讀參數、CloudWatch Logs。
5. **ECR**：建 `asistai-api` repository。
6. **S3 + CloudFront**：
   - 前端 bucket 用 OAC；SPA 的 403 / 404 導回 `/index.html`。
   - `/api/*` behavior：不 cache、轉發 `Authorization` header 和 query string、允許 POST。
7. **網域**：Route 53 + ACM。CloudFront 用的憑證**必須建在 `us-east-1`**。

> [!warning] SSE 的 timeout
> CloudFront origin read timeout 預設 30 秒（未查證）。Agent 跑工具或檢索時若太久沒送出任何 byte，連線會被切斷。
> - 可調高到 60 秒，再高要申請 quota（未查證）。
> - 或讓後端處理期間定時送 `: keepalive` 註解行。
> - 改用 ALB 也有 60 秒 idle timeout，問題一樣。

### Phase 3：CI/CD（約 1 天）

- **後端**：push 到 master → 跑 test → build image（tag 用 git SHA）→ push ECR → SSM Run Command 在 EC2 執行 `docker compose pull && docker compose up -d`。
- **前端**：`npm run build` → `aws s3 sync dist/ s3://<bucket> --delete` → CloudFront invalidation `/index.html`。
- **認證**：GitHub Actions 用 OIDC assume IAM role，trust policy 限定這個 repo 和 branch。

### Phase 4：上線後強化（有需要才做）

| 觸發條件 | 改動 |
|---|---|
| 要多台 / auto scaling | storage 改 S3（照現有 interface 實作 S3 client）；Chroma 改獨立 server 或換 pgvector；worker 拆成獨立 service → ECS Fargate + ALB |
| 被濫用、API 費用暴增 | AWS WAF rate limit，後端加 per-user quota |
| 要看錯誤和延遲 | CloudWatch Logs + alarm（5xx、CPU、磁碟） |
| 想省錢 | Postgres 改回 EC2 上的 container（省 RDS，但備份自己處理） |

---

## 4. 成本粗估（未查證，以 AWS Pricing Calculator 為準）

| 項目 | 每月約 |
|---|---|
| EC2 `t3.medium` | USD 30 |
| RDS `db.t4g.micro` + 20GB | USD 15–20 |
| S3、CloudFront、Route 53、ECR（小流量） | 幾美元 |
| LLM API | 另計 |

---

## 5. 待決定

- [ ] Postgres：RDS（建議）或 EC2 上的 container。
- [ ] 網域：已有，或在 Route 53 新買。
- [x] `tenant_slug`：選 A，前端送 `default`（見 Phase 0）。
