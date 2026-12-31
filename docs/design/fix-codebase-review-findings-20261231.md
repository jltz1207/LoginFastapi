---
status: finished
---

# 修復 codebase review 發現的問題

| | |
|---|---|
| Author | `Jason` |
| Created | 2026-12-17 |
| Branches | `master` |
| Base commit | `fe13f99` |
| Sessions | `707e30bd-b25a-4c28-aafe-31d10e59820e` |

> 查證日期：2026-12-17；執行結果更新於 2026-12-31。問題 ID（H1、M3…）的說明與證據在 `artifacts/codebase-review.md`（`artifacts/` 已被 git ignore，只存在本機）。

## 執行結果（2026-12-31）

B1–B5 都已 merge 進本機 `master`。Merge B2 後的完整測試：561 passed、23 skipped（需要 PostgreSQL）。

| | 實際 branch | 完成的問題 | Merge commit |
|---|---|---|---|
| B1 | `claude/fix-auth-accounts-740fd3` | H1、H3、M5（含 `token_version`）、L2、L5 與 M10 的 users 部分 | `fed1f0c` |
| B2 | `claude/fix-broken-endpoints-543c91` | H2、M1、M2、M8、L3、L5 與 M10 的 knowledge base、healthcheck 部分 | `ac74736` |
| B3 | `claude/harden-runtime-fed2f7` | M3、M9、M10 的其餘部分、L1 | `8419855` |
| B4 | `claude/add-ci-f3837c` | M11 | `bcea1b8` |
| B5 | `claude/chat-scaling-f0cbce` | M6、M7、L4 | `d37b5f3` |

**和原計劃不同的地方**

- 五個 branch 同時進行，沒有照 B3 → B4 → B5 的順序。
- `token_version`（原 M5b）改在 B1 做，L3 改在 B2 做。
- B2 最後才 merge。在那之前，H2（`f7607f3`）、M2（`fc3950a`）、M1（`afa67d6`）已在 `master` 另外修好。
- `/users/email` 遇到已使用的 email 時，由 500 改成 409（`d8fa158`），原計劃沒有列出。
- L6：`README.md` 已在 `14a64cc` 重寫。
- `.env.prod` 已在 `3434b45` 取消 git 追蹤。

**仍待處理**

- [ ] M4：租戶註冊政策（邀請制、email 驗證），需要另開 plan。
- [ ] 確認 `.env.prod` 曾 commit 的 key 是否為真實值，是的話要 rotate；取消追蹤不會清掉 git 歷史。
- [ ] 確認 CI 在 GitHub 上通過，包括本機跳過的 23 個 PostgreSQL 測試。
- [ ] B5 的量測（20 個同時 chat 的等待時間、長 thread 的 prompt token 數）沒有找到紀錄。

## 問題與修正說明

H / M / L 代表嚴重程度高 / 中 / 低。「問題」描述的是修正前的行為。

### B1：登入與帳號安全

**H1：舊 token 可以接管別人的帳號（最嚴重）**

- **問題**：JWT 只用 email 辨認使用者，但 email 可以更改，也可以被別人重新註冊。例如 A 用 `victim@x.com` 註冊並取得 token，再改掉 email；之後真正的 victim 用這個 email 註冊，A 的舊 token 就變成 victim 的身分，連密碼都能改。
- **修正**：JWT 改用不會變的 `user.id`（`sub`）。所有舊 token 因此失效，使用者要重新登入。

**H3：改帳號資料時回 500，但其實已經寫入**

- **問題**：`commit()` 後 SQLAlchemy 物件會過期，產生 response 時再讀取就出現 `MissingGreenlet`。使用者以為改密碼失敗，其實舊密碼已經不能用。
- **修正**：`async_sessionmaker` 設定 `expire_on_commit=False`，commit 後仍可讀取物件。

**M5：帳號控制不足**

