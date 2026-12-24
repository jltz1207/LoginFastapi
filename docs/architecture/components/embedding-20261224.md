# 元件：Embedding

> 查證日期：2026-12-24（commit `24b2b91`，Python 3.12.13）。各 provider 選項用假 API key 實測，沒有呼叫真的 embedding API；其他依閱讀 code 整理。

**職責：** 把文字轉成向量，給 vector store 和 embedding router 共用。
**入口：** `EmbeddingFactory.get_embedding_function()`（[embedding_factory.py:11](../../../app/rag/embeddings/embedding_factory.py:11)）
**結論：** 目前實際能用的只有 Gemini；換 model 一定要同時改 `EMBEDDING_VERSION`，並重新處理文件。

## 內部結構

```mermaid
flowchart TD
    VS["Collection_manager：寫入 chunk、查詢"] --> F["EmbeddingFactory"]
    ER["Embedding router：問題與範例句比對"] --> F
    F --> M{"EMBEDDING_MODEL 有值？"}
    M -->|"空字串"| N["回傳 None"]
    M -->|"gemini-embedding-001"| P{"EMBEDDING_PROVIDE_TYPE"}
    P -->|"GEMINI"| G["GoogleGenerativeAIEmbeddings，用 GEMINI_API_KEY"]
    P -->|"local"| L["只印一行訊息，回傳 None"]
    P -->|"openai"| E["ValueError"]
```

- 用的 key 是 `GEMINI_API_KEY`，和 LLM 的 `LLM_API_KEY` 分開。
- 兩個使用者各自持有一個 instance，factory 本身沒有 cache。

## 可以換什麼

- `EMBEDDING_MODEL`：預設 `gemini-embedding-001`。
- `EMBEDDING_PROVIDE_TYPE`：只有 `GEMINI`（不分大小寫）能用。`local` 只是預留位置，會回傳 `None`；`LOCAL` 則會丟 `ValueError`，因為這個分支分大小寫（[embedding_factory.py:20](../../../app/rag/embeddings/embedding_factory.py:20)）。

## 誰在用

- [Vector store](vector-store-20261224.md)：寫入和查詢必須用同一個 model。
- [決定 Route](../chat/route-decision-20261218.md) 的 embedding 層（[embedding.py:96](../../../app/routing/router/embedding.py:96)）。

## 要換掉或改設定時

```mermaid
flowchart LR
    A["改 EMBEDDING_MODEL"] --> B{"EMBEDDING_VERSION 也改了？"}
    B -->|"沒有，仍是 v2"| X["新舊向量混在同一個 collection"]
    X --> X1["維度不同：寫入失敗，InvalidArgumentError"]
    X --> X2["維度相同：不會報錯，但搜尋結果不可靠（推論）"]
    B -->|"改成 v3"| C["建立新的空 collection"]
    C --> D["重新處理所有文件，才搜尋得到"]
```

- 這件事發生過：`v1` 存的是 384 維的舊向量，Gemini 是 3072 維，寫入失敗，所以 commit `d738911` 把預設值改成 `v2`（數字取自該 commit message，沒有重測）。
- 現有的搬移 script 只會原樣複製向量，不會重新計算，所以不能用來換 model（[migrate_collection_names.py:7](../../../scripts/migrate_collection_names.py:7)）。目前沒有批次重新處理的 script。
- embedding router 的門檻是依目前 model 的分數設定的，換 model 後要重新評估（推論）。
