---
status: backlog
---

# 加入 RAG eval set

| | |
|---|---|
| Author | `Jason` |
| Created | 2026-12-23 |
| Branches | `feature/phase0-frontend-prep` |
| Base commit | `da55dc2` |
| Sessions | `43aa3b7d-0649-4a00-8eab-c1fe945d4a49` |

> 查證日期：2026-12-23。現況來自讀 `da55dc2` 的程式碼。標「實測」的數字用 Python 3.12.13、langchain-community 0.4.2、rank-bm25 0.2.2 跑出來，沒有呼叫 Gemini。其餘是設計或目標，未實測。

## Context

AsistAi 有單元測試，但沒有任何東西量度「找得對不對、答得對不對」。這份計劃加入一份固定考題，讓每次改檢索、prompt 或模型都有前後數字。

**最小可交付範圍是 Phase 0–2**：40 條檢索考題、一張比較表、一個用數字證明的修正。Phase 3–5 之後再做。

---

## 1. 寫計劃時已發現的問題

### 1.1 純中文問題，BM25 沒有作用，還會擠走正確結果

[`bm25_index.py:93`](../../app/rag/retriever/bm25_index.py) 用 `BM25Retriever` 的預設分詞，即按空格切。中文沒有空格，整句變成一個 token，所以對不上任何 chunk。

實測：52 篇筆記切成 1,434 個 chunk，6 條試驗問題：

| 問題 | 預設分詞：分數大於 0 的 chunk | CJK bigram：分數大於 0 的 chunk |
|---|---|---|
| 只有八題答對十題的話，信賴區間有多寬？ | 0 | 158 |
| 調整用的考題和沒看過的考題，v2 分別拿幾分？ | 0 | 113 |
| 恢復執行的時候用哪個指令把人的回覆傳回去？ | 0 | 224 |
| 怎樣把舊的對話訊息刪掉？ | 0 | 104 |
| eval set 和 benchmark 有什麼分別？ | 167 | 402 |
| PostgresStore 的 autocommit 有什麼陷阱？ | 341 | 542 |

BM25 全部 0 分時，仍然會回傳 4 個 chunk。它們接著影響合併結果：

```mermaid
flowchart TD
    Q["只有八題答對十題的話，信賴區間有多寬？"] --> B["BM25：全部 0 分，仍回 4 個無關 chunk"]
    Q --> D["Dense（假設完美）：正確 chunk 排第 1"]
    B -->|"第 4 名：0.6 / 64 = 0.0094"| R["RRF 合併，取前 4"]
    D -->|"第 1 名：0.4 / 61 = 0.0066"| R
    R --> X["4 個都是無關 chunk，正確的被丟掉"]
```

- 實測：用真的 `HybridRetriever((0.6, 0.4))` 配一個永遠把正確 chunk 排第 1 的假 dense retriever，`top_k=4` 和 `top_k=8` 的結果都**沒有**正確 chunk。
- LOOKUP（[`retrieval.py:12`](../../app/agent/nodes/retrieval.py)）和 MULTI_HOP（[`multi_hop.py:60`](../../app/routing/branches/multi_hop.py)）都用這組權重。
- 推論：這類問題會被 grader 判為不相關，然後轉去 web search，所以使用者未必察覺。

> bigram 不是保證有效：同一組 6 條問題，hit@4 由 3/6 變 4/6，其中「怎樣把舊的對話訊息刪掉？」由第 4 名變成找不到（預設分詞那次是 0 分時碰巧撞中）。6 條太少，要用正式考題判斷。

### 1.2 Rerank 現在不能改善「有沒有找到」

LOOKUP 先取 4 個，再 rerank 取 4 個。Rerank 只改次序，不會帶入新的 chunk，所以 recall@4 必定和沒有 rerank 一樣。[`reranker.py`](../../app/rag/reranker/reranker.py) 的註解寫的典型用法是 8 → 4。

### 1.3 不能用 chunk id 當標準答案

- `FlashrankReranker` 重建 `Document` 時沒有帶 `id`，實測 rerank 後 `id` 是 `None`。
- 改 `chunk_size` 之後，所有 chunk id 的意思都會變。

所以考題記錄**來源檔案 + 原文引用**，見 §3.2。

---

## 2. 量度甚麼

| 層 | 問題 | 需要 LLM 嗎 | Phase |
|---|---|---|---|
| Retrieval | 正確段落有沒有進入前 4？ | 不用，只要 embedding | 1–2 |
| Answer | 答案對嗎？有沒有根據？ | 要 | 3 |
| Router | 有沒有分到正確的 branch？ | 部分 | 4 |

由 retrieval 開始：最便宜、結果最穩定，而且段落找錯了，答案不可能靠文件答對。

---

## 3. 考題

