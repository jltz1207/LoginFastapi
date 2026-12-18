# routing/ 模組流程（一）：怎麼決定 Route

> 查證日期：2026-12-17（對照 commit `fe13f99` 的程式碼，Python 3.12.13）。以閱讀 code 為準，未實際執行流程；只有 rule 層的例句是實際執行 `RuleRouter` 的結果。

**結論：** 由便宜到貴依序嘗試 rule → embedding → LLM，任何一層 `accepted=True` 就停止。所有失敗最後都落到 LOOKUP，不會拒答。

---

## 正常路線：`CascadeRouter`

```mermaid
flowchart TD
    Q["resolved_query<br/>完整問句"] --> Rule{"1. RuleRouter<br/>regex"}
    Rule -->|"「你能做什麼？」"| Meta["META"]
    Rule -->|"「這份文件的作者是誰？」"| Md["METADATA"]
    Rule -->|"沒命中，例如<br/>「退款政策的期限是幾天？」"| Emb{"2. EmbeddingRouter<br/>和各 Route 例句比相似度"}
    Emb -->|"最高分達 0.70"| Near["最相近例句的 Route"]
    Emb -->|"低於 0.70"| LLM{"3. LLMRouter<br/>structured output"}
    LLM -->|"成功，一律採用"| Pick["LLM 選的 Route"]
    LLM -->|"丟例外"| Def["LOOKUP"]
```

- Rule 層只處理 META 和 METADATA 兩類，不呼叫外部 API。
- 日期或「版本」必須和文件一起出現才算 METADATA，所以「新版本的退款政策有什麼改變？」不會命中，會往下一層走。
- LLM 層的 `confidence` 是 embedding 分數，只供觀測，不會用來否決 LLM 的決定。
- 程式碼：[cascade.py](../../app/routing/router/cascade.py)、[rule.py](../../app/routing/router/rule.py)、[embedding.py](../../app/routing/router/embedding.py)、[llm.py](../../app/routing/router/llm.py)。

## 故障路線：`FallbackChainRouter`

只有 rule 或 embedding 層**丟例外**（例如 embedding API 逾時）才會走這條，順序和 cascade 相反。

```mermaid
flowchart TD
    X["CascadeRouter 丟例外"] --> L{"1. LLMRouter"}
    L -->|"成功"| A["採用"]
    L -->|"丟例外"| E{"2. EmbeddingRouter"}
    E -->|"達 0.70"| A
    E -->|"低於 0.70"| D["LOOKUP"]
    E -->|"丟例外"| R{"3. RuleRouter"}
    R -->|"命中"| A
    R -->|"沒命中或丟例外"| D
```

- 「信心不足」和「呼叫失敗」是兩件事：前者由 cascade 往下一層處理，後者才進 fallback chain。
- 每次降級都會記錄在 `trace`，只寫進 log，不給使用者看。
- Router 是整個 process 共用的 singleton，例句的向量不用每個 request 重算，見 [defaults.py](../../app/routing/router/defaults.py)。
- 程式碼：[fallback_chain.py](../../app/routing/router/fallback_chain.py)。

## 延伸閱讀

- [Router 架構](../route/architecture/router-architecture-20261010.md)
- [各 branch 怎麼回答](routing-branches-flow-20261217.md)
