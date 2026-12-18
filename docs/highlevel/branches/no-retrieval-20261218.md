# NO_RETRIEVAL：常識題

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** Route 是 NO_RETRIEVAL，例如「什麼是機器學習？」
**結論：** 不查知識庫，1 次 LLM 呼叫直接回答，不附來源。

```mermaid
flowchart LR
    Q["什麼是機器學習？"] --> L["LLM：NO_RETRIEVAL_PROMPT，帶 FINAL_ANSWER_TAG"]
    L --> A["answer，documents 為空"]
```

- 不碰任何資料，所以不需要 `enforce_knowledge_base_id()`（[no_retrieval.py](../../../app/routing/branches/no_retrieval.py)）。
- 和 LOOKUP 的分界：要不要「這個知識庫裡的具體事實」。分錯成 NO_RETRIEVAL 時，使用者會拿到沒有根據文件的答案。
