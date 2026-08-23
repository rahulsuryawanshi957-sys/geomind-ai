# RaahiGeo — Status Summary

## Step 4 — 22 Aug 2026: Projects module

**What was built:** a new Projects workspace that existing Boreholes/Lab Data can be
linked into — without rebuilding or duplicating any existing borehole/lab-data feature.

**Backend (all new/changed files):**
- `app/models.py` — new `Project` table (name, client, location, project_code,
  description, timestamps) + a new nullable `project_id` FK column added to the
  EXISTING `borehole_profiles` table (via the same migration pattern already used for
  `fines_content_pct`/`source_file_hash` — see `main.py`'s `NEW_COLUMNS` list). Existing
  boreholes are unaffected; `project_id` is simply `NULL` until linked.
- `app/schemas.py` — `ProjectCreate`, `ProjectUpdate`, `ProjectOut`, `ProjectDetailOut`;
  added an optional `project_id` field to the existing `BoreholeProfileOut` (backward
  compatible — old responses just get a new `null` field).
- `app/routers/projects.py` (new) — create / list / get / update / delete project, plus
  link/unlink a borehole to a project. Deleting a project **unlinks** its boreholes, it
  never deletes them — the real lab data is never at risk from a project being removed.
- `app/routers/lab_data.py` — one additive line: `GET /api/lab-data?unassigned=true`
  filter, used by the "link an existing borehole" picker. Existing behaviour (no query
  param) is unchanged.
- `main.py` — registered the new router; added `project_id` to the startup migration list.

**Ownership/access control:** this app has exactly one shared login (no per-user model
at all — see `app/auth.py`), so there's no per-project owner/permission table. Every new
`/api/projects/...` route already sits behind the same global auth check every other
`/api/` route does (`main.py`'s middleware) — that already is full access control for a
single-user app. A fake multi-tenant permission layer wasn't built since there's nothing
real for it to control yet.

**Frontend (all new/changed files):**
- `pages/Projects.tsx` (new, replaces the old placeholder) — project list + "New
  Project" form.
- `pages/ProjectDashboard.tsx` (new) — single project view: metadata, linked
  boreholes (with unlink), a "link existing borehole" picker, and Documents/
  Calculations/Reports shown as clearly-labelled "coming soon" placeholder cards (their
  full project-scoped modules aren't built yet — matches what was asked for).
- `api/client.ts` — added project API methods; `listBoreholes()` now accepts an
  `{ unassigned: true }` option.
- `App.tsx` — swapped the placeholder import for the real page, added the
  `/projects/:id` route.
- `components/Sidebar.tsx` — removed the "Soon" badge from the Projects nav item
  (shared by both desktop sidebar and mobile nav, since MobileNav imports the same list).
- Deleted `pages/planned/Projects.tsx` (superseded).

**Verification done in this sandbox:**
- `python3 -m py_compile` clean across the entire backend tree.
- A full DB-logic simulation (stdlib `sqlite3`, since SQLAlchemy itself isn't installed
  here): mirrored the exact SQL the new endpoints run — ran the migration against a
  pre-existing `borehole_profiles` table with real rows, confirmed those rows are
  untouched afterwards; then create project → link borehole → grouped-count query →
  unassigned filter → unlink → delete-project-keeps-boreholes-but-unlinks-them. **All
  steps passed.**
- TypeScript check via a globally-installed `tsc` (npm install itself failed in this
  sandbox — registry access blocked here) using `--noResolve` to work around missing
  `node_modules`: this can't validate against React's actual type definitions, but it
  does catch real syntax errors. Result: only "module not found"/"implicit any" noise
  from the missing `node_modules` appeared — the same noise appears on every *existing*
  file checked the same way (e.g. `App.tsx`, `Sidebar.tsx`) — no unexpected error codes,
  so no syntax errors were introduced.
- **Could not do from this sandbox:** an actual `npm run build` / real browser test —
  no network access to install frontend dependencies here. That real end-to-end test
  (create → open → link a borehole → reload → confirm it's still linked) needs to happen
  on Raahi's live Render deploy after this is pushed — steps given separately.

**Not done / still open:**
- Documents/Calculations/Reports are placeholders only inside a project — they don't
  actually filter to that project's data yet (no `project_id` was added to `Document` or
  `CalculationLog` tables). This was explicitly in scope as "placeholder if not ready" —
  a real follow-up step if/when project-scoped documents/calculations are wanted.
- No bulk "link all boreholes matching this old free-text project_name" helper — linking
  is one borehole at a time via the picker. Could be added later as a convenience, not
  built now to keep this step to what was asked.

---

## Step 3 — 22 Aug 2026: Production configuration finalized (raahigeo.in)

**What was checked:** `frontend/src/api/client.ts`, `frontend/src/pages/Reports.tsx`,
`frontend/index.html`, `frontend/public/manifest.json`, `render.yaml`, and
`backend/main.py`'s CORS/auth middleware. **No further code changes were needed** — the
CORS fix (21 Aug) and persistence fix (22 Aug, above) already left the production setup
correct.

**Resolved: does raahigeo.in need to point at both frontend and backend?** No. It only
needs to be a custom domain on the **frontend** Render Static Site. The backend keeps its
own `geomind-ai.onrender.com` URL and is called cross-origin from the frontend — this
works cleanly because login uses a Bearer token in `localStorage` (no cookies, so no
same-origin/SameSite restriction) and `CORS_ORIGINS` already allows both `raahigeo.in`
and `www.raahigeo.in`.

**Live-verified:** fetched `https://raahigeo.in` directly — resolves over HTTPS and serves
the correct app shell.

**Remaining manual check (Render dashboard, not code):** confirm under
`raahigeo-frontend` → Settings → Custom Domains that BOTH `raahigeo.in` and
`www.raahigeo.in` show verified/active SSL.

---

## Step 2 — 22 Aug 2026: Making data persistent (survive restart/redeploy)

**The situation found on inspection:** the persistence architecture was already fully
built in the code (Postgres via `DATABASE_URL`, pgvector auto-switch, Supabase Storage
via `SUPABASE_URL`/`SUPABASE_SERVICE_KEY`) — it just wasn't turned on yet. Raahi already
had all three env vars set on Render before this was looked into.

**Fix:** `backend/main.py`'s `/api/health` had a reporting bug (only checked
`CHROMA_API_KEY`, so it wrongly said "local disk (WIPED...)" even with Postgres/pgvector
active). Fixed, and added a `file_storage` field.

**Live-verified (commit `7c97fa7`):** `GET /api/health` shows `database`, `vector_store`,
and `file_storage` all as persistent.

---

## Step 1 — 21 Aug 2026: "Network error" on deployed frontend (CORS)

**Root cause:** the backend's default `CORS_ORIGINS` allowlist never included
`https://raahigeo.in` / `https://www.raahigeo.in`. Fixed in `backend/app/config.py`,
`.env.example`, and `render.yaml`.

---

## Current overall status

RaahiGeo AI is a RAG-based geotechnical engineering assistant (React + FastAPI +
Google Gemini) deployed on Render free tier, live at the custom domain `raahigeo.in`
(frontend) with the backend on `geomind-ai.onrender.com`, full persistence via Supabase
(Postgres + pgvector + Storage), and a new Projects module linking existing Boreholes/
Lab Data to project workspaces. The Batch Analysis milestone (lab data import →
calculators → matrix engine → liquefaction/pile/lateral → report generation → pile
groups → soil replacement → comparison → method selection → formula versioning → full
traceability → performance hardening) is complete.

For full build history, architecture, known issues, and roadmap, see
`PROJECT_STATUS.md` in the repo root — that remains the single source of
truth; this file is a shorter pointer summary.
