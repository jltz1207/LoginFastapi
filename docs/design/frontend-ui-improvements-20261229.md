---
status: finished
---

# 前端 UI 改進計劃

| | |
|---|---|
| Author | `LAPTOP-I592N3QF\user` |
| Created | 2026-12-28 |
| Branches | `master`<br>`feature/ui-plan-phase-3-5e6cf8` |
| Base commit | `6287d2e` |
| Sessions | `d9042211-6abd-4616-a10a-fe8bade26e75`<br>`9a069412-0d39-4d9b-97f0-b9e5e11c8517`<br>`e2557e65-b072-43f8-bafd-22ad46f5040c` |

> 查證日期：2026-12-28。「現況」來自讀 `master@6287d2e` 的程式碼。六項都已實作並在 test mode 實測；第 1、2、5 項另由使用者接真 backend 測過。

## Context

[Phase 1 前端 MVP](./frontend-and-aws-deployment-20261220.md) 的功能和深色主題已完成。這份計劃補上六項 UI 改進，前四項都在 chat 頁。

| # | 項目 | 主要檔案 | 要改後端 |
|---|---|---|---|
| 1 | 顯示答案來源 | `ChatPanel.tsx`、`chats.py` | **要** |
| 2 | 顯示處理步驟 | `ChatPanel.tsx` | 不用 |
| 3 | 改善回答內容 | `ChatPanel.tsx`、`index.css` | 不用 |
| 4 | 改善 chat 操作 | `ChatPanel.tsx` | 不用 |
| 5 | 改善文件上傳 | `DocumentsPanel.tsx` | 不用 |
| 6 | 統一細節 | `components/ui.tsx`、各頁 | 不用 |

**建議順序**：2 → 3 → 4（只改前端，差別最明顯）→ 1（要改後端）→ 5 → 6。

---

## 1. 顯示答案來源

**現況**
- `GET /chats/messages` 會回傳 `sources`，但畫面沒有顯示。
- `sources` 是 `_format_sources()`（已由 [`chatSources.py`](../../app/services/chatSources.py) 取代） 組成的一個字串，例如 `Document 1: <chunk 全文>`。檢索到的 chunk 沒有檔名；只有 METADATA 的來源有。
- 字串不能可靠地切開：chunk 內容可以有換行，也可能剛好出現 `Document 2:`。
- SSE 沒有來源事件，要等回答結束、重新讀歷史才拿得到。

**後端**
- [x] `sources` 改存 list，每筆包含 `number`、`document_id`、`filename`、`content`、`url`，沒有的欄位給 `null`。DB 欄位已經是 JSON，預計不用 migration。
- [x] 補上檔名。各種來源現在有的資料不同：

  | 來源 | 現在有什麼 |
  |---|---|
  | 檢索 chunk | `metadata.document_id`，要用它查 `documents` 表拿檔名 |
  | GLOBAL 摘要 | `source` 是檔名，另有 `metadata.document_id` |
  | 網頁搜尋 | `source` 是 URL，標題在 `content` 第一行 |
  | METADATA | SQL row 的 `filename` 和 `id` |

- [x] 查檔名時要限制在使用者自己的 tenant / user / KB。
- [x] 更新 `tests/api/test_chat_stream.py`：現有 test 檢查的是字串格式。

**前端**
- [x] 回答下方顯示來源 chip（檔名或網站），點開看 chunk 內容；網頁來源附連結，只接受 `http` / `https`。
- [x] 舊訊息的 `sources` 仍是字串：放在一個可展開的純文字區塊，不要解析。
- [x] 更新 `api/types.ts` 和 `dev/mockApi.ts`（mock 現在固定回 `null`）。

> 文案用「Sources」，不要寫成「引用」：這些是交給 LLM 的資料，不代表答案真的用到每一筆。

**實作結果**（2026-12-29）
- 後端在 `app/services/chatSources.py`，不用 migration。讀檔名失敗時，回答照樣儲存，只是 `filename` 為 `null`。
- MULTI_HOP 的多個 hop 可能找到同一個 chunk，依 `chunk_id` 只留一筆。
- 前端在 `components/Sources.tsx`：同一份文件的 chunk 合併成一個 chip；超過 6 個時先收合；METADATA 沒有內容，只顯示檔名。
- 來源在回答結束、重新讀歷史後才出現，SSE 沒有新增事件。
- 已知限制：LLM 在 `generate` 裡自己呼叫網頁搜尋 tool 的結果，不會列為來源（原本就是這樣）。
- 後端有 unit test；前端在 test mode 測過四種來源、舊訊息和 `javascript:` 網址。
- [x] 接真 backend 測一次（2026-12-29，由使用者測試）。

