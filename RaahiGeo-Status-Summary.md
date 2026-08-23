# RaahiGeo — Status Summary

## Step 5 — 22 Aug 2026: Strengthened Borehole + Lab Data Engine

**What was found on inspection:** the data model already covers everything asked for --
multiple boreholes, coordinates/RL/depth, soil AND rock layers, SPT/sample data,
groundwater (`water_table_depth_m`), and lab test results (density, Gs, moisture,
cohesion, friction angle, Cc, e0, fines%, plus rock: weathering grade, core recovery,
RQD, UCS) -- all as columns directly on `SoilLayer`, one row per depth interval. That
IS the "link between layers and lab results" asked for: each layer already carries its
own lab results as part of the same row, not a separate table needing a join. **No new
database columns were needed this step.**

What genuinely didn't exist yet: (1) validation only checked From/To depth were present
and in order -- nothing checked if a value was physically implausible (e.g. RQD > 100%,
negative SPT N); and (2) there was NO way to edit saved borehole/layer data at all --
only Excel upload (create) and whole-borehole delete existed. Both are now built.

**Backend (all additive, existing upload/list/delete endpoints untouched):**
- `app/services/lab_data.py` -- two new functions: `validate_layer_ranges()` (physically-
  plausible-range checks: SPT N 0-500, moisture/fines/core-recovery/RQD 0-100%, specific
  gravity 1.5-3.2, friction angle 0-55°, bulk density 1.0-3.2 t/m³) and
  `check_layer_continuity()` (flags undocumented gaps/overlaps between a borehole's
  layers once sorted by depth).
