# 使用者資料：查詢與修改

> 查證日期：2026-12-18（commit `c8a8324`，Python 3.12.13）。依閱讀 code 整理。

**觸發：** `GET /users/user/{id}`、`GET /users/users`、`POST /users/update`、`/users/email`、`/users/password`
**結論：** 查詢限同一個 tenant；修改只能改自己。

```mermaid
flowchart TD
    Req["已登入的 request"] --> Kind{"查詢還是修改？"}
    Kind -->|"查詢"| Scope["WHERE tenant_id = 自己的 tenant"]
    Scope --> R["回傳 User，找不到 404"]
    Kind -->|"修改"| Self{"body 的 id 是自己？"}
    Self -->|"否"| E403["403 Not allowed to modify another user"]
    Self -->|"是"| Which{"改什麼？"}
    Which -->|"update"| N["姓名、username，同 tenant 撞名 400"]
    Which -->|"email"| M["email，被別人用 500"]
    Which -->|"password"| P["bcrypt 新密碼"]
```

- `ensure_self()` 防止改別人的帳號（[users.py:105](../../../app/api/v1/endpoints/users.py:105)）。
- 改密碼不需要舊密碼，也不會讓舊 token 失效；改 email 則會讓舊 token 失效，見 [需要登入的 request：三關權限檢查](authenticated-request-20261218.md)。
