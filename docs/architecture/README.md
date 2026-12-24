# architecture/：系統流程圖與元件

一個檔案講一個 flow，依功能分資料夾；`components/` 則一個檔案講一個元件：由什麼組成、能怎麼換。先看 [總覽](overview-20261218.md)，再依需要看個別 flow。

## startup/：啟動

- [App 啟動與關閉](startup/app-startup-20261218.md)

## auth/：帳號與權限

- [註冊](auth/register-20261218.md)
- [登入](auth/login-20261218.md)
- [需要登入的 request：三關權限檢查](auth/authenticated-request-20261218.md)
- [使用者資料：查詢與修改](auth/user-profile-20261218.md)

## knowledge-base/：知識庫與上傳

- [建立 knowledge base](knowledge-base/create-knowledge-base-20261218.md)
- [上傳文件（request 本身）](knowledge-base/upload-document-20261218.md)
- [查詢文件處理狀態](knowledge-base/document-status-20261218.md)

## ingestion/：背景處理文件

- [Ingestion queue：worker 怎麼領取文件](ingestion/ingestion-queue-20261218.md)
- [處理一份文件：從原檔到可搜尋](ingestion/process-document-20261218.md)

## chat/：發問

- [發問：POST /chats/chat 與 SSE](chat/chat-request-20261218.md)
- [改寫追問：resolve 節點](chat/resolve-question-20261218.md)
- [決定 Route：cascade 與 fallback chain](chat/route-decision-20261218.md)
- [舊的查詢 API：POST /knowledgeBases/query](chat/legacy-query-20261218.md)

## branches/：各 Route 怎麼回答

- [LOOKUP：查知識庫裡的具體內容](branches/lookup-20261218.md)
- [GLOBAL：整個知識庫的摘要題](branches/global-20261218.md)
- [METADATA：查文件屬性](branches/metadata-20261218.md)
- [MULTI_HOP：需要多次檢索的問題](branches/multi-hop-20261218.md)
- [NO_RETRIEVAL：常識題](branches/no-retrieval-20261218.md)
- [META：問系統本身](branches/meta-20261218.md)

## shared/：多個 flow 共用

- [Hybrid 檢索：BM25 + dense + rerank](shared/hybrid-retrieval-20261218.md)
- [LLM 呼叫與 fallback](shared/llm-fallback-20261218.md)

## ops/：維運

- [Healthcheck](ops/healthcheck-20261218.md)
- [補產生文件摘要](ops/backfill-summaries-20261218.md)
- [搬移 Chroma collection](ops/migrate-collections-20261218.md)

## components/：元件的結構

- [Vector store](components/vector-store-20261224.md)
- [LLM provider](components/llm-provider-20261224.md)
- [Embedding](components/embedding-20261224.md)
- [資料庫（Postgres）](components/database-20261224.md)
- [檔案儲存](components/file-storage-20261224.md)

沒有寫的元件：

- BM25 index 與 reranker：只用在檢索，見 [Hybrid 檢索](shared/hybrid-retrieval-20261218.md)。
- Tavily 網路搜尋：只有 LOOKUP 使用，見 [LOOKUP](branches/lookup-20261218.md)。

## 沒有寫的 flow

- Alembic migration：標準的 `alembic upgrade head`，見 [CLAUDE.md](../../CLAUDE.md)。
- `router/speculative.py`、`cache/semantic_cache.py`：實驗中，沒有接上 graph。
- `ask_human` 工具：已從 `Lookup_RAG_TOOLS` 拿掉。
- 刪除 KB 或文件、列出文件：目前沒有 API。