- `app/routers/lab_data.py`'s upload endpoint now runs both checks per row/borehole and
  appends clear messages to the existing `warnings` array (e.g. *"BH-01: row 4 -- RQD (%)
  (150) is outside the expected 0-100 range (saved anyway -- please verify against the
  source sheet)."*) -- warnings only, never blocks a save, matching the existing
  skip/warn philosophy so one questionable row doesn't lose the rest of a real file.
- **New edit endpoints** (same router, same tables): `PATCH /api/lab-data/{id}` (edit
  borehole metadata), `POST /api/lab-data/{id}/layers` (add a layer by hand),
  `PATCH /api/lab-data/{id}/layers/{layer_id}` (edit a layer), `DELETE
  /api/lab-data/{id}/layers/{layer_id}` (remove one layer). The manual add/edit
  endpoints treat range issues as a hard 400 error (unlike upload's warnings) since
  there's no "rest of the file" to still save for a single deliberate edit.
- `app/schemas.py` -- `BoreholeProfileUpdate`, `SoilLayerUpdate`, `SoilLayerCreate`.

**Frontend (new page, existing Lab Data Import / Borehole Log / Soil Profile pages
untouched):**
- `pages/ProjectBoreholeDetail.tsx` (new) -- the "clean project-wise view" asked for:
  open any linked borehole from the Project Dashboard to see its full metadata and every
  layer in a table, edit any field inline, add a brand new layer, or delete one -- all
  saved immediately via the new endpoints above.
- `pages/ProjectDashboard.tsx` -- borehole rows now link to this new detail page (only
  the row's link target changed; unlink button/behaviour untouched).
- `App.tsx` -- new route `/projects/:projectId/boreholes/:boreholeId`.
- `api/client.ts` -- `updateBorehole`, `addSoilLayer`, `updateSoilLayer`, `deleteSoilLayer`.

**Verification done in this sandbox:**
- The two new validation functions were tested standalone (SQLAlchemy/pydantic aren't
  installed here) against 7 cases: all-valid input, From>=To, out-of-range RQD/N-value/
  specific-gravity (3 issues caught correctly), a 0.5m gap between layers, a 0.2m overlap,
  perfectly continuous layers, and all-optional-fields-blank (no false positives / no
  crash on sparse real-world data). All 7 passed.
- A `sqlite3` simulation of the 4 new endpoints' exact SQL: PATCH borehole metadata only
  changes the supplied field (others untouched); add a layer; PATCH a layer's `n_value`
  only (from_m/to_m untouched); confirmed a layer CANNOT be edited by passing the wrong
  borehole ID in the URL (0 rows match -- no cross-borehole edit path exists); delete a
  layer. All passed.
- `python3 -m py_compile` clean across the whole backend tree.
- TypeScript syntax-checked via a globally-installed `tsc --noResolve` (npm install
  itself still fails in this sandbox -- registry blocked) -- only the same "module not
  found"/"implicit any" noise every existing file shows the same way; no unexpected
  error codes, so no syntax errors were introduced.
- **Could not do from this sandbox:** an actual `npm run build` or live browser test (no
  network to install frontend deps). The real test -- open a project, add/import
  boreholes, edit a layer, reload, confirm the edit persisted, and confirm existing
  calculators still read borehole data correctly -- needs to happen on Raahi's live
  deploy.

**Not done / still open:**
- No bulk/multi-row edit (e.g. paste a block of values across many layers at once) --
  editing is one field or one layer at a time.
- The manual add/edit endpoints don't run the cross-layer continuity check (that's a
  whole-borehole check, run once at upload time) -- editing a single layer's depth by
  hand won't warn about a gap/overlap it creates with its neighbours. A worthwhile
  follow-up, not built now to keep this step to what was asked.
- Existing calculators/Batch Analysis/Soil Profile Viewer/Borehole Log/reports were not
  touched at all and should behave exactly as before -- please flag immediately if
  anything there looks different after this deploy.

---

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

## Step 6 — 23 Aug 2026: Soil & Rock Automatic Interpretation Engine

**What was asked:** turn the raw lab/field data already stored per layer (Step 5's engine)
into a structured engineering interpretation — USCS classification, consistency/density,
rock weathering/RQD/UCS quality, and a layer-wise summary — without inventing missing data
or touching existing formulas.

**Built:** a new, read-only `app/services/soil_rock_interpretation.py` module plus one new
endpoint (`GET /api/lab-data/{id}/interpretation`) and a new "Engineering Interpretation"
section on the Borehole Detail page. Nothing existing was modified — no schema changes,
no calculator changes, no changes to the existing borehole-detail endpoint's response shape.

**Key limitation (data availability, not a bug):** the stored data has no Atterberg limits
(LL/PL/PI) and no grain-size split — only `fines_content_pct`. A full USCS symbol can't be
*derived* from scratch from what's stored; the engine explains a lab-assigned symbol when
one exists, or gives a partial coarse/fine split otherwise, and clearly labels which case
applies. Every result also shows exactly which raw fields it used ("basis") and what's
missing ("insufficient data") — nothing is ever guessed.

**Tested:** 6 synthetic cases (all combinations of soil/rock, complete/partial/missing
data) plus both real uploaded project files end-to-end. `BH_Log_Converter_Master_fixed.xlsx`
— 20 real layers, 13 fully interpreted (including real lab-assigned "CI" clay symbols with
real SPT-N-derived consistency terms), 7 correctly flagged as insufficient data.
`ASL-86-2026BH_1-4.xlsx` — 208 real layers, same logic confirmed. **No real rock data exists
in either uploaded file yet** — the rock-quality logic was verified against a documented
synthetic example instead (clearly labelled as such); the first real borehole with rock
layers uploaded should be treated as the actual test of that path.

**Not yet done:** no live browser/build test (no network in this sandbox to install
frontend deps) — needs Raahi's live deploy to confirm the UI renders correctly.

---

## Current overall status

RaahiGeo AI is a RAG-based geotechnical engineering assistant (React + FastAPI +
Google Gemini) deployed on Render free tier, live at the custom domain `raahigeo.in`
(frontend) with the backend on `geomind-ai.onrender.com`, full persistence via Supabase
(Postgres + pgvector + Storage), a Projects module linking existing Boreholes/Lab Data to
project workspaces, and a new Soil & Rock Automatic Interpretation Engine (USCS
classification, consistency/density, rock quality) layered read-only on top of the
existing Borehole/Lab Data Engine. The Batch Analysis milestone (lab data import →
calculators → matrix engine → liquefaction/pile/lateral → report generation → pile
groups → soil replacement → comparison → method selection → formula versioning → full
traceability → performance hardening) is complete.

For full build history, architecture, known issues, and roadmap, see
`PROJECT_STATUS.md` in the repo root — that remains the single source of
truth; this file is a shorter pointer summary.