### 3.1 Corpus

- 用自己的筆記快照：`ai/agent`、`ai/eval-set`、`ai/context-engineering`，即 §1.1 那 52 篇，再加 2 份由筆記匯出的 PDF，覆蓋 PDF loader。
- 選它的原因：中英夾雜，和真實用法相近；很多篇主題相似，容易混淆；有自己實測的數字，模型猜不到。
- 複製到 `evals/corpus/` 後凍結。筆記之後改了，也不更新這份快照。
- 放進 repo 前，人手檢查一次沒有個人或公司資料。

### 3.2 格式

`evals/cases/rag.jsonl`，一行一條：

```json
{"id": "rag-001", "split": "dev", "type": "zh", "query": "只有八題答對十題的話，信賴區間有多寬？", "source": "02-building.md", "evidence": ["49%–94%"], "must_include": ["49%", "94%"], "origin": "handwritten"}
```

- `evidence`：正確 chunk 必須包含的原文，符合任何一句就算找到。比對前先統一空白。
- `must_include`：答案必須出現的事實，Phase 3 才用。
- 不同資料夾有同名檔案時，`source` 要寫相對路徑。

### 3.3 數量

| `type` | 數量 | 目的 |
|---|---|---|
| `zh`：純中文 | 12 | 直接量度 §1.1 |
| `mixed`：中英夾雜 | 12 | 最常見的問法 |
| `en`：英文問中文文件 | 8 | 跨語言 |
| `exact`：函式名、設定名 | 8 | BM25 應該較強的地方 |
| **可回答，合計** | **40** | dev 28 條，held-out 12 條 |
| `unanswerable`：文件沒有答案 | 10 | Phase 3 才用 |

- 每類按比例分到 dev 和 held-out。
- 問題要換個說法，不可照抄標題，否則 BM25 會佔便宜。
- 可以用 LLM 起草，但每條都要自己核對原文，並把 `origin` 標為 `llm_draft`。
- §1.1 的 6 條已經看過結果，只能放 dev。

---

## 4. 檔案結構

```text
evals/
  corpus/              # frozen documents
  cases/
    rag.jsonl
    router.jsonl       # Phase 4
  index.py             # corpus -> isolated Chroma
  metrics.py           # hit@k, MRR, Wilson interval
  configs.py           # the retrieval variants to compare
  run_retrieval.py
  run_answer.py        # Phase 3
  run_router.py        # Phase 4
  results/             # committed summaries
  .cache/              # gitignored: Chroma, query vectors, raw output
tests/evals/           # tests for metrics and case files, no API
```

- `evals/` 加進 `.dockerignore`，`evals/.cache/` 加進 `.gitignore`。
- 不引入 RAGAS 或 DeepEval。hit@k 和 MRR 只有幾行，自己寫較易解釋。

### 4.1 和正式資料隔離

- `settings` 在 import 時就讀好，所以 runner 要在 import `app` **之前**設定 `CHROMA_PERSIST_DIRECTORY=evals/.cache/chroma`。
- Runner 啟動時檢查路徑真的在 `evals/.cache/` 之下，否則立即停止。
- tenant、user、KB 用固定的假 id。

### 4.2 重用正式的 ingestion

`index.py` 直接呼叫 `process_document()`，透過 `IngestionDeps` 注入：

- 記憶體版 repository，不需要 PostgreSQL
- 不呼叫 LLM 的假 summarizer
- 從 `evals/corpus/` 讀檔的 `download_file`

這樣 loader、cleaning、chunker 和正式流程一致，不會各走各路。

---

## 5. 實作步驟

### Phase 0：考題和骨架

- [ ] 複製 corpus，檢查私隱
- [ ] 寫 40 條可回答的考題
- [ ] `metrics.py` 和 unit test
- [ ] 檢查考題的 test：id 不重複、`source` 存在、每句 `evidence` 至少出現在一個 chunk 裡
  - 最後一項可以捉到「引用剛好被 chunk 邊界切開」

**完成條件**：test 通過，不需要任何 API key。

### Phase 1：檢索 baseline

- [ ] `index.py`：建立隔離的 Chroma，只需建一次
- [ ] `run_retrieval.py`：跑以下設定
- [ ] Query embedding 存進 cache，所有設定用同一份向量

| 設定 | 取回 → 最後 | 回答的問題 |
|---|---|---|
| A. Dense | 4 → 4 | 最簡單的做法有多好？ |
| B. BM25 | 4 → 4 | BM25 單獨有多好？ |
| C. Hybrid 0.6 / 0.4 | 4 → 4 | Hybrid 有沒有贏 A？ |
| **D. C + rerank（現況）** | 4 → 4 | 現在的分數 |
| E. Hybrid + rerank | 8 → 4 | 多取候選有沒有用？ |
| F. Dense + rerank | 8 → 4 | 還需要 BM25 嗎？ |