| 問題 | 修正 |
|---|---|
| 停用的帳號仍可登入 | 登入和每次 request 都檢查 `is_active` 和 `deleted_at` |
| 改密碼、改 email 不需舊密碼 | 必須提供 `current_password`，錯誤時回 403 |
| 改密碼後舊 token 仍有效 | 新增 `users.token_version`，改密碼時加 1，舊 token 全部失效 |

**L2：可以試出帳號是否存在**

- **問題**：帳號不存在回 404，密碼錯誤回 500。
- **修正**：兩者都回相同的 401。帳號不存在時也會做一次密碼 hash 比對，避免從回應時間看出差別。

**L5（帳號部分）**

- **問題**：缺少必填欄位時回 500；`/update` 沒有給 `first_name` 也會回 500。
- **修正**：缺少必填欄位回 422；`/update` 沒有提供的欄位保持不變。

### B2：壞掉的 endpoint

| ID | 問題 | 修正 |
|---|---|---|
| H2 | `.md` 上傳後全部變成 `FAILED`，因為 loader 需要的 `unstructured` 沒有安裝 | 直接以 UTF-8 解碼，不需要該套件 |
| M1 | `/knowledgeBases/query` 每次都失敗，因為回傳欄位和 response model 不符 | 移除 endpoint；提問用 `/chats/chat` |
| M2 | `/healthcheck` 一定回 500，因為漏了 `await` | 補上 `await`，不再回傳伺服器 IP 和 exception 內容 |
| M8 | Web search 失敗時，整次回答中斷 | 記錄 warning，用原有文件繼續回答 |
| L3 | 先把整個檔案讀進記憶體，才檢查 10 MB 上限 | 先看檔案大小，最多只讀 10 MB + 1 byte |
| L5 | Knowledge base 標題重複或空白時回 500 | 重複回 409，空白回 422 |

### B3：執行環境與資料外洩

**M3：敏感資料寫進 log**

- **問題**：`echo=True` 寫死在程式裡，密碼 hash、對話和文件內容都會出現在 log。
- **修正**：新增 `SQL_ECHO`，預設關閉；`hide_parameters=True` 讓參數值在打開時也不會出現。

**M9：Docker image 可能包含 secrets**

- **問題**：沒有 `.dockerignore`，`COPY . .` 會把 `.env.prod` 和 `.git` 放進 image，而且程式以 root 執行。
- **修正**：加入 `.dockerignore`，改用權限受限的 `app` 使用者執行。

**M10：錯誤訊息洩漏內部資訊**（B1、B2 也各修了一部分）

- **問題**：Exception 內容直接回給 client，可能包含 SQL 或主機名稱。
- **修正**：未處理的錯誤由 `UnhandledErrorMiddleware` 回固定訊息和 `request_id`，細節只寫進 log。

**L1：第二個 fallback LLM 沒有作用**

- **問題**：程式沒有讀取 `FALLBACK_LLM_*_2`，第二個 fallback 只是第一個的複本。
- **修正**：使用自己的設定；沒有設定 key 時略過（Ollama 除外）。

### B4：自動測試

**M11：沒有 CI**

- **問題**：沒有自動測試，而且原有測試用假的 DB session，抓不到 H1、H3、M2。
- **修正**：push 到 `master` 或開 PR 時，GitHub Actions 會執行：
  - 全部 unit test。
  - 在真實 PostgreSQL 上跑 migration 和 integration test，並檢查只有一個 Alembic head。
  - 套件漏洞掃描（`pip-audit`）和 git 歷史的 secrets 掃描（`gitleaks`），只回報，不會擋 merge。

### B5：對話的擴展性

**M6：Chat 長時間占用 DB connection**

- **問題**：每個 chat 在整段串流期間都占用一條 connection，而 pool 上限是 15 條，約第 16 個同時進行的 chat 就要等待。
- **根本原因**：`Depends(get_db)` 讓 session 一直開到 response 送完，但真正占住 connection 的是沒有結束的 transaction。第一個 query（`getCurrentUser`）借出 connection 並自動開始 transaction，要到 `commit()`、`rollback()` 或 `close()` 才會歸還。
- **修正**：保留 `Depends(get_db)`，在串流開始前 `await db.commit()` 結束 transaction 並歸還 connection；儲存訊息時由 `_save_turn()` 另開一個短 session。

