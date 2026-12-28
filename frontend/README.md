# AsistAI frontend

Single-page app for AsistAI: log in, manage knowledge bases, upload documents and chat with a knowledge base. The answer streams in over SSE.

- React + Vite + TypeScript, TanStack Query, React Router, Tailwind CSS
- No SSR. `npm run build` writes static files to `dist/`, which production serves from S3 + CloudFront.
- The browser only calls `/api/...` on its own origin, so no CORS is needed:
  - In development, Vite proxies `/api` to the API.
  - In production, CloudFront routes `/api/*` to the API. See [the plan](../docs/design/frontend-and-aws-deployment-20261220.md).

## Requirements

- Node.js 20.19+ or 22.12+ (tested with 26.15.1)
- The backend running on http://localhost:80, e.g. the dev Docker Compose stack (`docker compose up` in the repo root)

## Run

```powershell
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173 (or http://localhost:5173). The dev server listens on IPv4 loopback only: on this machine connections to `[::1]` failed, which is what Vite uses by default for `localhost`.

- Register creates an account in the `default` tenant.
- To proxy to an API on another address, set `VITE_API_TARGET`. For example, for the API started with `uv run uvicorn app.main:app --reload`:

  ```powershell
  $env:VITE_API_TARGET = "http://127.0.0.1:8000"; npm run dev
  ```

## Test mode (no backend)

`npm run dev` shows a **Test mode** button in the bottom-right corner. It logs in as a fake user and answers every API call from `src/dev/mockApi.ts`, including uploads and the streamed chat answer. Click **Exit test mode** to go back to the real backend and your previous login.

- The data is in memory: a page reload resets it.
- After logging out in test mode, any email and password work.
- A question containing `error` simulates a failed answer; one containing `markdown` is answered with tables, code blocks and lists; one containing `web` goes through the web search steps, which repeat "Checking relevance"; an uploaded file whose name contains `fail` ends as `FAILED`, and with `reject` the upload itself fails. Deleting something whose name contains `locked` fails.
- The button and the mock are not part of `npm run build`.

## Build and lint

```powershell
npm run build
```

```powershell
npm run lint
```

`npm run preview` serves the built `dist/` on http://localhost:4173, with the same `/api` proxy.

## Layout

| Path | Contents |
|---|---|
| `src/api/types.ts` | Request and response types, written by hand to mirror `app/schemas/*.py`. Update them when the backend changes. |
| `src/api/client.ts` | `fetch` wrapper: adds the Bearer token and turns errors into `ApiError` |
| `src/api/endpoints.ts` | One function per API call, plus the upload limits (`pdf`, `md`, 10 MB) copied from the backend |
| `src/api/chatStream.ts` | Reads the SSE answer of `POST /chats/chat` with `fetch` + `ReadableStream` (`EventSource` only does GET) |
| `src/components/Answer.tsx` | Renders an answer: GFM Markdown, code blocks, copy buttons |
| `src/components/Sources.tsx` | Source chips below an answer, grouped by file or web page |
| `src/components/StepTimeline.tsx` | Progress steps of an answer; labels and timing are in `src/pages/chatSteps.ts` |
| `src/auth/session.ts` | Token and user in `localStorage` |
| `src/dev/` | Test mode: the button and the in-memory mock API (development only) |
| `src/pages/` | Login, Register, knowledge base list, one knowledge base (documents + chat), account |

## UI components

The dialog, toast and skeleton in `src/components/shadcn/` come from [shadcn/ui](https://ui.shadcn.com) (style `new-york-v4`). They were copied by hand, so there is no `components.json`:

- In this app `accent` is the orange brand colour and `muted` is a text colour. shadcn uses the same names for backgrounds, so replace the colour classes of anything you copy with the variables in `src/index.css`.
- Use the icons in `src/components/icons.tsx`. `lucide-react`, `next-themes` and `cn` are not installed.
- Use `DeleteButton` for deletions, and `toast.success()` only for success: errors stay next to what failed.

## Behaviour worth knowing

- **401** on any authenticated request clears the session and goes back to login. **403** (e.g. wrong current password) only shows the error.
- Changing the password bumps `token_version` on the server, so the old token stops working. The app logs out right after the change.
- After an upload, each `PENDING` / `PROCESSING` document polls `GET /knowledgeBases/documents/{id}` every 2 seconds until it is `INDEXED` or `FAILED`.
- Files can be chosen or dropped on the document panel, several at once. They are uploaded one at a time (`src/pages/useUploadQueue.ts`), and one bad file does not stop the others.
- A document cannot be deleted while it is `PROCESSING` (the API returns 409), so its Delete button is disabled.
- Chat: `status` events build a timeline of steps (timed in the browser, not saved, so it is gone after a reload), `token` events build the answer (rendered as Markdown), `error` shows a message, and `done` ends the turn. The history is then read again from the API.
- The chat follows the answer only while it is scrolled to the bottom (`src/pages/useStickToBottom.ts`). Scrolling up stops that and shows "Jump to latest".
- The backend saves the question of a failed answer, so after **Retry** the history has the same question twice.
- Sources are what the LLM was given, not proof that the answer used them. They come with the saved message, so they appear when the stream has ended. Messages from before 2026-12-29 have one string instead of a list, shown as plain text.
- In test mode, questions with `web`, `summar` or `which documents` show the other kinds of sources.
- Answers are untrusted (they can quote documents and web pages), so raw HTML in them is not rendered. Do not add `rehype-raw`.
- Code highlighting is a separate chunk, loaded with the first code block. To add a language, register it in `src/components/HighlightedCode.tsx`.
- The copy buttons need HTTPS or localhost; on plain HTTP they show "Copy failed".