**完成條件**：有 dev 的結果表，C 和 D 的 hit@4 相同（驗證 §1.2，也順便驗證 runner 沒寫錯）。

### Phase 2：修正 BM25，再比較

- [ ] `BM25IndexProvider` 加 `preprocess_func` 參數，預設維持現狀
- [ ] 實作 CJK bigram 分詞：中文切兩字一組，英文、數字、識別碼保留整個字
- [ ] 0 分的 BM25 結果不參與合併
- [ ] 加設定 G：E + 上述兩項修正
- [ ] 用 dev 選出設定，再跑一次 held-out 確認
- [ ] 選中的設定同時套用到 LOOKUP 和 MULTI_HOP，並補 regression test

採用條件：

- dev 的 hit@4 高於現況 D
- 逐條比較，修好的多過弄壞的，而且每條弄壞的都看過原因
- `exact` 類沒有變差
- held-out 沒有比 D 差

如果 F 和 G 一樣好，就選 F：少一個元件。

### Phase 3：答案品質

- [ ] 加 10 條 `unanswerable`
- [ ] 直接跑 `LookupRagGraphFactory.build()`，用 `InMemorySaver`，每條考題用新的 `thread_id`
- [ ] **換走 web search**，兩個入口都要換，否則結果每天不同：
  - `web_searcher` node 呼叫的 `tavily_web_search`
  - 傳入 `build(tools=...)` 的 tool，名稱要保持 `tavily_web_search_tool`，因為 prompt 指明這個名
- [ ] 記錄每條實際用的模型。由 fallback model 回答的要標出來，不混入主模型的分數
- [ ] 每條跑 3 次

| 指標 | 評分方式 |
|---|---|
| 事實正確 | 程式檢查 `must_include` |
| 有根據：沒有加入文件以外的內容 | LLM judge |
| `unanswerable` 有轉去 web search，而且沒有編造 | 前者用程式，後者用 LLM judge |
| 每條 token 和 latency | 程式記錄 |

> 現在的 `QA_PROMPT` 要求資料不足時搜尋網絡，**不是**拒答。所以正確行為是「有觸發搜尋」。

LLM judge 使用前，先人手標 20 個答案，和 judge 比較。一致率低於 90% 就先改評分標準。

### Phase 4：Router

- [ ] `router.jsonl`：6 類各 20 條，共 120 條，每類至少 4 條是容易混淆的
- [ ] test：考題不可和 `ROUTE_EXAMPLES` 重複，否則等於洩漏答案
- [ ] 報告整體準確率、每類 recall、confusion matrix，以及每層（rule / embedding / LLM）處理了多少、錯了多少
- [ ] 用 dev 檢查 `CONFIDENCE_THRESHOLD = 0.70` 是否合適

### Phase 5：CI 和展示

- [ ] CI 跑 `tests/evals`。現有 `testpaths` 已包括，不用新 job
- [ ] 需要 API 的 eval 只在本機手動跑：現在的 CI 刻意不用任何 secret，維持這個設計
- [ ] README 最前面放結果表、一個失敗例子和重跑指令

---

## 6. 怎樣報告結果

每次輸出一份 summary，記錄：

- git commit、日期、考題檔的 hash
- embedding model、LLM、檢索設定
- hit@4、MRR@4，分整體和每個 `type`
- 和 baseline 相比，修好和弄壞了哪幾條

看數字時要小心：

- 40 條答對 32 條，95% Wilson 區間是 **65%–90%**。相差一兩條不算進步。
- 每個 `type` 只有 8–12 條，只能用來找方向，不能下結論。
- 改了考題或 corpus，新舊分數就不能比較，要重跑 baseline。
- Held-out 只在 Phase 2 選好設定後跑。根據它改了設計，就要補新題。

---

## 7. 指令

以下指令在實作之後才存在：

```powershell
uv run python -m evals.index
uv run python -m evals.run_retrieval --split dev
uv run python -m evals.run_retrieval --split held_out --config G
uv run python -m pytest -q tests/evals
```

---

## 8. 風險和待確認

| 項目 | 處理 |
|---|---|
| Embedding 一千多個 chunk 的費用和 rate limit 未查證 | 先用 3 篇試跑，再建完整 index |
| Repo 將來公開，corpus 也會公開 | Phase 0 先檢查私隱 |
| 前端正在另一個 branch 開發 | Phase 0–1 只新增檔案；Phase 2 才改 `app/` |
| 考題和筆記都由同一人寫 | README 註明；上線後把真實答錯的問題加進來 |

不做：

- 線上監控、A/B test
- GLOBAL、METADATA、MULTI_HOP 的答案評分
- 為 eval 建立網頁介面