**M7：對話越長，費用越高**

- **問題**：LOOKUP 每次都把整段歷史送給 LLM。歷史太長時，還會用完單次提問的 token 上限，令 web search 一直被跳過。
- **修正**：最多送之前 6 則訊息（`app/agent/history.py`），計算 token 上限時不算舊對話。

**L4：訊息編號可能重複**

- **問題**：編號是「目前最大值 + 1」，兩個問題同時送出時可能拿到相同編號。
- **修正**：資料庫加上 unique constraint，衝突時重新編號，最多嘗試 5 次。

> M6、M7 的問題是依程式碼推論，沒有找到修正前後的負載量測紀錄，實際改善幅度未知。

> 以下是 2026-12-17 的原計劃，只更新了完成條件；branch 名稱和分工以上面為準。

## 結論

**要開 branch，並用 worktree。** 分成 5 個 branch，不要全部塞在一個，也不要一個問題開一個。

- 安全修復（H1）要能單獨 merge，不被其他工作拖住。
- 同一個檔案的修改放在同一個 branch，減少 conflict。
- B1、B2 的檔案不重疊，可以同時做。B3 之後要依序進行。

```mermaid
flowchart LR
    P0["Phase 0<br/>.env.prod、commit plan"] --> B1["B1 fix-auth-accounts<br/>H1 H3 M5a L2 L5a"]
    P0 --> B2["B2 fix-broken-endpoints<br/>H2 M1 M2 M8 L5b"]
    B1 --> B3["B3 harden-runtime<br/>M3 M5b M9 M10 L1 L3"]
    B2 --> B3
    B3 --> B4["B4 add-ci<br/>M11"]
    B4 --> B5["B5 chat-scaling<br/>M6 M7 L4"]
```

- B3 要等 B1 和 B2：它會再改 `session.py`、`users.py` 和 `knowledgeBases.py`。
- M4（租戶註冊政策）需要先決定產品行為，不在這 5 個 branch 內。

## Branch 總覽

| Branch | 問題 | 主要檔案 | Migration | 使用者會感受到的改變 |
|---|---|---|---|---|
| `worktree-fix-auth-accounts` | H1、H3、M5a、L2、L5a | `jwtService.py`、`users.py`、`schemas/users.py`、`db/session.py` | 無 | 全部使用者要重新登入；改密碼要帶舊密碼 |
| `worktree-fix-broken-endpoints` | H2、M1、M2、M8、L5b | `md_loader.py`、`knowledgeBases.py`、`api.py`、`searcher.py` | 無 | `.md` 可以使用；`/query` 移除 |
| `worktree-harden-runtime` | M3、M5b、M9、M10、L1、L3 | `config.py`、`session.py`、`Dockerfile`、`llm/factory.py` | **有**（`token_version`） | 錯誤訊息與 status code 改變 |
| `worktree-add-ci` | M11 | `.github/workflows/`、`tests/` | 無 | 無 |
| `worktree-chat-scaling` | M6、M7、L4 | `chats.py`、`generator.py`、`conditional.py` | **可能有**（unique constraint） | 長對話的回答可能不同 |

L6（README 過期）可以直接在 `master` 改，不需要 branch。

## Phase 0：開 branch 之前

1. **檢查 `.env.prod`**（由你執行，我沒有看過內容）。
   - 含真實值：先 rotate 全部 key，再執行 `git rm --cached .env.prod`。
   - 只有 placeholder：改名成 `.env.prod.example`。
   - 注意：取消追蹤的 commit 被 pull 或 checkout 到其他 clone、worktree 時，會刪掉那裡的 `.env.prod`。先備份。
