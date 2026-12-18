# LLM 呼叫與 fallback

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** `agent/`、`routing/`、`ingestion/` 的每一次 LLM 呼叫
**結論：** 都透過 `LLMFactory.get_model()`；主模型失敗會自動改用備援，呼叫端不用處理。

```mermaid
flowchart TD
    Inv["ainvoke()"] --> P{"主模型：Gemini，逾時 15 秒，重試 1 次"}
    P -->|"成功"| Ok["回傳"]
    P -->|"例外"| F1{"fallback 1：DeepSeek，逾時 60 秒"}
    F1 -->|"成功"| Ok
    F1 -->|"例外"| F2{"fallback 2：和 fallback 1 相同"}
    F2 -->|"成功"| Ok
    F2 -->|"例外"| Err["丟出例外"]
```

- 模型和逾時是 `config.py` 的預設值，可用環境變數覆蓋。
- **Bug**：fallback 2 讀的是 `FALLBACK_LLM_*` 而不是 `FALLBACK_LLM_*_2`，所以 `_2` 的設定無效（[factory.py:54](../../../app/llm/factory.py:54)）。
- 模型依「綁了哪些 tools」cache 在 process 裡，改設定要重啟。
- 例外：舊的 `/knowledgeBases/query` 不經過這裡，見 [舊的查詢 API：`POST /knowledgeBases/query`](../chat/legacy-query-20261218.md)。
