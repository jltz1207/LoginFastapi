# agent/ 模組流程：一輪對話的指揮者

> 查證日期：2026-12-17（對照 commit `fe13f99` 的程式碼，Python 3.12.13）。以閱讀 code 為準，未實際執行流程。

**結論：** `agent/` 有兩層 graph。外層（ROUTED）決定走哪個 branch，內層（LOOKUP）負責「檢索 → 評分 → 生成」，並在資料不夠時上網搜尋。

---

## 外層：`RoutedGraphFactory`（`GRAPH_STRATEGY=4`，預設）

```mermaid
flowchart TD
    S(["START"]) --> Resolve["resolve<br/>追問改寫成完整問句"]
    Resolve --> Route["route<br/>分類成 6 種 Route"]
    Route -->|"LOOKUP（預設）"| L["lookup subgraph"]
    Route -->|"GLOBAL"| G["global"]
    Route -->|"METADATA"| M["metadata"]
    Route -->|"MULTI_HOP"| H["multi_hop"]
    Route -->|"NO_RETRIEVAL"| N["no_retrieval"]
    Route -->|"META"| T["meta"]
    L --> R["respond<br/>統一寫入 answer 和 chat_history"]
    G --> R
    M --> R
    H --> R
    N --> R
    T --> R
    R --> E(["END"])
```

- `resolve`：沒有對話歷史就不呼叫 LLM；改寫失敗就用原始問題。
- `route`：怎麼分類見 [routing-flow](routing-flow-20261217.md)，各 branch 怎麼回答見 [routing-branches-flow](routing-branches-flow-20261217.md)。
- `respond`：所有 branch 的共用出口，API 不需要知道各 branch 把答案放在哪裡。
- 程式碼：[routed_rag.py](../../app/agent/graphs/routed_rag.py)。

## 內層：`LookupRagGraphFactory`（LOOKUP branch）

```mermaid
flowchart TD
    S(["START"]) --> Ret["retrieve_docs<br/>hybrid 檢索 + rerank"]
    Ret --> Grade["grade_docs<br/>LLM 評分"]
    Grade -->|"grade 大於 5，或已搜尋 2 次"| Gen["generate"]
    Grade -->|"其他"| Rew["rewrite_question<br/>loop_count + 1"]
    Rew --> Web["web_searcher<br/>Tavily"]
    Web --> Grade
    Gen -->|"沒有 tool call"| E(["END"])
    Gen -->|"有 tool call，預算內"| Tools["tools"]
    Tools --> Gen
    Gen -->|"有 tool call，超出預算"| Fin["finalize<br/>不綁 tool，強制收尾"]
    Fin --> E
```

- 有**兩個迴圈**，各有上限：
  - 評分迴圈：最多上網搜尋 2 次（`loop_count`）。
  - Tool 迴圈：上限是 `MAX_TOOL_CALLS=3` 和 `MAX_TOKENS=20000`。
- `web_searcher` 的結果會**取代** `documents`，不是附加在後面。
- `finalize` 會先替未執行的 tool call 補上 `ToolMessage`。否則不完整的訊息會存進 checkpoint，下一輪就會被 LLM provider 拒絕。
- 程式碼：[lookup_rag.py](../../app/agent/graphs/lookup_rag.py)、[conditional.py](../../app/agent/edges/conditional.py)、[finalizer.py](../../app/agent/nodes/finalizer.py)。

## 狀態存在哪裡

- Checkpointer 只掛在外層 graph，LOOKUP subgraph 繼承同一份。
- `thread_id = "{user_id}::{knowledge_base_id}"`，所以同一個使用者在同一個 KB 只有一條對話。
- 跨輪累積的只有 `chat_history`，其他欄位每輪重新開始，見 [state.py](../../app/agent/state.py)。
