# INGINITRON desktop

The INGINITRON frontend: React 19, TypeScript and Vite, packaged for desktop with Tauri 2.

## Run it

Needs Node 22.18 or newer. Start the backend from the repository root first, on port 8765:

```bash
python -m uvicorn app.desktop_api:app --host 127.0.0.1 --port 8765
```

Then, from `apps/desktop`:

```bash
npm ci
npm run dev        # http://127.0.0.1:5173
```

Open the `127.0.0.1` address, not `localhost`. The API sets a SameSite=strict refresh cookie,
and the browser treats `localhost` and `127.0.0.1` as different sites, so on `localhost` every
reload signs you out. To use another API address, set `VITE_API_BASE_URL`.

| Command | Does |
| --- | --- |
| `npm run build` | Type-checks and builds to `dist/` |
| `npm run lint` | ESLint |
| `npm run typecheck` | TypeScript only |
| `npm test` | Unit tests for parsers, diffs, graph layout and message composition |
| `npx tauri dev` | Desktop window (needs Rust) |

## Layout

```
src/
  api/        One module per backend router
  auth.ts     Session, token refresh, shared Axios client
  projectApi.ts  Projects, folder import, file listing
  lib/        Pure helpers: report parsers, diff, graph, Markdown, router
  state/      WorkspaceProvider and the hooks it combines
  ui/         Reusable components
  shell/      Sidebar, top bar, command palette, page frame
  features/   One folder per screen
  styles/     tokens.css holds every colour, size and shadow
```

## Rules worth keeping

- **Analyses go through chat.** The dependency, impact, quality, security and test tools have no
  REST endpoint. `lib/analyses.ts` asks the agent to run one in its own conversation, and
  `lib/reports.ts` parses the report lines in the reply. If the backend changes a report format,
  update the parser and its test. The full reply always stays visible.
- **Say how sure we are.** `EvidenceMark` separates an AI response, static analysis and a result
  the server verified. Only the patch approval endpoint returns verified test results.
- **Agent routing is a prediction.** `lib/agents.ts` copies the phrases in `app/agents`; the API
  doesn't report the real assignment.
- **Patches are applied only from the confirmation dialog** in `features/patches/PatchReview.tsx`.