2. **Commit 這份 plan 到 `master`**，worktree 才看得到它。
3. **先不要 commit `artifacts/security-review.md`**：裡面有 H1 的攻擊步驟，等 B1 merge 後再決定。
4. **舊 branch**：
   - `worktree-feature-refactor-plans`、`master_refactor_vectorstore` 已 merge，可以刪除。
   - `worktree-cascade-llm-layer-plan` 還有 1 個 commit 沒有 merge，刪除前要先確認。

## B1：`worktree-fix-auth-accounts`（最優先）

每一項是一個 commit，先寫會失敗的測試再修。

| 順序 | Commit | 內容 |
|---|---|---|
| 1 | `test(auth): exercise the account endpoints through the real router` | 新增 `tests/api/test_account_endpoints.py`，使用 in-memory SQLite。沿用 review 時驗證過的做法，不需新套件 |
| 2 | `fix(auth): identify users by id in the JWT (H1)` | `sub = str(user.id)`；`getCurrentUser` 用 id 查詢；沒有 `sub` 的舊 token 回 401 |
| 3 | `fix(db): keep objects readable after commit (H3)` | `expire_on_commit=False` |
| 4 | `fix(auth): reject inactive and deleted users (M5)` | login 與 `getCurrentUser` 都檢查 `is_active`、`deleted_at` |
| 5 | `fix(users): require the current password for account changes (M5)` | 改密碼、改 email 都要帶 `current_password` |
| 6 | `fix(users): return 401 for any failed login (L2, L5)` | 帳號不存在和密碼錯誤回應相同；缺少欄位回 422 |

**要一起改的既有測試**：`tests/auth/test_tenant_scoping.py:123` 用 email 建立 token。

**完成條件**

- [x] 帳號 A 改掉 email、B 用該 email 註冊後，A 的舊 token 只能代表 A。
- [x] `/users/update`、`/users/email`、`/users/password` 成功時回 200。
- [x] `is_active=False` 的使用者不能登入，既有 token 也失效。
- [x] 全部測試通過（baseline：373 passed；B1 單獨為 409 passed）。

**尚未解決**：改密碼後，舊 token 在到期前仍有效，由 B3 的 `token_version` 處理。

## B2：`worktree-fix-broken-endpoints`（可與 B1 同時）

| 順序 | Commit | 內容 |
|---|---|---|
| 1 | `fix(ingestion): load markdown without unstructured (H2)` | `md_loader` 直接 decode UTF-8（`utf-8-sig`）。測試要呼叫真正的 `base_loader.load()` |
| 2 | `refactor(kb): remove the broken /query endpoint (M1)` | 刪除 endpoint、相關 schema、`pipelines.py` |
| 3 | `fix(api): await the healthcheck query (M2)` | 補 `await`；不回傳 IP 與例外內容 |
| 4 | `fix(agent): keep answering when web search fails (M8)` | Tavily 回傳不是 list 時視為沒有結果，保留原有文件 |
| 5 | `fix(kb): validate the knowledge base title (L5)` | 沒有標題回 422；重複標題回 409 |

**完成條件**

- [x] 真正的 loader 能讀取含中文的 `.md`，ingestion 測試得到 `INDEXED`。
- [x] `/healthcheck` 有 version row 時回 200。
- [x] Tavily 失敗時，chat 仍會產生答案。

**注意**

- Markdown 語法會留在 chunk 裡，和 `unstructured` 輸出的純文字不同。標題資訊可能有助於檢索，這一點未實測。
- 之前失敗的 `.md` 不會自動重跑，需要重新上傳。
- `CLAUDE.md` 有描述 `/query` 的 legacy path，要同步移除。

## B3：`worktree-harden-runtime`（B1、B2 merge 後）

