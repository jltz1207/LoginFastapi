# 決定 Route：cascade 與 fallback chain

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。rule 層的例句是實際執行 `RuleRouter` 的結果；embedding 與 LLM 層依閱讀 code 整理。

**觸發：** `route` 節點，輸入是 [改寫追問：`resolve` 節點](resolve-question-20261218.md) 產生的完整問句
**結論：** 由便宜到貴依序試 rule → embedding → LLM，任一層 `accepted` 就停。任何失敗最後都落到 LOOKUP，不會拒答。

## 正常路線：CascadeRouter

```mermaid
flowchart TD
    Q["完整問句"] --> R{"1. RuleRouter：regex"}
    R -->|"「你是誰？」"| META["META"]
    R -->|"「2026年1月上傳了哪些文件？」"| MD["METADATA"]
    R -->|"「2026年1月的營收是多少？」沒命中"| E{"2. EmbeddingRouter：和 36 句例句比相似度"}
    E -->|"最高分達 0.70"| Near["最相近例句的 Route"]
    E -->|"低於 0.70"| L{"3. LLMRouter"}
    L -->|"成功"| Pick["LLM 選的 Route"]
    L -->|"丟例外"| Def["LOOKUP"]
```

- 實測：「Who wrote the Declaration of Independence?」沒命中，因為英文規則要求句中提到 document、file 這類字；「who uploaded this document?」則命中 METADATA。
- 6 個 Route、每個 6 句例句，見 [embedding.py](../../../app/routing/router/embedding.py)。
- LLM 層成功時一律採用；它的 `confidence` 是 embedding 分數，只供觀測（[cascade.py:45](../../../app/routing/router/cascade.py:45)）。

## 故障路線：FallbackChainRouter

只有 rule 或 embedding 層**丟例外**（例如 embedding API 逾時）才走這條，順序相反。

```mermaid
flowchart TD
    X["cascade 丟例外"] --> L{"1. LLMRouter"}
    L -->|"成功"| A["採用"]
    L -->|"丟例外"| E{"2. EmbeddingRouter"}
    E -->|"達 0.70"| A
    E -->|"低於 0.70"| D["LOOKUP"]
    E -->|"丟例外"| R{"3. RuleRouter"}
    R -->|"命中"| A
    R -->|"沒命中"| D
```

- 「信心不足」由 cascade 往下一層處理；「呼叫失敗」才進 fallback chain。
- 每次降級寫進 `trace`，由 `respond` 記到 log，不給使用者看。
- Router 是 process 共用的 singleton，例句向量只算一次（[defaults.py](../../../app/routing/router/defaults.py)）。
