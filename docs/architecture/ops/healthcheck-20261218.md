# Healthcheck

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。`execute()` 回傳值是實際執行的結果。

**觸發：** `GET /api/v1/healthcheck`（不需要登入）
**結論：** 原意是回傳最新版本號、IP、環境；但目前**一定回 500**。

```mermaid
flowchart TD
    Req["GET /healthcheck"] --> Ex["db.execute(stmt)，沒有 await"]
    Ex --> Co["拿到 coroutine，不是查詢結果"]
    Co --> Err["呼叫 .scalars() 丟 AttributeError"]
    Err --> E500["500 Server Error"]
```

- `get_db()` 給的是 `AsyncSession`，`execute()` 要 `await`（[api.py:20](../../../app/api/v1/api.py:20)）。實測 `AsyncSession().execute(...)` 回傳 `coroutine`，沒有 `scalars`。
- 修正方式：`(await db.execute(stmt)).scalars().first()`，並把型別標成 `AsyncSession`。