**完成條件**：檢索、網頁、GLOBAL、METADATA 四種來源都能正確顯示；舊訊息不會壞。

## 2. 顯示處理步驟

**現況**
- 只有一行狀態文字，新的會蓋掉舊的。
- 2026-12-20 實測：`Writing the answer…` 出現後約 **42 秒**才有第一個 token，畫面看起來像當機。

```mermaid
flowchart LR
    A["✓ Understanding the question"] --> B["✓ Searching documents"]
    B --> C["✓ Checking relevance"]
    C --> D["● Writing the answer… 42s"]
```

- [x] 保留這一輪收到的所有 `status` 事件，畫成 timeline：完成的打勾，進行中的顯示動畫。
- [x] 進行中的步驟顯示已等待秒數。後端只送「開始」事件，所以時間由前端計算。
- [x] 同一個 node 可能重複出現（grade → rewrite → web search → grade），要列成新的一步，不能用 node 名稱當 React key。
- [x] 第一個 token 到達後，把 timeline 收合成一行，可再展開。
- [x] `route` 改用易懂的文字顯示，不直接顯示代碼。

> 這項只改善等待的感受，沒有縮短 42 秒。慢的原因要另外查。

**實作結果**（2026-12-28）
- Timeline 在 `components/StepTimeline.tsx`，步驟和文字在 `pages/chatSteps.ts`。
- 回答完成後，最近一則回答仍保留收合的 timeline；重新整理後消失，因為後端沒有儲存步驟。
- Test mode 測過：重複步驟、`error`、第一個 token 前後按 Stop。
- [x] 接真 backend 測一次（2026-12-29，由使用者測試）。

**完成條件**：等待期間畫面持續有變化；Stop 和 `error` 之後，沒有步驟停在「進行中」。

## 3. 改善回答內容

**現況**：`react-markdown` 沒有裝 plugin，所以 GFM table 不會被解析；code block 沒有 highlighting。

- [x] 加 `remark-gfm`，支援 table、task list；寬的 table 在自己的區塊內橫向捲動。
- [x] Code highlighting，並顯示語言名稱。選套件前先比較 bundle 大小，只載入常用語言。
- [x] 複製按鈕：每個 code block 一個，整則回答一個（複製原始 Markdown）。
- [x] 回答裡的連結在新分頁開啟。
- [x] 不要開啟 raw HTML（`rehype-raw`）：回答可能包含文件或網頁的內容，有 XSS 風險。

**實作結果**（2026-12-28，只在 test mode 測過，沒有接真 backend）
- Markdown 設定集中在 `components/Answer.tsx`，歷史訊息和串流中的回答共用。
- Highlighting 用 `lowlight`，註冊 16 種語言，拆成獨立 chunk，出現第一個 code block 時才載入。比較時各套件的 JS 大小（用 Vite 分開 build，`lowlight`、`highlight.js`、`shiki` 載入同樣的 16 種語言，其餘用套件預設）：

  | 套件 | raw | gzip |
  |---|---|---|
  | `prism-react-renderer` | 84.9 kB | 25.8 kB |
  | `highlight.js` core | 83.7 kB | 27.5 kB |
  | **`lowlight`** | 85.8 kB | 29.5 kB |
  | `rehype-highlight` | 169.8 kB | 49.3 kB |
  | `shiki`（JS engine） | 1,066.9 kB | 171.6 kB |

  `highlight.js` 只小 2 kB，但輸出 HTML 字串，要用 `dangerouslySetInnerHTML`；`lowlight` 輸出節點樹，不用。
- 主 bundle 從 gzip 135.7 kB 增加到 150.5 kB，主要來自 `remark-gfm`。

**完成條件**：含 table、code、list 的回答在串流途中和完成後都正常；375px 寬沒有橫向溢出。

## 4. 改善 chat 操作

**現況**
- 每收到一個 token 就 `scrollIntoView`，使用者往上看舊訊息時會被拉回底部。
- 輸入框固定兩行；空的對話只有一句提示。

- [x] 只有使用者已在底部附近時才自動捲動；離開底部時顯示「Jump to latest」按鈕。
- [x] 送出新問題時一定捲到底部。
- [x] 輸入框隨內容長高，超過上限後在框內捲動。
- [x] 空的對話顯示 3–4 個建議問題，點了填入輸入框。先用固定文字，不呼叫 LLM。
- [x] KB 沒有 `INDEXED` 文件時，提示先上傳文件。
- [x] 失敗的回答加 Retry 按鈕。後端會保留失敗那一輪的問題，所以重試後歷史會有兩個相同的問題；實作前先決定是否接受。

