# routing/ 模組流程（二）：各 branch 怎麼回答

> 查證日期：2026-12-17（對照 commit `fe13f99` 的程式碼，Python 3.12.13）。以閱讀 code 為準，未實際執行流程。

**結論：** 選 branch 等於選**資料來源**：LOOKUP、MULTI_HOP 查 Chroma，GLOBAL、METADATA 查 Postgres，NO_RETRIEVAL、META 不查任何資料。

LOOKUP 見 [agent-flow](agent-flow-20261217.md) 的內層 graph。

---

## 總覽

```mermaid
flowchart LR
    Route["route"] --> H["MULTI_HOP"]
    Route --> G["GLOBAL"]
    Route --> M["METADATA"]
    Route --> N["NO_RETRIEVAL"]
    Route --> T["META"]
    H -->|"多次檢索"| C[("Chroma")]
    G -->|"documents.summary"| PG[("Postgres")]
    M -->|"白名單 SQL"| PG
    N -->|"直接回答"| L["llm/"]
    T -->|"固定模板"| F["不呼叫 LLM"]
```

- MULTI_HOP、GLOBAL、METADATA 都必須先呼叫 `enforce_knowledge_base_id()`，不信任 router 給的 `filters`，見 [common.py](../../app/routing/branches/common.py)。
- MULTI_HOP、GLOBAL、METADATA 也會用到 LLM，圖中省略，見下面各節。

## MULTI_HOP：拆題 → 檢索 → 統整

```mermaid
flowchart TD
    Q["問題"] --> D["LLM 拆出 sub-query"]
    D -->|"有新的 sub-query"| R["並行檢索<br/>hybrid + rerank"]
    R -->|"護欄內，帶著結果再拆"| D
    D -->|"沒有新的 sub-query"| S["LLM 統整答案"]
    R -->|"碰到護欄"| S
```

- 護欄：最多 4 輪、用量上限 20,000 單位、總時間 30 秒、重複的 sub-query 不再檢索。
- 碰到護欄是「停下來但保留成果」，用已有的結果回答；完全沒有結果時回覆固定訊息。
- 程式碼：[multi_hop.py](../../app/routing/branches/multi_hop.py)。

## GLOBAL：對文件摘要做 map-reduce

```mermaid
flowchart TD
    PG[("Postgres<br/>documents.summary")] -->|"最多 200 份"| C{"超過 8 份？"}
    C -->|"是"| Map["每 8 份一批<br/>並行 MAP 濃縮"]
    Map --> C
    C -->|"否"| Ans["1 次 ANSWER"]
```

- 例如 50 份摘要：7 次 MAP，再 1 次 ANSWER。
- 讀的是 ingestion 預先產生的摘要，不是原文；沒有摘要的文件會被略過。
- 同一輪超過一半的 batch 失敗就會丟例外；少於這個比例則繼續，並在答案附註。
- 程式碼：[global_summary.py](../../app/routing/branches/global_summary.py)。

## METADATA：LLM 選查詢，不寫 SQL

```mermaid
flowchart TD
    Q["問題"] --> X["LLM 抽取<br/>查詢類型 + 參數"]
    X --> V{"參數合法？"}
    V -->|"是"| SQL["白名單 SQL<br/>綁定參數"]
    V -->|"否"| Msg["回覆說明訊息"]
    SQL --> PG[("Postgres")]
    PG --> F["用模板排版結果"]
```

- LLM 只能從 `BY_DATE_RANGE`、`BY_DOCUMENT_TYPE`、`BY_VERSION` 選一種，SQL 文字是固定常數，避免 SQL injection。
- 租戶的三個 ID 只來自 state，不來自 LLM。
- 程式碼：[metadata.py](../../app/routing/branches/metadata.py)。

## NO_RETRIEVAL 與 META

- NO_RETRIEVAL：常識題，1 次 LLM 呼叫，不附來源。見 [no_retrieval.py](../../app/routing/branches/no_retrieval.py)。
- META：問系統本身，依問題語言回覆中文或英文模板。見 [meta.py](../../app/routing/branches/meta.py)。
