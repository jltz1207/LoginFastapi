---
status: backlog
---

# 前端 MVP 與 AWS 部署計劃

| | |
|---|---|
| Author | `LAPTOP-I592N3QF\user` |
| Created | 2026-12-20 |
| Branches | `master` |
| Base commit | `3cd80ac` |
| Sessions | `8d0ef979-8969-4065-8a0f-1860580a6e7f` |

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

- [ ] **Rotate** 所有進過 git 的金鑰（Gemini、Groq、Tavily、`SECRET_KEY`）。
- [ ] 補前端需要的 endpoint：
  - `GET /knowledgebases`：列出自己的 KB
  - `GET /knowledgebases/{id}/documents`：文件和 ingestion 狀態
  - `GET /chats?knowledge_base_id=`：對話歷史
  - `DELETE` 文件 / KB，要同時刪 Chroma 的 chunks
- [ ] 決定 `tenant_slug`：前端預設送 `default`（A），或後端給預設值（B）。
- [ ] 新增 `docker-compose.prod.yml`：
  - 不 bind mount 程式碼、不用 `--reload`
  - `restart: unless-stopped`
  - Postgres port 不對外
  - 保留 `alembic upgrade head` 在啟動指令
- [ ] 確認 `/api/v1/healthcheck` 回 200（給 CloudFront 和監控用）。

**完成條件**：本機用 prod compose 跑起來，新 endpoint 都有 test。

### Phase 1：前端 MVP（約 1–2 週）

技術：React + Vite + TypeScript、TanStack Query、React Router，UI 用 Tailwind 或 shadcn/ui。
- 純 SPA，不需要 SSR，所以不用 Next.js。
- 放在同一個 repo 的 `frontend/`。

| 頁面 | API |
|---|---|
| Login / Register | `POST /users/login`、`/users/register` |
| KB 列表、建立 | `GET /knowledgebases`、`POST /knowledgeBases/create` |
| 上傳、文件狀態 | `POST /knowledgeBases/upload`（202）→ polling `GET /documents/{id}` 到 INDEXED / FAILED |
| Chat | `POST /chat`，`fetch` + `ReadableStream` 解析 SSE |
| 帳號設定 | `/users/update`、`/users/email`、`/users/password` |

Chat 的 SSE 事件處理：
- `token`：逐字加到回答
- `status` / `route`：顯示「正在檢索…」之類的進度
- `error` / `done`：結束這次回答

細節：
- 本機用 Vite proxy 把 `/api` 轉到 `http://localhost:80`，和正式環境一樣是同源。
- 401 → 清 token、回登入頁。403 **不要**登出（後端註解：token 有效但沒權限）。
- 改密碼後 `token_version` +1，舊 token 失效，前端要接住這個 401。

**完成條件**：本機 docker compose 環境走完「註冊 → 建 KB → 上傳 → 等 INDEXED → 聊天看到串流回答」。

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
- [ ] `tenant_slug`：A（前端送 `default`）或 B（後端預設）。
