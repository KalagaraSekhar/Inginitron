# INGINITRON desktop

The INGINITRON interface: React 19, TypeScript and Vite 8, packaged for desktop with Tauri 2.

## Run it

Needs Node 22.18 or newer. Start the backend from the repository root first:

```bash
python -m alembic upgrade head      # once after updating: adds usernames
python -m uvicorn app.desktop_api:app --host 127.0.0.1 --port 8765
```

Then, from `apps/desktop`:

```bash
npm ci
npm run dev        # http://127.0.0.1:5173
```

Open the `127.0.0.1` address, not `localhost`. The API sets a SameSite=strict refresh cookie, and a
browser treats the two names as different sites, so on `localhost` every reload signs you out.

| Command | Does |
| --- | --- |
| `npm run build` | Type-checks and builds to `dist/` |
| `npm run lint`, `npm run typecheck`, `npm test` | Checks |
| `npx tauri dev` | Desktop window (needs Rust 1.90 or newer) |
| `npx tauri build` | Installers, in `src-tauri/target/release/bundle/` |

## Build the Windows installer

On Windows, install [Rust](https://rustup.rs) and the Visual Studio "Desktop development with C++" build
tools, then run `npm ci` and `npx tauri build`. It writes an `.exe` (NSIS) and an `.msi` installer. They are
unsigned, so Windows SmartScreen warns on first run until you sign them.

## API address

| Where the app runs | Address used |
| --- | --- |
| Browser, `npm run dev` | `http://127.0.0.1:8765` |
| Packaged on Windows | `http://api.tauri.localhost:8765` |

Both reach the same backend. Windows serves the packaged app from `http://tauri.localhost`, and the second
name counts as the same site, which is what lets the refresh cookie survive. Set `VITE_API_BASE_URL` at build
time to use another address, and add that address to `connect-src` in `src-tauri/tauri.conf.json`.

## Layout

```
brand/        Logo files for other uses; not shipped in the app
src/
  api/        One module per backend router
  auth.ts     Session, token refresh, shared Axios client
  lib/        Pure helpers: routes, diff, graph, Markdown, identity
  state/      WorkspaceProvider and the hooks it combines
  ui/         Reusable components, including the logo
  shell/      Sidebar, top bar, command palette, page frame
  features/   One folder per area
  styles/     tokens.css holds every colour and size; motion.css every animation
```

## Rules worth keeping

- **Say how sure we are.** `EvidenceMark` separates an AI response, static analysis and a result the server
  verified. Static checks come from `/api/projects/{id}/analysis/*`, with no model involved.
- **Report, don't guess, what agents did.** `specialists` and `tools` in a chat reply are recorded by the
  server while it works. The plan on the Agents page is the orchestrator's own, and is labelled as a plan.
- **Patches are applied only from the confirmation dialog** in `features/patches/PatchReview.tsx`.
- **The sign-in scene is a function of time** (`features/auth/scene.ts`). Its first and last frames must match.
- **New Tauri commands need a permission.** `src-tauri/capabilities/default.json` grants none today.
