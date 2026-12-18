# 改寫追問：`resolve` 節點

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。`_prior_turns` 的結果是實際執行的輸出。

**觸發：** 每一輪發問的第一個節點
**結論：** 把「那第二點呢？」這類追問改寫成完整問句，之後的 router 和 branch 只需要處理完整問句。

```mermaid
flowchart TD
    H["chat_history"] --> F["只留 human、ai 訊息，去掉最後一則，最多 6 則"]
    F --> Has{"還有歷史訊息？"}
    Has -->|"沒有，第一輪"| Same["resolved_query = 原問題，不呼叫 LLM"]
    Has -->|"有"| LLM["LLM 判斷並改寫"]
    LLM -->|"成功"| New["例：「那第二點呢？」改成完整問句（示意）"]
    LLM -->|"失敗或回傳空字串"| Same
```

- 實測：歷史為 `[q1, a1, ToolMessage, q2]` 時，送給 LLM 的是 `[q1, a1]`；只有 `[only]` 時是空的，不呼叫 LLM。
- 去掉 ToolMessage，避免網頁搜尋結果裡的 prompt injection 影響分類（[routed_rag.py:41](../../../app/agent/graphs/routed_rag.py:41)）。
- 改寫只是最佳化，失敗不會讓整輪失敗（[resolver.py:74](../../../app/routing/resolver.py:74)）。