**實作結果**（2026-12-29，只在 test mode 測過）
- 自動捲動在 `pages/useStickToBottom.ts`。只要往上捲就停止跟隨，不論距離；捲回底部附近才恢復。
- 決定：接受 Retry 後歷史有兩個相同的問題。要避免就得改後端，不在這項範圍內。
- 修正既有 bug：後端會儲存失敗那一輪的問題，所以失敗後同一個問題會顯示兩次。現在該輪還在畫面上時，會隱藏它已儲存的訊息。
- KB 沒有 `INDEXED` 文件時不顯示建議問題，只顯示提示，但仍可發問。
- 中文輸入法用模擬的鍵盤事件測過，還沒用真的輸入法測。

**完成條件**：串流途中往上捲，位置不會跳動；中文輸入法按 Enter 選字時不會送出。

## 5. 改善文件上傳

**現況**：一次只能選一個檔案，沒有拖放。

- [x] 文件區支援拖放，拖入時顯示明顯的放置區。
- [x] 支援一次選多個檔案。後端每個 request 只收一個檔案，所以前端逐一上傳。
- [x] 每個檔案各自檢查副檔名和 10 MB 上限；一個失敗不影響其他檔案，並顯示是哪個檔案、什麼原因。
- [x] 保留鍵盤可操作的 Upload 按鈕，不能只靠拖放。

**實作結果**（2026-12-29）
- 上傳佇列在 `pages/useUploadQueue.ts`，拖放在 `pages/useFileDrop.ts`。
- 上傳途中可以再加檔案；離開頁面後，佇列會繼續上傳。登入失效（401）時停止其餘檔案。
- 檔案拖到頁面任何位置都會顯示放置區，但只有放在文件區才上傳；放在其他位置會被忽略，不會讓瀏覽器開啟檔案而離開頁面。
- 拖放用模擬的 drag event 在 test mode 測過，還沒用滑鼠從檔案總管實際拖過。
- [x] 接真 backend 測一次（2026-12-29，由使用者測試）。

**完成條件**：一次拖入 3 個檔案，其中 1 個類型不支援：另外 2 個到達 `INDEXED`，錯誤訊息指出是哪個檔案。

## 6. 統一細節

**現況**：刪除 KB 和刪除文件都用瀏覽器的 `confirm()`；載入中只有文字。

- [x] 用 dialog 取代兩處 `confirm()`：說明會刪除什麼，刪除期間停用按鈕，失敗時在 dialog 內顯示錯誤。
- [x] 用 toast 顯示建立、刪除、儲存成功。錯誤仍留在相關的位置，不要只用 toast。
- [x] KB 列表、文件列表、chat 歷史用 skeleton 取代「Loading…」。
- [x] 加上短的過場動畫，並遵守 `prefers-reduced-motion`。

**實作結果**（2026-12-29，只在 test mode 測過）
- 決定採用 shadcn/ui（`new-york-v4`）的 alert-dialog、sonner、skeleton，放在 `components/shadcn/`。
- 原始碼是手動複製，沒有用 CLI：專案的 `accent`（橘色）和 `muted`（文字色）與 shadcn 同名但意思不同，直接安裝會改壞配色。新增 `radix-ui`、`sonner`、`tw-animate-css`；不裝 `lucide-react`、`next-themes`、`cn`。
- 兩處刪除共用 `components/DeleteButton.tsx`。刪除成功後原按鈕已消失，所以 focus 移到該列表的標題。
- 刪除期間不能用 Esc 或 Cancel 關閉 dialog。
- 主 bundle 從 gzip 153.8 kB 增加到 183.4 kB（raw 596 kB，超過 Vite 的 500 kB 提示）。
- Reduced motion 是把規則強制套用來測，沒有切換作業系統設定。

**完成條件**：程式碼沒有 `confirm(`；dialog 可用鍵盤操作（focus 留在 dialog 內、Esc 關閉、關閉後 focus 回到原按鈕）。

---

## 未決定

- **是否安裝 UI skill**：候選是 Anthropic 的 [`frontend-design`](https://github.com/anthropics/skills/tree/main/skills/frontend-design) 和 shadcn/ui 的 [`shadcn`](https://github.com/shadcn-ui/ui/tree/main/skills/shadcn)。內容還沒讀過，安裝前要先看。

## 不在範圍內

- 縮短第一個 token 的等待時間，以及 SSE keep-alive（見 [AWS 計劃](./frontend-and-aws-deployment-20261220.md) 的 Phase 2）。
- 一個 KB 多條對話、淺色主題。

## 每項完成後的驗證

- `npm run build` 和 `npm run lint` 通過。
- 在 test mode 測正常和錯誤情況；第 1、2、5 項另外接真 backend 測一次。
- 檢查 375px 和桌面寬度，以及鍵盤操作。
