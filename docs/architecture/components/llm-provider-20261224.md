# 元件：LLM provider

> 查證日期：2026-12-24（commit `24b2b91`，Python 3.12.13）。provider 建立、fallback 數量、cache 用假 API key 實測，沒有呼叫真的 LLM；其他依閱讀 code 整理。

**職責：** 把「用哪家的模型、逾時、備援」藏起來，呼叫端只拿到一個可以 `ainvoke()` 的模型。
**入口：** `LLMFactory.get_model(tools=None)`（[factory.py:25](../../../app/llm/factory.py:25)）
**結論：** 換模型只要改環境變數並重啟；第二個備援沒有設定 key 時會自動略過。

## 內部結構

```mermaid
flowchart TD
    Call["get_model(tools)"] --> C{"這組 tool 名稱建立過嗎？"}
    C -->|"有"| Out["回傳 cache 的模型"]
    C -->|"沒有"| Base["_get_base_models()：建立一次後重用"]
    Base --> P["主模型：LLM_*"]
    Base --> F1["fallback 1：FALLBACK_LLM_*"]
    Base --> K{"FALLBACK_LLM_API_KEY_2 有值，或 provider 是 OLLAMA？"}
    K -->|"是"| F2["fallback 2：FALLBACK_LLM_*_2"]
    K -->|"否"| Skip["略過，log llm.second_fallback_disabled"]
    P --> Bind["有 tools 就每個模型都 bind_tools()"]
    F1 --> Bind
    F2 --> Bind
    Bind --> W["with_fallbacks()，存進 cache"]
    W --> Out
```

- cache key 只看 tool 的名稱：同名但內容不同的 tool 會拿到舊的模型（[factory.py:26](../../../app/llm/factory.py:26)）。
- 模型在 process 裡建立一次，改設定要重啟。

## 可以換什麼

| `*_PROVIDER_TYPE` | 建立的 class | 注意 |
|---|---|---|
| `GEMINI`（主模型預設） | `ChatGoogleGenerativeAI` | |
| `DEEPSEEK`（備援預設） | `ChatDeepSeek` | |
| `OPENAI` | `ChatOpenAI` | |
| `GROQ` | `ChatGroq` | 固定 `streaming=True` |
| `OLLAMA` | `ChatOllama` | 不用 key；固定 `temperature=0.0`；不吃 `MAX_RETRIES` 設定 |

- 大小寫都可以；其他值會丟 `ValueError: Unsupported LLM provider type`。
- 預設值：主模型 `gemini-3.5-flash`，逾時 15 秒；備援 `deepseek-v4-flash`，逾時 60 秒；都重試 1 次（[config.py:28](../../../app/core/config.py:28)）。

## 誰在用

- `agent/`：LOOKUP 的回答、評分、改寫節點。只有 LOOKUP graph 會綁 tools（[lookup_rag.py:28](../../../app/agent/graphs/lookup_rag.py:28)）。
- `routing/`：改寫追問、LLM router，以及 GLOBAL、METADATA、MULTI_HOP、NO_RETRIEVAL。
- `ingestion/`：產生文件摘要。
- 繞過入口：舊的 `/knowledgeBases/query` 直接建立 `ChatGoogleGenerativeAI`，沒有備援（[pipelines.py:21](../../../app/rag/pipelines.py:21)）。

## 要換掉或改設定時

- **換模型或 provider**：改 `LLM_*` 後重啟。舊的查詢 API 不受影響，因為模型寫死在 code 裡。
- **新增 provider**：在 `create_model()` 加一個分支（[factory.py:78](../../../app/llm/factory.py:78)）。模型要支援 `bind_tools()` 和 `with_structured_output()`，LOOKUP 和 router 會用到。
- **fallback 1 不能省略**：code 一定會建立它；大部分 provider 沒有 key 就無法建立，連主模型也會一起失敗。

## 延伸閱讀

- [LLM 呼叫與 fallback](../shared/llm-fallback-20261218.md)：執行時的失敗順序。該篇寫的 fallback 2 bug 已在 commit `519f2ff` 修正，以本篇為準。
