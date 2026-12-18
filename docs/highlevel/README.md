# highlevel/：模組流程圖

先看總覽，再依需要看個別模組。

1. [module-flow](module-flow-20261217.md)：總覽，發問與上傳文件經過哪些模組

**發問**

2. [auth-flow](auth-flow-20261217.md)：登入與權限檢查
3. [agent-flow](agent-flow-20261217.md)：外層 ROUTED graph 與內層 LOOKUP graph
4. [routing-flow](routing-flow-20261217.md)：怎麼決定 Route
5. [routing-branches-flow](routing-branches-flow-20261217.md)：各 branch 怎麼回答
6. [rag-retrieval-flow](rag-retrieval-flow-20261217.md)：hybrid 檢索與 rerank

**上傳文件**

7. [ingestion-flow](ingestion-flow-20261217.md)：背景 worker 與文件狀態

**共用**

8. [vectorstore-flow](vectorstore-flow-20261217.md)：Chroma 讀寫與租戶隔離
9. [llm-flow](llm-flow-20261217.md)：模型與 fallback