1. M3：新增 `SQL_ECHO`，預設 `False`，並設定 `hide_parameters=True`。
2. M10：統一 exception handler；細節寫進 log，client 只收到固定訊息與 `request_id`。
3. M9：加 `.dockerignore`（`.env*`、`.git`、`.venv`、`chroma_data`、`storages`、`.claude`），container 改用 non-root。
   - 現在 container 可能依賴 image 內的 `.env.prod`，改完必須在執行時注入。
   - `chroma_data` 和 `storages` 的 volume 權限要一起調整。
4. M5b：`users.token_version` 加 migration；JWT 帶版本號，改密碼時加 1。
5. L1：修正第二組 fallback 設定。L3：超過 10 MB 就停止讀取。

**完成條件**

- [x] Log 中找不到 SQL 參數。
- [ ] Image 內沒有 `.env*` 和 `.git`，container 能啟動。（`.dockerignore` 已排除兩者，container 也改用 non-root；沒有找到實際檢查 image 內容的紀錄）
- [x] 改密碼後舊 token 回 401。

Migration 依照專案慣例：先給你看 SQL，確認後才在 dev DB 執行。

## B4：`worktree-add-ci`

- GitHub Actions 在 push 和 PR 時執行 `uv sync --frozen` 與 pytest，環境變數用 dummy 值。
- 用 PostgreSQL service 執行 `alembic upgrade head` 和帳號 endpoint 測試。
- 加入 `pip-audit` 與 secrets 掃描，補上 review 沒做到的部分。

B4 排在 B3 之後，是為了不擋 H1。若你想先有 CI，也可以移到最前面，它和 B1、B2 的檔案不重疊。

## B5：`worktree-chat-scaling`

1. M6：串流開始前結束 transaction，寫入訊息時另開 session。
2. M7：LOOKUP 的歷史加上則數上限。不能切開 `tool_calls` 和對應的 `ToolMessage`，否則 provider 會拒絕整段歷史。
3. L4：`(user_id, knowledge_base_id, sequence_number)` 加 unique constraint，衝突時重試。Migration 前要先檢查既有重複資料。

動手前先量測：同時開 20 個 chat 的等待時間，以及長 thread 的 prompt token 數。M6、M7 目前是依程式碼推論。

## 操作方式

以 B1 為例，在 repo root 執行：

```powershell
git worktree add .claude/worktrees/fix-auth-accounts -b worktree-fix-auth-accounts master
```

```powershell
cd .claude/worktrees/fix-auth-accounts; uv sync
```

跑測試不需要真實的 `.env.dev`，用 dummy 值即可：

```powershell
$env:DATABASE_URL='postgresql+psycopg://u:p@127.0.0.1:1/none'; $env:SECRET_KEY='x'*40; uv run python -m pytest -q
```

B1 完成並 review 後，回到 repo root 執行：

```powershell
git merge --no-ff worktree-fix-auth-accounts
```

```powershell
git worktree remove .claude/worktrees/fix-auth-accounts
```

```powershell
git branch -d worktree-fix-auth-accounts
```

- `.claude/worktrees/` 已在 `.gitignore`。
- `.env.dev`、`chroma_data/`、`storages/` 不會被帶進新的 worktree。要啟動 server 時，需自行複製 `.env.dev`。
- 兩個 worktree 若連到同一個 dev DB，ingestion worker 會互搶 `documents`。其中一個要設定 `INGESTION_WORKER_ENABLED=false`。
- B1、B2 其中一個 merge 後，另一個先 `git merge master` 再跑一次測試。

## 待決定

| # | 問題 | 建議 | 影響 |
|---|---|---|---|
| 1 | `.env.prod` 是否含真實 key？ | 有就立即 rotate | Phase 0 |
| 2 | 有 client 在用 `POST /knowledgeBases/query` 嗎？ | 沒有就刪除；它目前每次都失敗 | B2 第 2 項 |
| 3 | 改密碼、改 email 要求 `current_password` 可以嗎？ | 可以，但前端要同步修改 | B1 第 5 項 |
| 4 | 租戶註冊要改成邀請制嗎（M4）？ | 邀請制，加上 email 驗證 | 另開 plan |
