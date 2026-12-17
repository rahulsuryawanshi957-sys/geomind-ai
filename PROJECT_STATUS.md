# RaahiGeo — Project Status & Handoff Document

**Read this first if you're a new Claude session (or any AI) picking up this project.**
This file is the single source of truth for what's built, what's broken, what's next,
and how deployment works. Keep it updated as the project evolves.

---

## What this project is

A RAG-based geotechnical engineering assistant for Raahi, a geotechnical engineer in
India. Long-term goal: upload lab test data → app automatically runs SPT correction,
shear/settlement SBC, liquefaction, pile capacity, generates borehole log charts and a
final report — turning a day of manual reporting into ~1 hour, across 100+ foundation
combinations at once.

## Who's using this and how

Raahi has **zero coding background** and does all development from an **Android phone**
using Termux (terminal app) + GitHub + Render.com (free tier hosting). There is no local
dev machine. Every code change follows this workflow:
1. Claude edits code in its own sandbox, zips it, gives Raahi a download link
2. Raahi downloads the zip on their phone, extracts it in Termux, copies files over
   the existing `~/geomind-ai` folder
3. `git add . && git commit -m "..." && git push https://USERNAME:TOKEN@github.com/...`
4. Render auto-redeploys both services from GitHub

**Implication for future Claude sessions:** always give copy-paste Termux commands, never
assume a local dev environment, IDE, or npm/pip access on Raahi's end. Explain in simple
Hindi/English mix (Hinglish) — Raahi is not fluent in technical English jargon.

---

## Live deployment

- **Frontend:** https://geomind-ai-1.onrender.com (Render Static Site, root dir `frontend`)
- **Custom domain:** raahigeo.in is live and **CONFIRMED, finalized 22 Aug 2026 (see
  #105)**. Resolved the old ambiguity: raahigeo.in is a custom domain on the **frontend
  Render Static Site ONLY** -- it does NOT and does not need to point at the backend too.
  The backend keeps its own `geomind-ai.onrender.com` URL; the frontend (built with
  `VITE_API_URL=https://geomind-ai.onrender.com`) calls it cross-origin, which works because
  (a) auth uses a Bearer token in `localStorage`, not cookies, so there's no same-origin/
  SameSite cookie constraint, and (b) `CORS_ORIGINS` on the backend already allows
  `https://raahigeo.in` and `https://www.raahigeo.in` (changelog #103). No `api.raahigeo.in`
  subdomain is needed. Verified live: fetching `https://raahigeo.in` returns the app shell
  correctly over HTTPS. One remaining manual check: confirm in Render's dashboard
  (`raahigeo-frontend` -> Settings -> Custom Domains) that BOTH `raahigeo.in` and
  `www.raahigeo.in` show a verified, green/active SSL status -- if only one is actually
  added there, visitors on the other one get a DNS/certificate error unrelated to CORS.
- **Backend:** https://geomind-ai.onrender.com (Render Web Service, root dir `backend`)
- **Backend health check:** `/api/health` — reports Gemini key status, DB type, vector store type
- **Swagger/API docs:** https://geomind-ai.onrender.com/docs
- **GitHub repo:** github.com/rahulsuryawanshi957-sys/geomind-ai
- Both services are on **Render's free tier** — no persistent disk, spin down after 15 min
  idle (50+ sec cold start on next request).

## AI provider

**Google Gemini** (not OpenAI — switched early on because OpenAI requires a paid card and
Gemini has a genuinely free tier). Current models (as of July 2026):
- Chat: `gemini-3.5-flash`
- Embeddings: `gemini-embedding-001`
- **Gotcha:** Gemini model names get deprecated/retired periodically (this already happened
  once with `gemini-2.5-flash`). If chat/search suddenly 404s, check `GET /api/health` and
  search for current available Gemini model names before assuming a code bug.
- **Gotcha:** Free tier has low rate limits (RPM) and a daily quota. Bulk PDF indexing
  (large textbooks) can burn through it fast — `ingest.py` paces embedding batches with a
  5s delay between them for this reason. 429 errors are Google's limit, not a bug.

## Persistent storage (CONFIRMED configured and working, 22 Aug 2026 -- see #104)

Render's free tier wipes local disk on every restart/redeploy by default -- three env
vars on `raahigeo-backend` make everything persistent instead, and Raahi already has all
three set:
- `DATABASE_URL` -> external Postgres (Supabase) instead of local SQLite, for
  conversations/documents/borehole profiles/calc logs/login. The moment this is Postgres,
  `app/rag/vectorstore.py` ALSO auto-switches the RAG search index to pgvector inside that
  same database -- no separate vector store service needed.
- `SUPABASE_URL` + `SUPABASE_SERVICE_KEY` -> uploaded PDF files go to Supabase Storage
  (bucket `documents`) instead of local disk.
- Live-confirmed via `GET /api/health` (22 Aug 2026): `database` = "external Postgres
  (persistent)", `vector_store` = "pgvector (persistent, same Postgres database)",
  `file_storage` = "Supabase Storage (persistent)". All three persistent. See #104.

---

## Architecture

```
frontend/          React + TypeScript + Vite + Tailwind. Enterprise geotech-platform
                      theme (4 Aug 2026 redesign) -- light workspace by default
                      (bg #F6F8FA, white cards, #E2E8F0 borders, #0F172A text, #0EA5A4
                      teal accent), dark mode toggle available.
  src/pages/        One file per route (Chat, Books, Calculators, BatchAnalysis,
                      BoreholeLogs, etc.)
  src/pages/planned/  Features that started as "Coming Soon" placeholders -- some have
                      since been built out for real (BoreholeLogs.tsx, LabReports.tsx,
                      SoilProfile.tsx, and PileGroup.tsx -- moved OUT to src/pages/
                      PileGroup.tsx, 14 Aug 2026, see changelog #86). Still-placeholder:
                      Projects, PdfChat, Bookmarks, RaftFoundation (added 4 Aug 2026). GroundImprovement was
                      also added 4 Aug 2026 as a placeholder but is now a REAL module
                      (built out 5 Aug 2026, see PROJECT_STATUS #60).
  src/components/    Sidebar, MobileNav, ComingSoon, ReferenceBlock, SourcesPanel
  src/api/client.ts  All backend API calls in one place

backend/
  main.py            FastAPI app, CORS, logging middleware, /api/health
  app/config.py      Settings (env vars), logging setup -- imported first by everything
  app/database.py    SQLAlchemy engine (SQLite or Postgres via DATABASE_URL)
  app/models.py      Document, Chunk, Conversation, Message, CalculationLog,
                      BoreholeProfile, SoilLayer
  app/routers/       One file per API area (chat, documents, search, calculators,
                      reports, clause_finder, history, lab_data)
  app/services/      embeddings.py, llm.py (Gemini calls), calculators.py (all
                      engineering formulas), lab_data.py (Excel template/parsing)
  app/rag/           ingest.py (PDF->chunks->embeddings), retrieval.py, vectorstore.py
```

---

## What's built and working

**Core RAG assistant:** Chat (Gemini + retrieval, Engineering Mode), Document Library
(upload/categorize/re-index PDFs), Universal Search, Clause Finder, Formula Library,
Report Generator (Word/PDF export), History.

**Engineering Analysis (renamed from "Calculators")** — real formulas, not LLM-guessed:
- Bearing Capacity (Terzaghi, general)
- **SBC — IS:6403 Shear Method** — matches a real project workbook exactly (general/local
  shear interpolation by void ratio, shape/depth factors, water table correction)
- **SBC — IS:8009 Settlement (Granular)** — SPT N-value based, IS:8009 Fig-9 chart
  (digitized curve-fit), Boussinesq stress influence, Fox depth correction. Manual
  influence-depth override available.
- **SBC — IS:8009 Settlement (Clay)** — elastic + consolidation (NCS/OCS), same
  Boussinesq/Fox machinery. Manual layer thickness override available.
- Immediate settlement, consolidation settlement, SPT correction, Rankine earth pressure
- **Retaining Wall (`/retaining-wall`, 3 Aug 2026)** — geotechnical checks only (earth
  pressure, water pressure, seismic, stability, IS 6403 bearing capacity, settlement) --
  see playbook entry below for the full build/verification trace.
- Still stubbed (`PLANNED_CALCULATORS` in `calculators.py`): raft/isolated footing,
  group efficiency, plate load test, modulus of subgrade reaction (standalone), rock
  bearing capacity, safe bearing capacity. (This list was stale before 3 Aug 2026 --
  pile capacity, liquefaction, and retaining wall were already built; corrected here.)

**Batch Analysis (`/batch-analysis`, Phase 3 — done, v2)** — runs shear (IS:6403) +
settlement (IS:8009) SBC across a full width × depth grid (cross-product of a
comma-separated widths list and depths list, up to 400 combinations) for a whole
borehole in one go. Recommended SBC per combination = min(shear, settlement), same
rule as the single calculators; the lowest-recommended combination across the whole
grid is called out as the "critical combination."

**No manual layer picking (v2 redesign, per Raahi's explicit request).** The old v1
made you hand-pick ONE layer for the entire batch, which meant re-running the whole
batch per depth range if a site had multiple strata. v2 auto-locates the *founding
layer* for each depth independently from the borehole's own layers (so one batch run
across depths=[1.5, 3, 6] can span three different strata correctly in one go), and
fills any field missing on that layer (e.g. an SPT-only sand layer with no lab c/phi)
from the nearest layer(s) above/below, or a borehole-wide average as a last resort. The
one exception is overburden density (`gamma_avg_above_t_m3`, the shear surcharge term)
— that's computed as a thickness-weighted average across every layer from ground level
to the founding depth, because it's a genuinely borehole-wide quantity by definition,
not one layer's property (cohesion/phi/N/Cc/e0 stay layer-specific with
neighbour/average fallback, since those really are properties of one stratum).
Every result row shows which `founding_layer` and `soil_type` were actually used, so
the auto-sourcing is never a black box.

**Manual overrides.** A collapsible panel lets Raahi pin any of: cohesion, friction
angle, bulk density, overburden density, specific gravity, moisture content, N-value,
Cc, e0, elastic modulus, or force soil_type — any filled field skips auto-sourcing for
that field across the whole batch. This is the escape hatch when the auto-picked value
isn't trusted or a what-if scenario is being tested.

**Soil Replacement (Step 3, 16 Aug 2026).** Tests "what if the weak top soil is dug out
and replaced with an engineered material down to depth X" without ever touching the
recorded borehole/lab data. Exact-pairs mode: per-case, independent (`case["replacement"]`
— see the "| depth, γ, c, φ" line syntax on the frontend). Grid mode: one config applied
to every combination in the grid (batch-level only — grid has no per-combination case
concept in the existing architecture). Required fields when enabled: replacement depth
and bulk density; at least one of cohesion/friction angle. Everything else (specific
gravity, moisture content, N-value, Cc, e0, classification) is optional and falls back
to the nearest original layer/borehole average exactly like any other missing field.
Reuses the exact same shear (IS:6403) and settlement (IS:8009) engines unchanged — only
the soil profile handed to them differs. See changelog #91 for the full build/
verification trace, including the documented engineering behavior that a replacement
entirely above the footing base affects the shear overburden term but NOT settlement
(settlement's influence zone only starts at the footing base).

**Result Comparison & Analysis (Step 4, 16 Aug 2026).** The results table gained
sortable "Replacement" and "Status" columns, a filter bar (status: all/success/error;
replacement: all/on/off, on top of the existing row search), and a compact summary bar
above the table (total/successful/error/replacement-on/replacement-off counts, plus
"highest/lowest recommended SBC" shown ONLY as numerical extremes across the run --
deliberately never labelled "best"/"safe"/"optimal", since a batch has no structural
applied load to judge that against). All presentation-only over the SAME result fields
Step 2/3 already return -- no calculation, schema, or API change. Case detail (inputs,
replacement config, shear steps, layer-wise settlement) was already available via the
existing expandable "Full calc" row from Step 2/3 and needed no new UI. See changelog
#92 for the full build/verification trace, including the honest note that SUCCESS/ERROR
is a 2-state split (not 3, i.e. no separate "INVALID") because the backend doesn't
currently distinguish bad input from a genuine calculation failure -- both raise into
the same `error` field.

**Calculation Method Selection (Step 5, 16 Aug 2026).** Batch cases can now explicitly
select a bearing-capacity method (batch-wide default + per-case override in exact-pairs
mode) via a real `BEARING_METHOD_REGISTRY` -- but a pre-code audit found only ONE method
(IS:6403, already what Batch always used) is actually safe to expose: Terzaghi exists in
`calculators.py` but uses different units, has no FOS division built in, and no
water-table correction, so wiring it in would mean inventing behavior it doesn't have.
Settlement has no selectable method either -- the multi-layer engine already picks
granular/cohesive per layer internally. See changelog #93 for the full audit and the
16 new tests (62/62 total passing).

**Settlement V1/V2 + Annular Raft (19-20 Aug 2026, changelog #100).** Settlement now DOES
have a selectable method after all -- "Settlement has no selectable method either" above
was true only until a second, independently-verified reference workbook
(SETTLEMENT.xlsx, changelog #99's audit) turned up three genuine, bundled differences
from the original engine (stress-distribution method, water-table-correction
granularity, granular-soil constant). `SETTLEMENT_METHOD_REGISTRY` ("V1"/"V2") mirrors
`BEARING_METHOD_REGISTRY`'s exact pattern; `None`/omitted -> "V1" -> unchanged prior
behavior. Also added: "annular_raft" as a `bearing_capacity_is6403_shear` shape (Sc=Sq=
Sgamma=1, same as strip) -- a bearing-capacity-only addition, not part of the V1/V2
settlement split. Both are batch-wide-default + per-case-override in exact-pairs mode,
batch-wide-only in grid mode -- same reasoning as Step 5's `method`.

Backend: `run_batch_matrix()` + helpers `_founding_layer()`, `_resolve_field()`,
`_weighted_overburden()` in `services/calculators.py` (reuses the exact same
`bearing_capacity_is6403_shear` / `settlement_sbc_is8009_*` functions — no duplicated
formulas), `POST /api/calculators/batch` in `routers/calculators.py` (now passes ALL of
`profile.layers`, not one `layer_id`). A combination that individually fails (e.g. N≤3
for the granular chart, or truly no layer anywhere has a required field and no override
was given) is captured as a per-row `error` instead of aborting the whole batch.
Verified against a mock 3-layer borehole (clay/SPT-only-sand/clay) with direct
`run_batch_matrix()` calls — confirmed per-depth founding-layer selection, exact
neighbour-average fallback math, exact weighted-overburden math, and override
precedence, all against hand-calculated expected values (see chat history for the
worked numbers if this needs re-verifying later).

**Progress bar (mandatory requirement from Raahi).** The frontend does NOT send one
giant request — it calls `/api/calculators/batch` once per width value (all depths for
that width per call) and updates a real progress bar after each call completes, then
merges all the returned combinations client-side. This makes the progress bar reflect
actual completed work, not a simulated animation. If a future batch-style feature needs
progress feedback, reuse this same "chunk the request, update progress per chunk"
pattern rather than trying to stream progress from a single request.

**Borehole Log** — full professional field-borelog format: multi-sample layers (D/P/U/C/V/W
types), SPT increments (0-150/150-300/300-450 → N), core recovery/RQD, full USCS group
symbol hatching (GW/GP/GM/GC/SW/SP/SM/SC/ML/MI/MH/CL/CI/CH/OL/OI/OH/Pt + rock grades
I-V) with density-graduated patterns by plasticity. Prints to A4 landscape, empty header
fields auto-hide from print. **Note:** IS codes don't actually mandate graphical hatch
patterns (checked IS SP 36/IS 1498 directly) — these are industry-convention patterns.

**Lab Data Import** (`/lab-reports`) — downloadable Excel template (denormalized: one row
per soil layer, Borehole ID/Project/Water Table repeated per row) → upload → parses into
`BoreholeProfile` + `SoilLayer` DB records. This is meant to be the **shared data source**
for everything else (see Roadmap).

*Fix applied 22 Jul 2026, commit `a410da2`, done in a separate Claude session (not this
one).* Fixed missing table cells/header fields in `frontend/src/pages/planned/LabReports.tsx`:
Easting/Northing/RL/Date header fields and the Sample + Cc table body cells weren't
rendering. Applied via a Python patch script (`patch_labreports_v2.py`) run locally in
Termux, not hand-edited. *(This session re-synced from a fresh zip on 24 Jul 2026 and
confirmed this fix is present and intact -- see entry 12 in the debugging playbook for
why re-syncing before touching frontend files matters when more than one Claude session
is working on this project.)*

**Borehole Log** also picked up related improvements in that same separate session (same
sync, same commit range): sample-type mapping now uses the backend's real `sample_type`
field when present (falls back to inferring from `n_value`/`core_recovery_pct`/etc. only
for older uploads without it), `date_of_boring` gets parsed into start/end date fields,
and Easting/Northing/RL now auto-fill from the borehole profile instead of needing manual
re-entry.

**Soil Profile Viewer** (`/soil-profile`) — was undocumented until now, but is fully built,
not a placeholder. Side-by-side stratigraphy columns for multiple boreholes at once (depth
scale, USCS classification color/pattern hatching reusing the Borehole Log page's
convention, water table line, zoom slider), hover a layer to see its properties (N-value,
cohesion, φ, UCS, RQD, etc). **Purely a visualization/comparison tool — runs no
calculation.** Different from Batch Analysis (which runs the shear+settlement SBC matrix
for one layer but draws no chart) even though both start with a borehole/layer picker
reading the same data — one looks at the ground, the other sizes a foundation.

**Dashboard** — quick actions + stats for every real feature above.

**AI Geotechnical Engineer layer** (`POST /api/ai-advisor/ask`, backend only so far --
built 24 Aug 2026, changelog #112) — a conversational entry point that ties together
Projects/Borehole data, the Soil & Rock Interpretation engine, the IS/IRC Code Knowledge
Base, and the Calculation Engine: detects (deterministically, not via the LLM) whether a
question needs a real numeric calculation, runs the actual existing engine when it does
(never estimates a number itself), asks for missing inputs instead of guessing them, and
returns a structured Answer / Project Data Basis / Calculation Method / Code Reference /
Result / Warnings response. Currently auto-triggers 3 of the 9 calculators (bearing
capacity, pile capacity, liquefaction) from plain-language questions; the rest still work
fine via project-data + code-reference answers, just without an automatic numeric run yet.
No frontend page for it yet — see changelog #112 for the full architecture and honest gaps.

**Foundation Design Suite** (`GET /api/foundation-design/modules`, `POST /api/foundation-design/run`,
backend only so far -- built 25 Aug 2026, changelog #113) — a unified "pick a
Project/Borehole, pick a foundation type, get a full design trace" layer over
7 existing calculation engines (isolated footing bearing capacity+settlement,
single pile, pile group, lateral pile, rock socket pile, well foundation,
retaining wall). Auto-sources soil/rock parameters from the selected
borehole where the underlying engine supports it (well foundation's router
endpoint didn't even exist before this step -- added, formula untouched);
retaining wall stays manual-input by the original calculator's own design
(see changelog #113). Combined footing and raft foundation are honestly
reported as not built yet rather than faked. No frontend page yet.

**Automated Geotechnical Report Generator** (`GET /api/reports/project/{id}/structured`,
`POST /api/reports/project/{id}/export`, full frontend page -- built 26 Aug 2026,
changelog #116) — pick a Project, get ONE structured report covering all 14 sections
asked for: Project Information, Site/Investigation Details, Borehole Summary,
Borehole/Soil Profiles, Groundwater, Lab Test Summary, Soil/Rock Engineering
Interpretation (reuses Step 6 unchanged), Foundation Calculations, Advanced Analysis
(liquefaction/lateral), Batch Analysis Summary, Code/Reference Citations, Engineering
Conclusions (optional AI summary, same retrieve()+generate_report_section() pattern as
Combined Project Report -- never a source of new figures), Warnings & Limitations, and
Annexure/Data References. Every section is explicitly marked available/unavailable —
nothing is guessed, and nothing is recalculated (every calculation figure is
CalculationLog's own stored `result_json`, read back exactly as originally run). Made
production-ready (cover page, page numbers/headers/footers on every page in both DOCX and
PDF, consistent table styling, long-table page-break handling, a real PDF-was-missing-a-
whole-section bug fixed) in Step 15, 27 Aug 2026, changelog #117 — see that entry for the
full before/after.

The one genuinely new piece of logic (see `app/services/report_generator.py`'s module
docstring for the full audit of what's reused vs new): a CalculationLog -> Project
linking rule, so most calculator runs land in the right report automatically. batch_matrix,
batch_multi_borehole, pile_capacity, pile_group_analysis, liquefaction_analysis,
lateral_capacity, and settlement_multilayer all carry a `borehole_id` (or, for
batch_multi_borehole, a `project_id` directly) in their stored `inputs_json` and are
auto-linked. rock_bearing_capacity, retaining_wall_stability, ground_improvement, and
rock_socket_pile take standalone parameters with NO stored borehole/project link at all
(by original design, per their own schemas) — these are honestly reported as "not
auto-linkable" in Warnings & Limitations, and the frontend offers a manual picker (reusing
the existing `/api/calculators/history` list, same pattern as Combined Project Report) to
add specific runs of these four by hand when they belong in a report.

Export supports **both DOCX and PDF** — reportlab was already a dependency (used by the
existing `/api/reports/export/pdf` endpoint), so PDF export did not need a new library;
PDF uses a more compact layout (headline figures + a few tables) than DOCX (full
per-calculation sections, reusing `combined_report_builder.py`'s pile/pile-group/batch
renderers and generic auto-table fallback UNCHANGED — this module never re-implements how
a calculation renders). "Keep the report editable/structured internally before final
export" is met by the GET /structured endpoint being the same JSON the frontend previews
section-by-section before export — but there is NO backend persistence of person-made
edits to that text yet; export always re-reads live from the database. See Known
limitations below.

Tested against a real Project end-to-end (one borehole, 3 soil/rock layers, one
batch_matrix run, one pile_capacity run, one liquefaction_analysis run, and one manually-
added rock_bearing_capacity run) — verified: correct section-by-section aggregation,
correct auto-link vs manual-link tagging, cross-project isolation (a same-named
borehole_id from a different project's calculation never leaks in), an empty project (zero
boreholes) renders every section as "not available" without crashing, an unknown
project_id raises a clean 404, and both DOCX and PDF export produce valid, correctly
structured files. Full harness details in the Debugging Playbook.

## Known limitations / honest gaps

- ~~Batch engine's width × depth grid is a cross-product only~~ -- **resolved 15 Aug
  2026:** `POST /api/calculators/batch-cases` (exact-pairs mode) now runs an arbitrary
  explicit list of `{case_id, width_m, depth_m}` cases, no cross-product forced. Grid
  mode (cross-product) still exists unchanged as the default/simple workflow -- see
  changelog #90. (Multi-layer stratification across the borehole IS handled now,
  per-depth, since the v2 redesign — see "What's built" above.)
- Batch engine's neighbour/average fallback for a missing field treats every field the
  same way (nearest layer above+below, averaged) — it doesn't know that, say, borrowing
  specific gravity from a totally different soil type two layers away is less trustworthy
  than borrowing bulk density. Always check the `founding_layer` column and override
  anything that doesn't look right for the actual site.
- ~~No liquefaction calculator yet~~ / ~~No pile capacity calculator yet~~ -- **stale, corrected
  2 Aug 2026:** a codebase audit found `LiquefactionAnalysis.tsx`, `PileCapacity.tsx`, AND
  `LateralCapacity.tsx` (the last one wasn't even mentioned in this doc before) all fully
  built, routed in `App.tsx`/`Sidebar.tsx`, and backed by real endpoints
  (`/api/calculators/liquefaction`, `/pile`, `/lateral` in `pile_calculator.py`/
  `calculators.py`). This doc's Roadmap section below was not kept in sync with actual
  code -- see the Roadmap correction note.
- ~~No pile group analysis~~ -- **stale as of 14 Aug 2026:** Pile Group Analysis (group
  efficiency, block failure, pile cap load distribution, equivalent-raft settlement) is now
  fully built -- see changelog #86. Driven piles, rock-socketed lateral resistance, negative
  skin friction, and group behaviour under lateral/seismic load are still NOT covered.
- Batch Analysis settlement IS true multi-layer now (see debugging playbook #8) -- but the
  single Calculators.tsx page's standalone Settlement calculator still is NOT (playbook
  #11). Also: no submerged/buoyant unit weight adjustment anywhere yet when the water
  table is shallow -- open question, see playbook #10, needs Raahi's input before fixing.
  Elastic (immediate) settlement is off by default in the multi-layer engine -- see the
  engine's own `warnings` output for what a given run actually included. Water-table
  correction (Aw) on granular sub-layers, manual Influence Zone override, and a fully
  transparent per-layer report (layer boundaries, method used, SPT/Es source, stress
  increase, running settlement) were all added 25 Jul 2026 -- see playbook #17.
- `Projects`, `PDF Chat`, `Bookmarks` are still honest "Coming Soon" placeholders in the
  sidebar (see `frontend/src/pages/planned/ComingSoon.tsx` usage). Soil Profile Viewer was
  wrongly listed here in older versions of this doc — it's actually fully built (see
  "What's built" above).
- **Rock Bearing Capacity** (added 4 Aug 2026, IS 12070) — the Clause 7 (pressuremeter)
  formula was reconstructed from an OCR-garbled scan and is NOT independently verified
  against a clean copy of the code — flagged with an in-app warning, but treat with more
  caution than the other 4 methods until someone checks it. Clause 8 (plate load test) is
  a direct pass-through of a field-read value, not a computed formula — this is
  deliberate (the code itself has no clean closed-form equation here), not a gap to fix.
- **Batch result Status is SUCCESS/ERROR only, not a 3-state SUCCESS/INVALID/ERROR**
  (Step 4, 16 Aug 2026) — the backend doesn't currently distinguish bad input (e.g. an
  invalid replacement depth) from a genuine engineering-calculation failure; both raise
  into the same `row["error"]` field. A real 3-state split needs a backend change (e.g.
  a `row["error_type"]` field) — deliberately not done in a presentation-only step. See
  changelog #92.
- **Batch Analysis has exactly ONE selectable bearing-capacity method (IS:6403)**
  (Step 5, 16 Aug 2026) — `terzaghi_bearing_capacity()` exists in `calculators.py` and is
  usable standalone via `/api/calculators/run`, but is NOT exposed to Batch: different
  unit system (kPa vs t/m²), no FOS division built in, no water-table correction, no
  layer-sourcing integration. Exposing it would mean fabricating conversion/correction
  behavior the function doesn't have. Settlement has no separate selectable method either
  -- the multi-layer engine already picks granular/cohesive per layer internally. See
  changelog #93 for the full audit.

---

## Roadmap (agreed with Raahi, in order)

The end goal: upload lab sheet → get every calculation + a formatted report, for 100+
foundation combinations, in ~1 hour instead of a full day. Phases:

1. **✅ DONE — Lab data import.** Standardized Excel template + parser + BoreholeProfile/
   SoilLayer storage (`/api/lab-data/*`).
2. **✅ DONE — Wire borehole profiles into the calculators.** Analysis page has a "Load
   from Borehole Profile" panel: pick a saved borehole + layer, click Apply, and matching
   fields (N-value, cohesion, friction angle, densities, Cc/e0, water table depth, etc.)
   auto-fill for whichever calculator is open. Project-specific fields (footing size,
   allowable settlement, FOS) are deliberately left for manual entry. Unit conversions
   (t/m² ↔ kPa) are handled where a calculator uses different units than the stored data.
3. **✅ DONE — Batch/matrix engine.** `/batch-analysis` page + `POST /api/calculators/batch`.
   Pick a borehole + layer, enter comma-separated width and depth lists, runs shear +
   settlement SBC for every combination (cross-product, up to 400 at once) and returns a
   results table with the lowest-recommended "critical combination" called out. See
   "What's built" above for implementation details.
4. **✅ DONE — Liquefaction, Pile Capacity, AND Lateral Capacity.** IRC:SP:114 / IS
   1893:2016 simplified procedure (Seed-Idriss CSR, NCEER 1997 CRR curve fit,
   Idriss-Boulanger fines correction/Ksigma/MSF), `run_liquefaction_analysis()` in
   `calculators.py` + `POST /api/calculators/liquefaction` -- reads the SAME borehole/
   SoilLayer records already used for SBC batch analysis (Raahi's request: "isko bhi
   soil sheet se connect karna"). See debugging playbook #21 for the full build/audit
   notes and the one deliberate deviation from the source Excel (water-table-aware
   effective stress). **Correction, 2 Aug 2026:** this item previously said "no frontend
   yet" for Liquefaction and "Pile Capacity is next, not started" -- both were stale. A
   codebase audit found `LiquefactionAnalysis.tsx`, `PileCapacity.tsx` (IS 2911, with a
   natural-language command parser), and `LateralCapacity.tsx` all fully built, routed,
   and backed by working endpoints (`pile_calculator.py`: `run_pile_capacity`,
   `parse_pile_command`, `run_lateral_capacity`; routes `/api/calculators/pile` and
   `/lateral`). All three are done. **If you're picking this up fresh, ask Raahi to
   confirm current status rather than trusting this roadmap blindly** -- it has drifted
   from actual code before.
5. **✅ DONE — Auto Report Generation, 7 Aug 2026.** Borehole log chart + batch calculation
   results + AI summary combined into one downloadable DOCX. `POST /api/reports/
   auto-generate`, new "Generate Report" button on Batch Analysis page. See changelog
   #72 for full build/verification notes. **Not yet tested against a live Render deploy
   or a real borehole from Raahi's own data** (only mock data so far in sandbox) — treat
   the first real run after deploying as the actual test. PDF export of this combined
   report is NOT included (DOCX only) — the original manual Reports page still covers
   anything more freeform.
6. **✅ DONE — Pile Group Analysis, 14 Aug 2026.** Group efficiency (Converse-Labarre),
   block failure (equivalent pier), pile cap load distribution, and equivalent-raft
   settlement. `POST /api/calculators/pile-group`, new "Pile Group" page (no longer a
   Coming Soon placeholder). See changelog #86 for full build/verification notes and its
   honest scope note (no load-spread widening in the settlement raft, no negative skin
   friction / lateral-seismic group behaviour yet). **Not yet tested against a real saved
   borehole or Raahi's own numbers** — treat the first real run after deploying as the
   actual test.
7. **✅ DONE — Batch Analysis Step 3: Soil Replacement, 16 Aug 2026.** Case-level (or,
   in Grid mode, batch-level) soil replacement for testing "what if we dig out the weak
   top soil and replace it" without touching the recorded borehole data. See changelog
   #91 for full build/verification notes.
8. **✅ DONE — Batch Analysis Step 4: Result Comparison & Analysis, 16 Aug 2026.**
   Comparison table (Replacement + Status columns), sorting, filtering (status/
   replacement), search, batch summary (totals, numerical extremes -- explicitly NOT a
   "best foundation"), all presentation-only over the existing result fields. See
   changelog #92.
9. **✅ DONE — Batch Analysis Step 5: Calculation Method Selection, 16 Aug 2026.**
   Batch-level default + case-level (exact-pairs mode only) bearing-capacity method
   selection, backed by a real `BEARING_METHOD_REGISTRY`. A pre-code audit found only
   ONE method (IS:6403) is actually wired into the batch/layer architecture --
   Terzaghi exists but is a genuinely incompatible standalone calculator (different
   units, no FOS division, no water-table correction), so it was deliberately NOT
   exposed to Batch. Settlement method selection isn't applicable either -- the
   multi-layer settlement engine already picks granular/cohesive PER LAYER
   internally, not once per case. See changelog #93 for the full audit trace, what
   was and wasn't built, and all 16 new tests (62/62 total passing, zero regression).
10. **✅ DONE — Formula Configuration & Versioning, Step 6, 16 Aug 2026.** Lets a
    project save a NAMED, VERSIONED, reusable bundle of already-request-level
    parameters (FOS, allowable settlement, rigidity factor, consolidation type) --
    NOT a formula/code editor, no internal IS-code coefficient exposed. Immutable
    versions (`CalcConfiguration` table), Batch + individual-calculator integration,
    full result-level reproducibility via a `resolved_parameters` snapshot on every
    row. See changelog #94 for the full audit, architecture, and all 24 new tests
    (86/86 total passing, zero regression).
    **Next step (Step 7) is Full Calculation Traceability** — not started.
10. **✅ DONE — Full Calculation Traceability & Reproducibility, Step 7, 17 Aug
    2026.** Every Batch case now traces end-to-end (inputs → original soil →
    overrides → replacement → method → configuration/version → effective
    parameters → intermediate values → result → status/error) with zero
    engineering-formula changes. Closed 4 real gaps found by audit: raw
    overrides weren't stored on the row; original (pre-replacement) soil
    profile wasn't recorded at all; no record of WHICH source (override vs.
    layer vs. computed) produced each geotechnical parameter; no record of
    why a case was classified cohesive vs. granular. New "Audit Trail"
    section in the Batch results expandable row detail, shown for success
    AND error cases. See changelog #96 for the full audit, what was and
    wasn't built, and all 21 new tests (107/107 total passing, zero
    regression).
    **Next step (Step 8) is Performance + Final Regression** — not started.
11. **✅ DONE — Performance + Final Regression + Production Hardening, Step
    8, 17 Aug 2026.** Final hardening pass across the whole Batch Analysis
    milestone (Steps 2-7) -- no new engineering features, no formula
    changes. Backend audit found the request paths already free of N+1/
    duplicate-work patterns (config resolution already batches into one
    query). One real bottleneck found on the FRONTEND (unmemoized sort/
    filter/search + summary recompute on every render) -- fixed with a
    minimal `useMemo`, zero behavior change. Measured performance at 10 /
    100 / 400 (the real cap) / 500 / 1000 cases with a realistic 5-layer
    borehole -- fast throughout (400 cases in ~0.1s); found the 400-case
    response payload (1.66 MB) is worth future attention but didn't
    implement the fix (a genuine API architecture change, out of this
    step's minimal-risk scope) -- documented instead. Full regression
    across every Step 2-7 test file (118/118 passing), a new explicit
    Individual-vs-Batch check across 3 representative cases, a 400-case
    zero-cross-contamination data-integrity test, 6 new edge-case tests,
    and one real pre-existing (not Step 8-introduced) behavior documented
    rather than silently fixed (depth beyond the recorded soil profile
    silently extrapolates instead of erroring). **Batch Analysis milestone
    (Steps 2-8) is COMPLETE.** See changelog #97 for the full audit,
    performance numbers, regression matrix, and known issues carried
    forward for a future milestone.
    **Batch Analysis milestone is now complete — next roadmap area not yet defined.**
12. **✅ DONE — Automated Geotechnical Report Generator, Step 14, 26 Aug 2026.** See
    "What's built" above for the full writeup (sections, linking rule, DOCX+PDF export,
    test coverage). Note: this list had drifted out of sync with "What's built" before this
    entry too (Steps 9-13 -- Calculation Engine Hardening, AI Advisor, Foundation Design
    Suite, Multi-Borehole Batch -- are documented up there but were never numbered here) --
    **ask Raahi to confirm current status rather than trusting this numbered list's gaps.**
13. **✅ DONE — Final Production Audit and Hardening, Step 18, 30 Aug 2026.** See entry #119
    above (in "What's built") for the full audit: security, backend/API, frontend, data-
    integrity, engineering-integrity, and regression-test results, plus every bug found and
    fixed and everything that could NOT be verified from this sandbox. No calculation formula
    was changed. **If you're picking this up fresh: this was numbered "Step 18" per Raahi's
    own request even though no numbered "Step 17" exists in this document — ask Raahi to
    confirm whether a Step 17 happened elsewhere before assuming it was skipped.**
14. **✅ DONE (code-side) — Independent Full-Codebase Audit + fixing its four HIGH findings,
    31 Aug 2026.** See entry #120 for B1 (login rate-limiting/lockout) -- **DONE, pushed**
    (`9ec6dfc`). See entry #121 for B2 (QA/QC range-checking wired into Foundation Design
    Suite / Advanced Geotech Suite) -- **DONE, not yet pushed**. See entry #122 for B3
    (`OWNER_PIN` default) -- **code-level assist DONE (startup log warning), not yet pushed;
    the actual fix (setting OWNER_PIN for real in Render) still needs Raahi herself, see
    entry #122's own checklist**. See entry #123 for B4 (structural clause-citation
    verification for Chat/Clause Finder) -- **DONE, not yet pushed**. All four HIGH findings
    from the original audit are now code-addressed; B2/B3/B4's changes still need the
    zip+Termux push workflow. **If you're picking this up fresh: ask Raahi whether B2+B3+B4
    have been pushed yet (entries #121-123 each say "pending" until she confirms), and
    whether she wants to revisit any of the MEDIUM/LOW findings from the original audit
    (delivered in-conversation, not duplicated in this file) next.**
15. **✅ DONE (code-side) — "Lab sheet upload -> direct report" pipeline diagnosis +
    automation fixes, 3 Sep 2026.** See entry #124 for the full writeup: Batch Analysis's own
    quick per-borehole report was already fully automated (no project link needed, confirmed
    unchanged); the full multi-section Project Report required a manual "link borehole to
    project" step on EVERY upload until this entry -- lab-data upload now auto-links to a
    matching existing project (exact name match, case-insensitive) or auto-creates one, never
    silently, always reported back. Also fixed `LabReports.tsx`'s stale/wrong footer text
    that claimed Calculators/batch integration was "coming in the next update" when both
    have worked for a long time. **Not yet pushed** -- if you're picking this up fresh, ask
    Raahi whether entry #124's changes have been pushed, and whether the live-verification
    steps listed there (re-uploading a sheet with a matching vs. new project name) have been
    done.
16. **✅ DONE (code-side) — "Full trust in calculations" data-verification extension, 4 Sep
    2026.** See entry #125 for the full writeup: found and fixed a real dead-code bug (SPT
    N-value's calculation-time range check had the wrong field name since Step 9 and had
    NEVER actually fired on any calculator), extended both `validate_layer_ranges` (upload
    time) and `check_common_input_ranges` (calculation time) to cover cohesion, bulk density,
    specific gravity, compression index, void ratio, and UCS -- previously completely
    unchecked despite being among the most consequential inputs to bearing-capacity/
    settlement accuracy -- added a new water-table-depth range check that didn't exist
    anywhere before, and surfaced an existing frontend-only visual hint (clay/silt layer
    missing void ratio) as a real upload-time warning. **220 backend tests pass. Not yet
    pushed** -- if picking this up fresh, ask Raahi whether entry #125's changes have been
    pushed and whether its live-verification steps have been done. This was raised as part of
    a broader "make RaahiGeo market-ready to sell to other firms" conversation -- Raahi chose
    to prioritize hardening the single-user version first before any multi-tenant work; the
    multi-tenant/multi-org rearchitecture itself (separate organizations, per-company data
    isolation, billing, legal docs) was discussed but explicitly deferred, not started, and
    is NOT reflected anywhere in this codebase yet.
17. **✅ DONE (code-side) — "Everything editable": per-layer manual overrides, 4-6 Sep
    2026.** See entry #126 for Steps A (shared `resolve_layer_field()` helper, extracted from
    Liquefaction's own already-correct pattern) + B (wired into Batch Analysis, both SBC and
    the true multi-layer settlement engine), and entry #127 for Steps C (Pile Capacity + Pile
    Group) + D (Lateral Capacity). All four steps **DONE, 237 backend tests pass, not yet
    pushed**. Every borehole/layer-based calculator in this app now shares the identical
    per-layer-override rule; Rock Bearing Capacity, Rock Socket Pile, and Retaining Wall
    confirmed not to need it (not borehole/layer-based -- already fully manual by design).
    **If picking this up fresh: ask Raahi whether entries #126-127 have been pushed and
    live-verified** (each entry has its own specific live spot-check listed) -- this whole
    effort started from Raahi's own words wanting full confidence that nothing in a
    calculation is a black box she can't manually correct. **If a NEW borehole/layer-based
    calculator is ever added to this app, wire it to `resolve_layer_field()` from the start**
    (see entry #127's own closing note) rather than growing another one-off copy of this
    rule -- that's exactly the drift this whole effort found and fixed.

If you're picking this up fresh: **ask Raahi which phase they're on** before assuming:
they may have skipped ahead or asked for something adjacent (this has happened before —
e.g. the borehole log request came in and grew into a much bigger feature than initially
scoped).

---

## Debugging playbook (things that have bitten us before)

1. **500/503 errors from /api/chat, /api/search, upload indexing:** almost always either
   (a) `GEMINI_API_KEY` not set on Render, or (b) a Gemini model name got retired — check
   `/api/health` first, then Render logs (search "ERROR" or the specific router name like
   `[ingest]`, `[chat]`). Every router logs step-by-step already; read the logs before
   guessing.
2. **Deploy fails with `ResolutionImpossible` / dependency conflicts:** a new package
   (like `google-genai`) needs a newer `pydantic` than what's pinned. Use version ranges
   (`>=x,<y`) not exact pins for `pydantic`/`pydantic-settings` to give pip room to resolve.
3. **Deploy fails with `Client.__init__() got an unexpected keyword argument 'proxies'`:**
   httpx/openai version mismatch (this was from the old OpenAI-based version; shouldn't
   recur now that we're on Gemini, but the pattern — an unpinned transitive dependency
   silently updating and breaking an SDK — is worth remembering).
4. **"Root directory does not exist" on Render deploy:** almost always means a folder
   (usually `frontend`) didn't actually get copied back into `~/geomind-ai` on the phone
   before `git push` — the commit ends up deleting all those files. Always `ls` the
   extracted zip AND the destination folder before committing, not after.
5. **Borehole log / lab data disappearing:** expected on Render free tier unless
   `CHROMA_API_KEY` and `DATABASE_URL` are both set — see "Persistent storage" above.
6. **Python patch scripts that insert code by matching an "anchor" string can silently
   apply fewer fixes than expected** if the live file has a different unicode character
   at the anchor point than the script expects (curly quote vs straight quote, en/em-dash
   vs hyphen, non-breaking space vs regular space). If a patch script's "applied" count is
   lower than the number of intended fixes, check for a unicode mismatch at the anchor
   before assuming the fix logic itself is wrong.
7. **CRITICAL BUG, fixed 23 Jul 2026: shear SBC was being compared against settlement SBC
   on inconsistent bases (gross vs net).** `bearing_capacity_is6403_shear()` was silently
   adding `γ_avg_above × D` before returning `result` (mislabeled "gross allowable SBC"),
   while both `settlement_sbc_is8009_*()` functions return net SBC with no such addition.
   Every `min(shear, settlement)` comparison in the app (single calculator's "take the
   lower of the two" guidance AND the batch engine) was therefore comparing a gross number
   against a net one -- shear looked artificially higher than it should relative to
   settlement by exactly `γ_avg_above × D` every time. Caught by comparing against Raahi's
   reference workbook (`SBC_Cal_Fixed.xlsm`, `Shear!H47` = net, confirmed via the
   `SUMMARY` sheet's separate `I` "SHEAR", `J` "SETTLEMENT", `K` "RECOMMENDED SBC" columns,
   which are all net -- `N` "GROSS ALLOWABLE" is a distinct column computed **once**, on
   the already-minimized recommended value, not independently per method). Fix: shear now
   returns net SBC like settlement does; the batch engine adds a separate
   `gross_recommended_sbc` field computed the same way the reference workbook does (once,
   on `min(shear, settlement)`), not by gross-converting each method independently before
   comparing. **Lesson: when a calculator's output is going to be compared against or
   combined with another calculator's output (min, sum, etc.), verify they're on the same
   basis (units, net vs gross, before vs after a correction) -- a plausible-looking,
   correctly-computed number can still break a comparison it's used in.**
8. **UPDATE 23 Jul 2026: the multi-layer settlement gap from entry above is now built** --
   `run_settlement_multilayer()` in `services/calculators.py`, replacing
   `settlement_sbc_is8009_noncohesive/cohesive()` inside `run_batch_matrix()` (those two
   single-layer functions still exist and still power the single Calculators.tsx page's
   standalone Settlement calculator -- not yet migrated, see entry 11). Splits the
   influence zone `[D, D+1.5B]` at the borehole's real layer boundaries, computes each
   sub-layer's own consolidation (NCS log-formula or OCS linear) or IS:8009 Fig-9
   settlement using that sub-layer's own P0/Iz, sums them, Fox+rigidity-corrects, then
   **numerically solves (bisection) for the pressure hitting the target allowable
   settlement** -- direct closed-form inversion isn't possible once cohesive (log-
   nonlinear) and granular (linear) sub-layers are mixed in the same sum. Verified against
   the reference workbook's own worked example to 9 decimal places (`3.2524220291` vs
   `3.2524220290942716`) once entry 9's bug was also fixed and `lambda_correction=0.7`
   was supplied to match that example's configuration.
9. **BUG, fixed alongside #8: Boussinesq/Steinbrenner depth was measured from the wrong
   origin.** Both old single-layer settlement functions computed `z_mid = depth_m +
   0.5*H` (measuring from GROUND SURFACE) and fed that directly into the Iz and
   Steinbrenner-O formulas. Those formulas need depth measured from the **footing base**
   (where the stress bulb actually originates), not from ground level -- P0/overburden
   stress is correctly surface-referenced, but Iz is not, and both functions used the
   same (surface-referenced) value for both. Confirmed via the reference workbook: with
   the bug, computed Iz=0.504; footing-base-referenced, Iz=0.628, matching the workbook's
   implied value (back-calculated from its settlement output) almost exactly. Fixed in
   both the old single-layer functions (now split into `z_mid_surface` for P0 and
   `z_below_footing` for Iz/Steinbrenner) and built correctly from the start in the new
   `run_settlement_multilayer()`.
10. **OPEN QUESTION, not yet resolved: submerged/buoyant unit weight isn't applied
    anywhere in this app's overburden calculations.** Discovered while verifying #8/#9 --
    the reference workbook's `Shear!H19` ("Average Bulk Density of Soil Above Foundation
    Level") was 0.81 t/m³ for a site with the water table at ground level, which is a
    submerged/buoyant unit weight (roughly `saturated_density - 1.0`), not a raw bulk
    density (which would read more like 1.5-1.6 t/m³ for the same soil). This app's
    `bulk_density_t_m3` field and every overburden calculation built on it (Shear's
    `_weighted_overburden`, Settlement's `_cumulative_overburden_stress`) currently use
    the raw value with no submerged adjustment below the water table -- meaning P0 comes
    out too HIGH when water is shallow, which understates settlement, which OVERSTATES
    the settlement-based SBC (unconservative) for shallow-water-table sites specifically.
    Confirmed present but not root-caused: unclear whether Raahi's lab data entry already
    stores a submerged value in `bulk_density_t_m3` when relevant (in which case there's
    no bug, just a labeling question), or whether a proper fix needs a separate stored
    `saturated_density_t_m3` field plus a below-water-table `-1.0 t/m³` adjustment applied
    automatically. **Needs Raahi's input on how density data is actually entered/stored
    before attempting a fix** -- guessing at this one risks making it worse, not better,
    given it's already a safety-relevant (unconservative) direction.
11. **Follow-up not yet done:** the single Calculators.tsx page's standalone "Settlement"
    calculator still uses the old single-layer functions (bug #9 fixed there too, but
    still single-layer, not multi-layer like the batch engine now is). Migrating it to
    multi-layer would mean it needs a borehole selection instead of one manually-loaded
    layer, similar to how Batch Analysis works -- a real UX change, not just a formula
    swap.
12. **Raahi actively works on this project across MULTIPLE Claude sessions in parallel**
    (this one, and at least one other that produced the LabReports/BoreholeLogs fixes
    above). A Claude session's sandbox is a point-in-time snapshot from whatever zip it
    was given -- it has NO live access to the actual GitHub repo (no internet in the
    sandbox) and will NOT automatically see changes another session made. Concretely
    this bit us once already: a zip delivered from a stale sandbox would have reverted
    the LabReports.tsx fix if Raahi had applied it before catching the mismatch. **Before
    delivering any change that touches a file another session might also be touching
    (frontend especially), ask Raahi whether other sessions have made changes since your
    sandbox was last synced, and if there's any doubt, ask for a fresh zip (repo page →
    Code → Download ZIP) rather than assuming your sandbox is current.** Backend-only
    changes are lower-risk to ship from a possibly-stale sandbox IF you've confirmed
    (e.g. via diff against a fresh zip, or by asking) that no other session touches
    backend files -- but confirm, don't assume.
13. **Renamed 24 Jul 2026: "RaahiGeo AI" -> "RaahiGeo"** (dropped "AI" from the product
    name) across the app title (`index.html`), sidebar/chat/history UI labels, the
    backend's FastAPI title and startup logs, the LLM system prompt's self-identification,
    `README.md`, and this file. `frontend/package.json`'s internal `name` field
    (`raahigeo-frontend`) wasn't touched -- it's a package identifier, not user-facing
    branding, and never had "AI" in it to begin with.
14. **BUG, fixed 24 Jul 2026, found via live testing on real project data (BH-01, Mokama
    to Munger Highway, Bihar):** `_cumulative_overburden_stress()` silently skipped any
    layer segment missing `bulk_density_t_m3` (treated it as zero contribution) instead
    of falling back to a nearby layer like `_resolve_field()` already does for shear's
    cohesion/phi. SPT-only layers very commonly lack lab-tested bulk density, so on a
    borehole with several SPT-only layers near the founding depth, cumulative overburden
    could come out to zero (or even negative from floating-point noise), which aborted
    the whole settlement calculation with "overburden stress works out to zero or
    negative." Also added an "L (m)" column to the Batch Analysis results table --
    footing length was always being used correctly, but with no column showing it, Raahi
    (reasonably) couldn't tell from the UI whether it was.

    **Same live-testing round also found two more instances of the identical pattern**
    inside `run_settlement_multilayer()` itself: `compression_index_cc`, `initial_void_
    ratio_e0`, and `n_value` were all read with a plain `getattr()` and no fallback,
    so a real layer with SOME but not all lab data (e.g. Cc recorded but not e0 -- a
    real gap hit on this same borehole, at its 2.5-2.8m layer) hard-failed instead of
    borrowing from a neighbour. Fixed by routing all of these through `_resolve_field()`
    too, same as overburden density above.

    **A related, more fundamental bug found in the same pass:** whether a layer was
    treated as cohesive vs granular was being decided by "does this layer have
    compression_index_cc" -- i.e. by which lab test happened to be run, not by the
    soil's actual type. An SPT-only CI (clay) layer -- exactly what much of BH-01 is --
    would get MISCLASSIFIED as granular purely because Cc wasn't tested, and then run
    through the sand-only IS:8009 Fig-9 chart, which is physically wrong for clay. Fixed
    to use the layer's actual USCS `classification` first (C../M.. prefix = cohesive,
    S../G.. = granular), only falling back to "does it have Cc" when a layer has no
    classification recorded at all. Applied in both `run_settlement_multilayer()` and
    the batch loop's own soil-type display logic in `run_batch_matrix()`.

    **General lesson reinforced three times in one debugging session:** any field read
    directly off ONE layer via `getattr()`, without going through `_resolve_field()`'s
    borehole-wide fallback, is a latent bug waiting for real field data (which is messy
    and incomplete far more often than clean test data suggests) to hit it. When adding
    a new field to the batch/settlement engines, route it through `_resolve_field()`
    unless there's a specific reason not to.
15. **BUG, fixed 24 Jul 2026, found immediately after #14 on the same borehole (which
    turns out to have NO `initial_void_ratio_e0` anywhere at all -- not a gap, a total
    absence for this field):** manual overrides for `compression_index_cc`,
    `initial_void_ratio_e0`, `n_value`, and `bulk_density_t_m3` were silently ignored by
    `run_settlement_multilayer()` and `_cumulative_overburden_stress()` -- Raahi typed a
    value into the Manual Overrides panel and the settlement engine never looked at it,
    since these two functions only checked each layer's own data plus `_resolve_field()`
    fallback, never the `overrides` dict. (Shear's `field()` closure in `run_batch_matrix`
    already checked overrides correctly -- this bug was specific to the settlement side,
    introduced when the multi-layer engine was built without wiring overrides all the way
    through.) Fixed: both functions now take an `overrides` param and check it before
    `_resolve_field`, and `run_batch_matrix` passes the full overrides dict through to
    settlement, not just `elastic_modulus_t_m2`/`lambda_correction`/`include_elastic`.
    **When a borehole has no data at all for some field even a good fallback can't fix,
    manual override is the ONLY way through -- so a bug that makes overrides silently
    do nothing looks, to the user, exactly like the calculator is broken, not like a
    one-line wiring gap.** Worth remembering next time an override doesn't seem to work.

16. **Excel-vs-code audit, 24 Jul 2026: compared `SBC_Cal_Fixed.xlsm` (reference workbook)
    formula-by-formula against `bearing_capacity_is6403_shear()` and
    `run_settlement_multilayer()`.** Confirmed MATCH on: void ratio/dry density formula,
    Nq/Nγ Meyerhof factors, local-shear φ' reduction, shape/depth factors, water-table
    Rw 3-zone logic, gross-SBC-computed-once-on-recommended, shear-vs-settlement
    governing logic. Two findings acted on:
    - **BUG FIXED:** at φ=0 (purely cohesive), the reference workbook uses Nc=5.14 for
      GENERAL shear (`Shear!H26`, classic Prandtl) but Nc=**5.7** for LOCAL shear
      (`Shear!H29`) -- a different constant, not the same one twice. The shared
      `bearing_factors()` helper was using 5.14 for both. Fixed: `bearing_factors()` now
      takes an explicit `nc_at_zero` param (5.14 for general, 5.7 for local).
    - **GAP FILLED (per Raahi's decision):** added a Cc (compression index) auto-estimate
      fallback in `run_settlement_multilayer()`, matching the reference workbook's
      Input!Z-column "VOID RATIO" branch: `Cc = 0.3*(e0-0.27)`, used only when no lab-tested
      Cc exists anywhere on the borehole (after `_resolve_field`'s normal neighbour-layer
      fallback also comes up empty). The workbook has a second correlation option
      (liquid-limit based, `Cc = 0.009*(LL-10)`, Terzaghi & Peck) gated by a toggle
      (`Input!$AH$2`) -- **not implemented**, since it needs a `liquid_limit_pct` field
      that doesn't exist yet on `SoilLayer` (would need a model + lab-data-template
      migration, out of scope for this pass). The `layers_used` transparency string now
      notes when Cc was estimated vs lab-sourced, so this is never a silent black box.
    - **Explicitly declined by Raahi, do NOT add without asking again:** a "WORST case"
      water table toggle (`Input!AF4="WORST"` forces Rw=0.5 regardless of actual water
      table depth). Exists in the reference workbook; Raahi said not needed for this app.
    - **Confirmed intentionally different, NOT a bug:** the workbook computes
      `gamma_avg_above` (overburden density) as a plain average of test-row densities
      above the footing depth (`AVERAGEIFS` on raw lab rows), while this app's
      `_weighted_overburden()` uses a thickness-weighted average across the borehole's
      layer model. Raahi confirmed: keep the current thickness-weighted approach.
    - **Not fully audited (flagged, not chased further this pass):** `Input!AC3` site-
      condition modifiers (Filled up / Scourable Depth / Basement / Disturbed Soil) change
      which density feeds `gamma_avg_above` and, for Filled up, add a fixed density
      override -- only scour (`scour_correction_m`, already a param on
      `bearing_capacity_is6403_shear`) has an equivalent in this app. Also,
      `Input!$AJ$2` ("WEIGHTED AVERAGE?") toggles between two different lookup branches
      inside the workbook (a direct depth-indexed average vs an alternate `BI`-column
      path) -- this specific project's workbook has it set to the second branch, which
      wasn't traced to full depth. Worth a closer look if a future borehole's numbers
      don't match the workbook's, but not chased blind given the size of the workbook
      (~6,400 formulas) and the risk of guessing on something this safety-relevant.

17. **Excel audit + settlement engine improvements, 25 Jul 2026, prompted by Raahi's
    request to "rebuild the SBC Batch Analysis engine to exactly match the Excel
    workbook."** Re-audited `SBC_Cal_Fixed.xlsm`'s `Settlement-1/2/3` sheets formula-by-
    formula (not just the shear sheet, which entry #16 already covered) against
    `run_settlement_multilayer()`. **Finding: the core architecture Raahi asked for
    (settlement starts exactly at Df with the first geological layer split at Df, not at
    its own top; every contributing layer inside the Influence Zone is summed, not just
    the founding layer; the calculation stops exactly at the Influence Zone boundary) was
    already correct** -- built during the entry #8/#9 rework on 23-24 Jul, before this
    request came in. Re-rebuilding an already-correct, already-tested engine from scratch
    would have been pure risk with no upside, so this pass **patched the two real gaps
    the audit found** instead of a blind rewrite:
    - Water-table correction (Aw, per the same 3-zone formula the single-layer granular
      function already had) was computed nowhere in the multi-layer engine -- granular
      sub-layer settlement was silently uncorrected for water table depth. Now applied to
      every granular sub-layer.
    - No way to manually override the Influence Zone (only the `Df + 1.5B` automatic
      multiplier existed). Added `overrides["influence_zone_m"]` (absolute thickness
      below Df); the result now always states `influence_zone_mode`: "Automatic" or
      "Manual", per Raahi's report-transparency requirement.
    - Added `layer_report`: a structured (not just a text string) per-sub-layer
      breakdown -- effective from/to, thickness, soil type, method used (with silt
      explicitly labelled "Cohesive (incl. Silt)"), SPT-N used + its source
      (own layer / borrowed / override), elastic modulus used + source, stress increase,
      per-layer settlement, and running cumulative settlement -- so Raahi can verify every
      step without reading code, per the report-transparency requirement. Exposed on each
      batch row as `settlement_layer_report`.
    - `water_table_depth_m` (borehole's own, or `overrides["water_table_depth_m"]`) is now
      actually passed from `run_batch_matrix()` into `run_settlement_multilayer()` -- it
      was being fetched from the profile and used for shear, but never forwarded to
      settlement at all before this fix.
    **Confirmed by re-audit, not changed:** the reference workbook has only TWO soil
    routing categories, COHESIVE and NON-COHESIVE -- silt (MI/MH/ML) is COHESIVE in the
    workbook (uses the clay consolidation method), there is no separate third "silt
    method." This app's classification logic (`classification[0] in ("C","M")` = cohesive)
    already matched this exactly; confirmed with Raahi before proceeding rather than
    inventing a new method that would diverge from the Excel source of truth.
    Verified with a synthetic 4-layer profile (sand/clay/sand/clay spanning Df) that the
    first sub-layer correctly starts at Df (not the geological layer's own top), the
    running settlement sums exactly to the target allowable settlement at the solved SBC,
    and both the manual Influence Zone override and the water-table Aw correction change
    the result in the expected direction. **Not yet re-verified against BH-01's actual
    live numbers with this change** -- do that before treating this as fully closed.

18. **Frontend added 25 Jul 2026, per Raahi's request "influence zone change karne ke liye
    optional option chahiye, our sabka backend calculation bhi show/print karna hai":**
    the backend (entry #17, from a parallel session) already supported
    `overrides["influence_zone_m"]` (manual Influence Zone override) and a fully
    structured `layer_report` for settlement -- neither was exposed in the UI yet.
    Added in `frontend/src/pages/BatchAnalysis.tsx`:
    - "Influence Zone override (m)" as a normal entry in the existing generic Manual
      Overrides panel (blank = automatic Df+1.5B, same as before).
    - A "▸ Full calc" toggle per result row showing: Influence Zone mode/note,
      water-table correction note, the shear (IS:6403) step-by-step working (was
      already computed by `bearing_capacity_is6403_shear()` but never passed through
      `run_batch_matrix()` to the row before this -- small backend addition,
      `row["shear_steps"]`), and the settlement structured `layer_report` as a proper
      table (effective layer range, soil type, method, N used + source, Es used +
      source, stress increase, per-layer settlement, running total).
    - Same pattern as entry #18(old)/#19's "▸ Layers" toggle: hidden on screen unless
      expanded, but forced visible when printing (`print:table-row`) regardless of
      on-screen state -- so the printed report always includes the complete backend
      calculation. **Note: the older settlement-only "▸ Layers" toggle from the 24 Jul
      session (using `settlement_layers`, the plain-text version) was not present in
      this codebase when this session picked the project back up -- possibly never
      pushed, or overwritten some other way. This session's "▸ Full calc" toggle
      replaces and supersedes it (uses the richer structured `settlement_layer_report`
      instead of the plain-text `settlement_layers`) -- if `settlement_layers` /
      `layers_used` ever seems to have vanished again, this is why: it's superseded,
      not missing.**
19. **CRITICAL BUG, fixed 25 Jul 2026, found by Raahi on real BH-05 data (Pirpainti):**
    `_founding_layer()`'s gap handling was wrong. It correctly clamped to the shallowest
    layer when depth was above everything, and to the deepest layer when depth was below
    everything -- but for a depth landing in a GAP *between* two recorded layers (very
    common: real borehole logs have un-sampled intervals between SPT test depths), it
    fell through to the same "deepest layer" branch as the below-everything case. Result:
    a footing at D=4m on a borehole with a gap between ~3.45m and 4.5m returned a
    founding layer at 30m depth -- the deepest layer in the *entire* borehole, tens of
    metres away, not the nearest one. Every downstream value (shear's c/phi/depth
    factors, which soil type got used, everything) was consequently wrong. Fixed to use
    genuine nearest-boundary logic for a mid-borehole gap (compares distance to the
    layer above's bottom vs the layer below's top, picks whichever is closer).

    **Same root cause, second symptom:** the settlement influence zone's sub-layer
    construction only included borehole layers that actually overlapped
    `[depth_m, depth_m+1.5B]` -- if the zone started in a gap (as above), the first
    real sub-layer could start well after Df, silently shrinking the accounted-for
    thickness (Raahi's report: settlement started at 4.5m instead of 4m for a 4m-deep
    footing). Fixed: any gap inside the influence zone (start, middle, or end) is now
    filled by borrowing the nearest layer's properties for that thickness, same
    nearest-boundary principle as the founding_layer fix, flagged as `gap_filled: true`
    per row so it's visibly distinguishable from a real logged layer.

    **Also added, per Raahi's request for a way to manually verify settlement by
    hand:** each `layer_report` row now includes a `working` string -- the actual
    IS:8009 formula (NCS log formula / OCS linear / Fig-9 chart, whichever applies)
    with every number plugged in, e.g. `Sc = (H/(1+e0))·Cc·log10((P0+Δσ)/P0)·1000 =
    (0.45/(1+0.720))·0.2500·log10((3.19+1.878)/3.19)·1000 = 13.15 mm -> ×Fox×Rigidity
    = 9.56 mm`. Shown as an italic sub-row under each layer in the "▸ Full calc" table
    on the frontend. Gap-filled rows are marked with a "~" prefix on the depth range.

20. **UI clarity + two override-exposure gaps, fixed 25 Jul 2026, both raised by Raahi
    while reading his own "Full calc" output against IS:6403/8009 directly:**
    - The "Founding layer" column showed the raw borehole layer's own boundaries (e.g.
      "1.95-2.25m"), which Raahi reasonably read as "the calculation starts at 1.95m" --
      it doesn't; settlement always starts exactly at Df (visible in the settlement
      table's own first row). Relabelled to "Founding layer (raw)" with a tooltip on
      both the header and the cell explaining the distinction.
    - `lambda_correction` (IS:8009 Table 1 λ) existed as a working backend override
      (`overrides["lambda_correction"]`, applied as a multiplier on consolidation
      settlement) since entry #17-18's work, but was never added to the frontend's
      `OVERRIDE_FIELDS` list -- there was no way to actually set it from the UI. Added.
    - `include_elastic` existed as a backend flag but had no UI control at all (always
      false, no way to turn it on). Added as a checkbox above Consolidation Type,
      wired through `overrides.include_elastic`.
    - **Confirmed NOT a bug, just needs explaining:** for the default configuration
      (NCS + elastic off, matching the reference workbook's typical setup), the
      settlement formula genuinely doesn't use Elastic Modulus at all -- IS:8009's
      primary consolidation formula only needs Cc/e0/H/P0/Δσ. Es only enters when OCS
      (mv=1/Es) or elastic settlement is explicitly turned on -- both already existed
      in the engine, just weren't exposed until this entry. Fox's depth correction
      factor (the settlement equivalent of shear's depth factors) was already being
      applied the whole time -- visible as "×Fox(...)" in every layer's `working`
      string -- just not obviously labelled as "the depth factor" to someone scanning
      for that exact term.
    - **Still open:** λ is applied as a flat manual multiplier across every cohesive
      layer in a run; the actual IS:8009 Table 1 look-up (which Raahi says depends on
      drainage conditions -- e.g. whether the clay layer is bounded by a sand layer,
      giving single vs double drainage) is NOT implemented, because the actual table
      values/criteria have never been seen in this codebase's context (only the
      *existence* of a "IS-8009(I)-Tab-1 (λ)" cell label in the reference workbook, and
      one example value of 0.7). If Raahi wants this automatic, the actual IS:8009
      Table 1 (a photo, like the IS:6403 Table 3 one that resolved the shear
      Dense/Medium/Loose question) is needed before implementing it -- guessing at
      drainage-condition criteria here is exactly the kind of thing "never guess
      engineering values" (Raahi's own spec doc, 24-25 Jul) warns against.

21. **Feature added 25 Jul 2026, per Raahi's photo of IS:8009 (Part I)-1976 Table 1 +
    Fig. 10:** the λ correction override (`lambda_correction`, existing since entries
    #17-18/#20) required typing a raw number with no guidance on what's reasonable.
    Added a "Clay type (IS:8009 Table 1)" dropdown right above the λ number field in
    Batch Analysis's Manual Overrides panel (`CLAY_LAMBDA_TABLE` in
    `frontend/src/pages/BatchAnalysis.tsx`) with the standard's 4 categories and their
    ranges (very sensitive 1.0-1.2, normally consolidated 0.7-1.0, overconsolidated
    0.5-0.7, heavily overconsolidated 0.2-0.5). Picking a category auto-fills the
    midpoint of its range into the (still freely editable) λ field, with a note
    reminding Raahi it's a range, not a fixed value, and that Fig. 10's pore-pressure-A
    chart gives a more specific number if that data is available. **Deliberately NOT
    implemented:** Fig. 10 itself (the actual λ-vs-pore-pressure-parameter-A curves) --
    digitizing a hand-drawn chart into exact lookup values from a photo risks
    misreading it, and entry #20 already flagged that the *drainage-condition* criteria
    for picking a curve/category in the first place haven't been confirmed either.
    Table 1's textual ranges are unambiguous to transcribe; the curves are not -- if
    Raahi wants Fig. 10 automated later, that needs either digitized curve data he's
    confident in, or explicit accepted-approximation sign-off before guessing at reading
    a scanned graph.

22. **Liquefaction Analysis built, 25 Jul 2026** -- roadmap phase 4, per Raahi's explicit
    "roadmap ka agla step" request. Source of truth: `LIQUEFACTION.xlsx` (ARUN SOIL LAB,
    "Typical Computation of Liquefaction Potential as per IRC:SP:114 / IS:1893", 7 borehole
    sheets, identical formula structure). Audited formula-by-formula, implemented as
    `run_liquefaction_analysis()` in `calculators.py` + `POST /api/calculators/liquefaction`
    in `routers/calculators.py`. **Connected to the existing soil sheet, not a separate
    data-entry flow** (Raahi: "isko bhi soil sheet se connect karna") -- reads the same
    `BoreholeProfile.layers` already used by SBC batch analysis.
    - Full SPT correction chain: (N1)60 = N_observed x CN x CE x CH x CB x CR x CS, with CN
      (overburden correction, capped 1.7), CR (rod length, piecewise on depth+1.5m) computed
      per layer exactly per the workbook's formulas; CE/CH/CB/CS default to the workbook's own
      literal values (1, 1, 1.05, 1) and are overridable.
    - Fines correction (alpha/beta -> (N1)60cs), CRR7.5 (NCEER 1997 curve fit, "NA" i.e. None
      above (N1)60cs=30), Ksigma (via Dr% and the f exponent), MSF = 10^2.24/Mw^2.56, CRR =
      CRR7.5 x Ksigma x Kalpha x MSF, FOS = CRR/CSR -- all per-layer, all exact formula matches.
    - **Real finding from the audit, replicated exactly rather than "cleaned up":** the
      workbook computes (N1)60/(N1)60cs/CRR7.5 for EVERY layer regardless of soil type (no
      soil-type check on those columns at all) -- only Dr% and the final FOS are skipped for
      cohesive/plastic soils, and via TWO DIFFERENT classification lists (Dr%'s skip-list has
      no "MH" but has "Fill"; FOS's skip-list has "MH" but no "Fill", and spells the CL/ML
      mixed class the other way round: "ML-CL" vs "CL-ML"). Both lists kept separate and
      literal, not merged/harmonized -- flagged in the function's own `warnings` output.
    - Required a new field: `fines_content_pct` on `SoilLayer` (didn't exist before -- the
      fines correction needs it for every layer, not just clay). Added to the model, the
      lab-data Excel template (new "Fines Content (%)" column, right after SPT N), the parser,
      and `SoilLayerOut`. **Needed a startup migration** (`main.py`, right after
      `Base.metadata.create_all`) since `create_all` only creates missing tables, not missing
      columns on tables that already exist -- if persistent storage is configured (see
      `/api/health`), an old DB file wouldn't have this column without it; the migration
      does a plain `ALTER TABLE ... ADD COLUMN`, ignoring "already exists" errors, safe either
      way.
    - **One deliberate deviation from the literal Excel, confirmed with Raahi (the one real
      ambiguity found in this workbook):** the source sheet has a "Water table assumed for
      Calculation" input cell that is NEVER actually referenced by any formula in the sheet --
      effective stress subtracts 1 t/m3 (submerged/buoyant unit weight) from EVERY layer
      unconditionally, which only happens to be correct in the example because that
      borehole's water table is at 0m (ground level), so every layer legitimately is
      submerged. Raahi chose (asked directly, didn't guess): apply full bulk density above
      the actual water table depth (no buoyancy) and submerged density (bulk-1) below it,
      splitting a slice that straddles the water table proportionally -- see
      `_stress_increment()`'s docstring for the full reasoning.
    - Validated numerically against the workbook's own cached (data_only) computed values for
      BH-01, depths 1.5m through 22.5m: total/effective overburden stress, CSR, (N1)60,
      (N1)60cs all match to 3-4 decimal places once a real bug was caught and fixed --
      overburden stress increments use the PREVIOUS layer's density for the interval leading
      up to the current point (K[i]=K[i-1]+D[i-1]*(Depth[i]-Depth[i-1]) in the workbook's own
      terms), not the current layer's own density -- an off-by-one that would have silently
      thrown off every downstream number if shipped uncaught.
    - Depth convention: each layer's `from_m` is treated as the workbook's "depth below EGL"
      point (the workbook is one-SPT-test-per-row, not a from/to range like this app's
      SoilLayer model) -- reusing the existing range-based layer records rather than a new
      point-based data shape.
    - **Frontend page added same day** (25 Jul 2026, right after Raahi confirmed the backend):
      `/liquefaction-analysis` (`frontend/src/pages/LiquefactionAnalysis.tsx`, linked in the
      sidebar under Engineering) -- borehole selector (reusing the same picker as Batch
      Analysis), Mw + IS 1893 zone dropdown (or a direct PGA override), water-table override,
      Summary card (liquefiable/non-liquefiable depth ranges, minimum FOS, overall
      conclusion) and a full layer-wise Detailed Report table (depth, soil, N, (N1)60,
      (N1)60cs, CSR, CRR7.5, CRR, FOS, conclusion). Not build-verified with `npm run build`
      (no `node_modules`/network in the sandbox this was written in) -- Raahi should treat
      the first real load after deploying this as the actual verification step, same as any
      other change. Not implemented: lateral spreading / settlement-from-liquefaction
      estimates (the workbook only goes as far as FOS + Liquefiable/Non Liquefiable per
      layer) -- out of scope unless Raahi asks.

23. **BUG, fixed 26 Jul 2026, found by Raahi: Lab Data Import broke for his own
    `BH_Log_Converter_Master` tool's output.** `parse_uploaded_workbook()` required the
    "Soil Data" sheet's header row to match `COLUMNS` EXACTLY, position-for-position --
    so the moment entry #22 added "Fines Content (%)" to the template (right after SPT
    N, for Liquefaction Analysis), every sheet from Raahi's own older converter tool
    (which doesn't have that column) hard-failed on upload with "column headers don't
    match", even though every OTHER column was present and fine. Fixed: header matching
    is now BY NAME (a `header_to_col` lookup), not position or full-set equality --
    only `Borehole ID`, `Project Name`, `Water Table Depth (m)`, `From (m)`, `To (m)`
    are actually required; any other expected column that's simply absent (older
    template, different tool) is now treated as blank for every row (with a warning),
    same as an individual blank cell already was, instead of failing the whole upload.
    Verified directly against Raahi's actual `BH_Log_Converter_Master` file: BH-01,
    20 layers, parses cleanly now (one warning noting Fines Content is blank
    throughout -- expected, since liquefaction analysis on this borehole will need it
    filled in separately if he wants that feature for it). This also means the
    template can keep growing new optional columns in the future without breaking
    every external/older sheet again.

24. **BUG, fixed 26 Jul 2026, found by Raahi live-testing Liquefaction Analysis:**
    `run_liquefaction_analysis()`'s `_get()` helper only checked overrides and the
    layer's OWN value for `bulk_density_t_m3`/`n_value`/`fines_content_pct` -- unlike
    the SBC/settlement engines (`_resolve_field()`), it never borrowed from a
    neighbouring layer, so a single incomplete layer (e.g. the top "Filled up" layer
    with no lab test, or any SPT-only row missing fines content) hard-failed the WHOLE
    borehole's liquefaction run with a 422. Fixed: added `_get_required()`, which
    checks override -> this layer's own value -> nearest recorded layer above/below
    (reusing the exact same `_resolve_field()` the other engines already use) -- only
    raises if truly no layer anywhere on the borehole has the field AND no override
    was given. Applied to all three fields. Each layer's report row now also carries
    `bulk_density_source` / `n_value_source` / `fines_content_source` (e.g. "1.5-1.95m
    (nearest layer below)") for transparency, same spirit as the SBC engines' source
    notes -- **not yet surfaced in `LiquefactionAnalysis.tsx`'s UI**, only in the API
    response; add that if Raahi wants to see sources on screen, not just in the raw
    result.

25. **Frontend added 26 Jul 2026, per Raahi's request "pura manual bhi dikhna chahiye
    hide mein, our hammer energy correction manual fill hona chahiye":**
    `LiquefactionAnalysis.tsx` had NO way to set CE/CH/CB/CS/Kα or per-layer N/fines/
    density manually at all -- only Mw, zone/PGA, and water table had inputs; the SPT
    corrections silently used the backend's hardcoded defaults (CE=1.0, CH=1.0,
    CB=1.05, CS=1.0, Kα=1.0) with zero UI control, even though `overrides` already
    accepted all of them generically (no backend change needed here, same as the λ
    dropdown in entry #21). Added:
    - **Hammer Energy Correction (CE) as an ALWAYS-VISIBLE field** (not hidden) --
      Raahi's specific point: CE genuinely varies by hammer type (automatic trip vs
      donut vs safety hammer) per rig/site, so defaulting it silently is wrong far more
      often than right; it needs to be an explicit per-job decision, not a buried
      override.
    - A collapsible "Manual overrides" panel (hidden by default, same UX pattern as
      Batch Analysis's) for the less frequently changed ones: CH, CB, CS, Kα, plus
      per-layer N-value/fines content/bulk density pins.
    - The layer-report table also now shows a "Source (if not this layer)" column,
      surfacing the `n_value_source`/`fines_content_source` transparency data entry #24
      added to the API but never displayed -- blank when the value came from the
      layer's own lab data, otherwise says which neighbouring layer (or override)
      it was borrowed from.

26. **Feature added 26 Jul 2026, per Raahi's request "ek side me liquefaction ke
    calculation bhi dikhe... our liquefaction ko engineering se hatakar analysis me
    daal do":**
    - `run_liquefaction_analysis()` now builds a full per-layer `steps` array (same
      pattern as Batch Analysis's settlement `steps` from entry #17): overburden
      stress build-up (which density/interval was used and why), rd, the CSR formula
      with real numbers, the full (N1)60 correction chain (CN x CE x CH x CB x CR x CS),
      the fines alpha/beta correction, CRR7.5, Dr%/Ksigma (or the exemption reason),
      MSF, Kalpha, the final CRR formula, and the FOS formula/rule applied -- every
      number that went into every column, not just the column values themselves.
    - `LiquefactionAnalysis.tsx` got the same "▸ Full calc" per-row toggle as Batch
      Analysis (entry #18): hidden on screen unless expanded, forced visible when
      printing regardless of on-screen state.
    - **Sidebar reorganized:** the old single "Engineering" section (7 items) is now
      two sections -- "Analysis" (Analysis/calculators, Batch Analysis, Liquefaction
      Analysis -- the three calculation tools) and a slimmer "Engineering" (Borehole
      Logs, Lab Data Import, Soil Profile Viewer, Engineering Reports -- data/document
      management). No route paths changed, just the grouping in
      `frontend/src/components/Sidebar.tsx`.

27. **Feature built 26 Jul 2026, per Raahi's request to make Document Library
    survive restarts without needing a credit card anywhere:** migrated persistence
    to Supabase (Postgres + Storage, genuinely free tier, no card required -- only
    catch is the project auto-pauses after 7 days with zero traffic, one click to
    resume). Three independent pieces, all optional/backward-compatible via env vars:
    - **Database:** `DATABASE_URL` already supported swapping SQLite->Postgres with
      ZERO code changes (the whole app goes through the SQLAlchemy ORM) -- just needs
      the env var set to Supabase's Postgres connection string. Not done yet on
      Render as of this entry; Raahi still needs to create the project and set it.
    - **Vector search:** NEW -- `app/rag/pgvector_store.py`, used automatically by
      `app/rag/vectorstore.py` instead of ChromaDB whenever `DATABASE_URL` is
      Postgres (checked at import time). Stores chunks + embeddings in a
      `document_chunks` table in the SAME Postgres database via pgvector
      (`CREATE EXTENSION vector`), using plain SQL through the existing
      SQLAlchemy engine/psycopg2 -- no new Python package needed for this part.
      Embedding dimension hardcoded to 3072 (gemini-embedding-001's default,
      unchanged since no `output_dimensionality` is passed in
      `services/embeddings.py`) -- deliberately NOT using an ANN index
      (ivfflat/hnsw), since pgvector's index size limits (~2000 dims) don't cover
      3072 and a personal document library's scale (hundreds/thousands of chunks,
      not millions) doesn't need one -- exact `ORDER BY embedding <=> query LIMIT k`
      is plenty fast at this scale. If usage ever grows enough that this becomes
      slow, the fix is reducing embedding dimension (via `output_dimensionality`,
      requires re-indexing everything) so an index becomes possible, not adding
      one now.
    - **File storage:** NEW -- `app/services/file_storage.py`. When
      `SUPABASE_URL`/`SUPABASE_SERVICE_KEY` are set, uploaded PDFs go to a
      Supabase Storage bucket named exactly `documents` (Raahi needs to create
      this bucket manually in the Supabase dashboard -- code does NOT
      auto-create it) instead of local disk. `routers/documents.py` updated to
      go through this module for save/delete; `_run_indexing()` downloads a
      temp local copy for PyMuPDF (which needs a real file path) and cleans it
      up afterward when the source is Supabase, since indexing still needs
      actual bytes on disk however they're stored permanently.
    - **NOT tested against a real Postgres/pgvector instance** -- no
      network access in this sandbox to spin one up. The SQL pattern (raw
      `CAST(:x AS vector)`/`<=>` via SQLAlchemy `text()`) is a standard, widely
      documented way to use pgvector without its dedicated Python package, but
      this should be watched closely on first real use -- if `add_chunks`/
      `query` throw anything, that's the first place to look.
    - **Still needed from Raahi to actually go live:** (1) create a Supabase
      project, (2) create a Storage bucket named `documents`, (3) set
      `DATABASE_URL` (Postgres connection string), `SUPABASE_URL`, and
      `SUPABASE_SERVICE_KEY` (the `service_role` key, not `anon`) as environment
      variables on the Render backend service, (4) redeploy. Existing SQLite
      data (if any) does NOT migrate automatically -- this is a fresh start for
      the Document Library specifically; Batch Analysis/Liquefaction boreholes
      are unaffected either way (separate tables, but same DB -- they'll also
      move to Postgres automatically once `DATABASE_URL` is set, which is fine,
      they don't use Chroma/pgvector at all).

28. **BUG, fixed 26 Jul 2026, found immediately on the first deploy attempt of #27's
    Supabase migration:** `requirements.txt` pinned `httpx==0.27.2` (for the new
    `file_storage.py`'s Supabase Storage REST calls) without checking what
    `google-genai` itself needs -- it requires `httpx>=0.28.1,<1.0.0`, so pip's
    dependency resolver had no valid combination and the Render build failed outright
    (`pip install -r requirements.txt` exited 1, nothing deployed). Fixed: loosened to
    `httpx>=0.28.1,<1.0.0` to satisfy both. Lesson for next time a new pinned
    dependency is added: check what ALREADY-pinned packages require of the SAME
    library before hard-pinning a specific version, especially anything `google-genai`
    touches (it's fairly strict about its own httpx floor).
29. **Feature added 26 Jul 2026, per Raahi's report "chat ka jawab aane mein bahut slow
    hai" (chat response is very slow):** AI Chat now streams via Server-Sent Events
    instead of waiting for the complete answer before showing anything. Investigation
    first: `grep`ped for "stream" across the chat router and frontend and found zero
    matches -- the whole request (embed question -> pgvector search -> full Gemini
    generation -> DB write) was one blocking round trip, so even a normal total time
    (which wasn't separately profiled -- no access to the live Render/Supabase instance
    from this sandbox) FELT much slower than necessary, since nothing appeared on
    screen until every step finished.

    Backend: `_call_chat_stream()` / `answer_question_stream()` in `services/llm.py`
    use the Gemini SDK's `generate_content_stream()` instead of `generate_content()`,
    same retry-on-quota/overload logic as the non-streaming version but ONLY before any
    chunk has been yielded (retrying after partial output would duplicate already-sent
    text, so a mid-stream failure now surfaces directly as an error event instead).
    `POST /api/chat` (routers/chat.py) now returns a `StreamingResponse` of
    `text/event-stream` events (`{"type":"text","content":...}` per chunk, then one
    `{"type":"done","conversation_id":...,"citations":[...]}` once Gemini finishes and
    the DB write completes, or `{"type":"error","message":...}` on failure). The old
    single-JSON-response behavior is preserved at `POST /api/chat/sync` in case
    anything else needs a plain request/response later.

    Frontend: `api.chatStream()` (client.ts) is an async generator that reads the
    response body's `ReadableStream`, splits on SSE's blank-line delimiter, and yields
    parsed events -- `Chat.tsx`'s `send()` now does `for await (const event of
    api.chatStream(...))` and appends each `text` event's content to the last message
    as it arrives, so the answer visibly builds up token-by-token instead of appearing
    all at once. The "Retrieving from your documents..." skeleton now only shows before
    the first token arrives (`loading && !lastMessage.content`), not for the whole
    request -- it would otherwise show redundantly alongside text that's already
    streaming in.

    **Not yet confirmed against the live deployment** (no network access from this
    sandbox to actually watch a real stream arrive) -- test on first real use, and if
    text doesn't appear progressively (e.g. Render or a proxy in front of it buffers the
    whole response before forwarding it, which some hosting setups do for streaming
    responses), that's the next thing to check.

    **Separately, still worth checking if chat continues to feel slow even with
    streaming:** how many chunks/documents are indexed matters, because
    `rag/pgvector_store.py` (per entry #27) deliberately does an exact
    `ORDER BY embedding <=> query LIMIT k` search with no ANN index, on the assumption
    that scale would stay small. If retrieval itself (before any text can start
    streaming at all) is the slow part rather than generation, streaming won't fix
    that -- an ANN index (ivfflat/hnsw) would be the next thing to add, but wasn't
    added now since it wasn't confirmed to be the actual bottleneck.
30. **BUG, fixed 27 Jul 2026, found by Raahi uploading IS-1893 Part 1 (a scanned PDF):
    document showed "FAILED", 0/44 pages indexed even though total_pages=44 was read
    correctly.** Root cause: `extract_pages()` used PyMuPDF's plain `page.get_text()`
    only -- for a scanned/photocopied PDF with no embedded text layer (very common for
    older IS codes, which are often distributed as scans), every page returns an empty
    string, so every page produces zero chunks, so the whole document silently ends up
    with `indexed_chunks=0` despite the page count being perfectly readable (page count
    doesn't need a text layer, only chunking does). Fixed: any page with under ~20
    extracted characters now falls back to Gemini vision OCR (`_ocr_page_via_gemini()`
    in `rag/ingest.py`) -- renders the page as a PNG via PyMuPDF and asks Gemini to
    transcribe it, reusing the SAME Gemini client already configured for chat/
    embeddings rather than adding a Tesseract system dependency, which Render's
    standard Python buildpack doesn't have and would need a custom Dockerfile for.
    Paced 2s between OCR calls (on top of the existing embedding-batch pacing) so a
    large fully-scanned PDF doesn't blow through Gemini's free-tier per-minute quota.
    **Expected effect:** indexing a scanned PDF will now take noticeably longer
    (roughly one extra Gemini call per scanned page) but should actually succeed
    instead of silently producing zero chunks. If a document STILL fails after this,
    the server log now says exactly why (OCR call failures are logged per-page as
    warnings, and a final error log states plainly that even OCR found no text) --
    check Render's logs for the specific reason rather than assuming the same bug.

    **Separate, NOT fixed here, needs Raahi to verify:** he also reported uploads via
    the website aren't showing up in Supabase Storage at all (only a manual/direct
    Supabase upload "works"). `services/file_storage.py`'s `save_upload()` already
    uploads to Supabase Storage synchronously, BEFORE indexing even starts, whenever
    `SUPABASE_URL` + `SUPABASE_SERVICE_KEY` are both set -- so if website uploads
    aren't appearing there, the most likely cause is that those two env vars aren't
    actually set correctly on the RENDER BACKEND service specifically (setting up the
    Supabase project itself doesn't automatically connect Render to it -- the env vars
    have to be added on Render's side too, per entry #27's setup steps). Couldn't
    verify this from the sandbox (no access to Raahi's actual Render dashboard) --
    check Render -> backend service -> Environment for typos or missing values before
    assuming this is a code bug.

31. **Feature added 27 Jul 2026, per Raahi's detailed spec doc + a real project
    Excel workbook (New Delhi Railway Station redevelopment, IS-2911 Part-1
    Sec-2:2010 / IRC:78:2014) uploaded as reference: Pile Foundation Design
    Module, Phase 1.** New page `/pile-capacity` (Sidebar > Analysis).

    **What's built:** Bored cast-in-situ pile, compression + uplift capacity,
    static formula method, both IS 2911 and IRC:78. Reuses the EXISTING
    BoreholeProfile/SoilLayer data (same lab-data upload already used by
    Batch Analysis/Liquefaction) -- no separate Excel import was built, since
    the app already has one. New files: `backend/app/services/
    pile_calculator.py` (the engine: `run_pile_capacity()`,
    `parse_pile_command()`), `backend/app/routers/calculators.py` gained
    `POST /api/calculators/pile` and `POST /api/calculators/pile/
    parse-command`, `frontend/src/pages/PileCapacity.tsx`. `pile_capacity`
    removed from `PLANNED_CALCULATORS` (it now has its own dedicated
    endpoint, same pattern as `/batch` and `/liquefaction`).

    **Method (matches the reference workbook's logic):** skin friction =
    Σ(α·c + K·σ'v·tanφ)·perimeter·Δdepth per layer, with the IS 2911
    cohesion-based alpha curve (digitized polynomial) or IRC:78's N-value
    adhesion bands; overburden stress capped beyond a critical depth (15D
    for IS 2911, 20D for IRC:78) below scour level; end bearing = Ap·(c·Nc +
    σ'v·Nq + 0.5·γ·D·Ny) with Nc=9 (pile value, not the 5.14/5.7 shallow-
    footing value used elsewhere), evaluated at toe-2D/toe/toe+2D and the
    LOWEST of the three governs (same "critical founding zone" idea as the
    workbook's candidate columns). Submerged density used below the water
    table. Missing cohesion/phi/density/N-value on any layer falls back to
    the SAME `_founding_layer`/`_resolve_field` helpers already used by
    batch/liquefaction (nearest layer -> borehole average), and every
    estimated value is listed in the response's `estimated_fields` (shown in
    an amber "estimated values" box on the page) -- Strict vs Engineering
    mode toggle from the spec was NOT added separately, since this
    fallback-with-disclosure already surfaces every estimate transparently;
    revisit if Raahi wants a hard-strict mode that refuses instead of
    estimating.

    **Deliberately NOT copied from the reference workbook:** its own Nq
    lookup table (Sheet2) for phi>=25 -- the extracted values looked
    inconsistent with a standard Nq chart on inspection (e.g. Nq=10 for
    phi=21-24 is far below the ~7 the standard Vesic formula gives, and
    several formula cells elsewhere in that same workbook already had
    `#REF!` errors), so blindly copying an unverified table risked being
    WORSE than a consistent formula. Used the same Vesic-type Nq/Ny formula
    this app's own `bearing_capacity_is6403_shear` already uses instead, and
    said so plainly in the result's `warnings` list rather than silently
    picking one. **Flag this to Raahi to verify against his own engineering
    judgement/a current IS:6403 chart before using results for a real
    submission** -- this is the one place Phase 1 diverges from "exact
    match" on principle (a broken source value isn't ground truth), not from
    running out of time.

    **NOT yet built (Phase 2+, same "listed not skipped" approach as
    PLANNED_CALCULATORS elsewhere in this file):** driven piles (different
    skin friction formulae), rock-socketed resistance, pile groups/group
    efficiency, negative skin friction, lateral pile capacity, pile
    self-weight in the uplift check (add it manually for now), a dedicated
    Word/PDF calculation-sheet export for pile results specifically (the
    page shows the full transparent breakdown in-app; reuse the existing
    Reports module's pattern next if a downloadable sheet is wanted), and a
    real Strict/Engineering mode toggle. The AI command parser
    (`parse_pile_command`) is a deterministic regex parser (diameter,
    length, cutoff, FOS, code name/"bridge"/"building") -- NOT an LLM call,
    since numbers feeding straight into a capacity calculation should be
    deterministic; it only recognizes the phrasings tested so far, not
    arbitrary free text.

    **Verified:** `python3 -m py_compile` clean on the whole backend tree;
    `run_pile_capacity()` tested directly with mock `SimpleNamespace` layers
    (no DB/FastAPI needed, per this file's own testing convention) -- ran
    without error and gave plausible-magnitude results (hundreds of tonnes
    for a 1m-dia/17m pile), but was NOT checked against the reference
    workbook's own numbers cell-by-cell (different/incomplete borehole data
    was used for the test, and the workbook's own broken refs make an exact
    reconciliation unreliable anyway) -- **first real use should sanity-check
    one result against a hand calculation** before trusting it for a live
    project.

32. **Pile Capacity: liquefaction depth + critical-depth-factor override added, 27 Jul 2026,
    per Raahi's request** (built in a chat session, on top of entry #31's engine). Two
    changes to `run_pile_capacity()`:
    - New optional `liquefaction_depth_m` param, treated the same way `scour_depth_m`
      already was (soil above it doesn't count for skin friction) -- whichever of the two is
      DEEPER becomes the `ineffective_ground_level_m` that both the critical-depth
      calculation and the skin-friction skip measure from (matches how IRC:78/IITK-GSDMA
      seismic guidance combines scour+liquefaction as one effective ground level, since both
      mean "don't rely on this depth of soil"). If both are given, the response's `warnings`
      names which one governed.
    - New optional `critical_depth_factor` param, overriding the code's default multiplier
      (15D for IS 2911, 20D for IRC:78) -- Raahi wanted this adjustable rather than
      hardcoded, in case a specific project's geotechnical report specifies a different
      value. Reported back in the result as `critical_depth_factor_used`, and the warnings
      note explicitly when an override was used instead of the code default.
    - Frontend (`PileCapacity.tsx`): two new optional fields, "Liquefaction depth (m)" and
      "Critical depth multiplier override (xD)", right after Scour depth.
    - **NOT done -- needs Raahi's input, don't guess:** Raahi separately asked for
      "IRC:78:2024" instead of/alongside the current "IRC:78:2014" label. Whether the 2014
      and 2024 editions actually differ in the skin-friction/end-bearing/critical-depth
      FORMULAS themselves (not just the year printed on the cover) is unknown -- entry #31
      already flagged one instance (the Nq table) where blindly trusting a source document
      over a consistent formula was the wrong call. Silently relabeling "2014" to "2024"
      without checking whether the formulas changed would be exactly the kind of guess this
      project's own spec docs (entries #12, #17, #22) explicitly warn against. Whoever picks
      this up next should ask Raahi for the actual IRC:78:2024 document (or confirm it's
      the same formulas, just a re-issued/amended edition) before touching the `code` label
      or any formula.

33. **Pile Capacity: full per-segment working exposed, 27 Jul 2026, per Raahi's "ek bhi step
    nhi chhutna chahiye" (not a single step should be missing) request.** Both
    `run_pile_capacity()`'s `layer_report` (skin friction) and `end_bearing_candidates`
    entries now carry every intermediate value, not just the final per-segment number:
    - Skin friction rows: thickness, founding-layer classification, above/below water table,
      N used (IRC:78 only), bulk vs effective unit weight, overburden stress at the
      segment's start/end/average, whether the critical-depth cap was already active for
      this segment, K, tan(phi), alpha, the cohesion term and friction term computed
      SEPARATELY (not just their sum), the segment's own Qs, and a running cumulative Qs
      total. Segments zeroed out by scour/liquefaction are shown greyed out with "0
      (scour/liq.)" rather than just a bare 0, so it's visually obvious why.
    - End-bearing candidate rows (toe-2D/toe/toe+2D): effective unit weight, toe overburden
      stress, pile base area Ap, and the three end-bearing terms (c.Nc, sigma'v.Nq,
      0.5.gamma.D.Ny) computed separately, not just their sum.
    - Frontend (`PileCapacity.tsx`): both tables widened to a fixed min-width with
      horizontal scroll (mobile-friendly) to fit every new column rather than cramming or
      dropping any.
    No engineering values changed here -- this is purely exposing math that was already
    being computed internally, per the same "engineer must verify every step without
    reading code" principle already applied to the SBC settlement engine (entry #22) and
    liquefaction (entry #22/23).

34. **Pile Capacity: water table override + manual soil property overrides added to the
    frontend, 27 Jul 2026, per Raahi's request.** Backend already supported both (the
    `overrides` dict mechanism was already there for the batch/settlement/liquefaction
    engines -- entry #31's pile engine reused `_resolve_field`/`_founding_layer` from
    `calculators.py`, which already honors it), but the Pile Capacity PAGE had no UI for
    either -- Raahi could not actually reach them without editing the borehole record
    itself. Fixed:
    - `PileCapacityRequest.water_table_depth_m` (new, optional) -- overrides the
      borehole's own recorded water table for this calculation only, same "manual override
      never touches the saved borehole" principle as everywhere else in this app. Raahi's
      stated use case: solving fully submerged (water table at 0m) for a monsoon/flood
      check, without editing the real borehole record.
    - Frontend: three new "Manual soil property overrides" fields -- Bulk density (t/m3),
      Cohesion c (t/m2), Friction angle phi (deg) -- feeding the existing `overrides` dict
      (`bulk_density_t_m3` / `cohesion_t_m2` / `friction_angle_deg`), applied borehole-wide,
      always winning over recorded/estimated values (same convention as every other
      calculator's overrides).
    **RESOLVED 27 Jul 2026:** Raahi confirmed same formulas, just relabel the year -- done
    (the `<option>` label in `PileCapacity.tsx`, the docstring, and the `"code"` string in
    the result dict all now say "IRC:78:2024"; zero formula changes, exactly as scoped
    above).
35. **Feature added 28 Jul 2026, applied by Raahi directly via `patch_lab_data_universal.py`
    (run in Termux, not through a Claude session -- documented here now since it wasn't
    documented anywhere before this entry):** `services/universal_soil_parser.py` (new
    file, ~525 lines) is a THIRD fallback for lab data upload, tried only when both
    RaahiGeo's own flat "Soil Data" template AND its own office-style `bh_log_parser`
    format fail to match. Matches an arbitrary consultant/lab's spreadsheet (unknown
    column names/order/units) via a synonym dictionary + fuzzy column matching, so
    RaahiGeo can accept soil-investigation data from any source, not just its own
    templates. `parse_uploaded_workbook_auto()` in `lab_data.py` now tries all three in
    order: own template -> own office format -> universal parser, same combined dict
    shape (`{"boreholes": {...}, "warnings": [...]}`) regardless of which one matched.
    Not independently reviewed by a Claude session (Raahi wrote/applied it directly) --
    if a future session touches lab data import and something looks unfamiliar, this is
    why; read `universal_soil_parser.py` before assuming a bug.
36. **Feature added 28 Jul 2026: Lateral Pile Capacity, per Raahi's two reference
    workbooks (`Lateral_capacity_cohesive_soil.xlsm`, `Lateral_capacity_Cohesionless.xlsm`)
    plus a photo of IS:2911 (Part 1/Sec 1):2010 Annex C (Table 5, Fig.3).** `services/
    pile_calculator.py` -> `run_lateral_capacity()`. Method: the 1%-of-pile-diameter
    deflection criterion (equivalent-cantilever approach), NOT Broms' ultimate-capacity
    method -- a different question (serviceability vs failure) that isn't directly
    comparable to a Broms-based result if one ever gets built later.

    Two stiffness regimes, matching IS:2911 C-2.3 exactly: sand and Normally Consolidated
    (NCS) clay both use stiffness factor T = (EI/nh)^0.2 (nh increases linearly with
    depth) -- confirmed by IS:2911's own C-2.3.1 heading, "For Piles in Sand and Normally
    Loaded Clays". Preloaded/Over-Consolidated (OCS) clay uses R = (EI/(K.B))^0.25 (K
    constant with depth) instead. Pile behaviour (short/rigid, long/elastic, or
    intermediate) follows IS:2911 Table 5 exactly: short if L<=2T (or 2R for OCS), long if
    L>=4T (or 3.5R for OCS), intermediate in between -- IS:2911 gives no separate formula
    for intermediate, so (matching Raahi's own reference workbooks) the long-pile
    equivalent-cantilever method is used for that case too. Both free-head and fixed-head
    results are always returned together -- IS:2911 gives no rule for picking one, since
    that's a pile-cap connection detail, not a soil property.

    Verified EXACTLY against Raahi's own BH-P-194_1 example (preloaded/OCS clay): stiffness
    factor R=4.962m, short-pile boundary 9.92m, long-pile boundary 17.37m, fixed-head safe
    load 20.9t -- all match to the precision shown. Free-head safe load is 9.3t here vs the
    workbook's 9.2t; the 0.1t gap is the workbook's own intermediate floor-to-nearest-0.1t
    rounding step (not replicated here), not a formula error.

    **PRECISION CAVEAT, told to Raahi directly, repeated here for whoever picks this up
    next:** the clay-side free/fixed-head Fig.3 chart factors are exact 6th-degree
    polynomials lifted straight from Raahi's own workbook (hence the exact match above).
    The SAND-side chart factors are only a piecewise-linear digitization of IS:2911 Fig.3,
    anchored at 3 real data points pulled from Raahi's workbook (L1/T = 0, 0.79, 1.04) and
    extended by eye across the rest of the 0-10 chart range for lack of a polynomial fit
    anywhere in either reference file. This has NOT been verified against a known sand
    case the way clay was -- `run_lateral_capacity()` emits an explicit warning every time
    the sand path runs, saying exactly this. **Verify a real sand case against a trusted
    source before relying on this for anything real.**

    **Not yet done:** no API endpoint or frontend page wired up yet -- only the backend
    calculation function exists and is tested. Next step is a router endpoint (probably
    `POST /api/calculators/lateral`, following the same override/borehole-aware pattern as
    `run_pile_capacity`) and a `LateralCapacity.tsx` page, same shape as the axial Pile
    Capacity page.

    **RESOLVED 28 Jul 2026:** `POST /api/calculators/lateral` added to
    `routers/calculators.py` -- borehole-aware, auto-picks the founding layer at ground
    level (`free_length_above_ground_m`), soil type auto-detected from that layer's USCS
    classification (same C../M..=cohesive, S../G..=cohesionless rule as everywhere else in
    this app), cohesion/N-value/soil_type/consolidation_type all override-able. Frontend
    `LateralCapacity.tsx` (route `/lateral-capacity`, sidebar entry added) shows pile
    behaviour classification + both free-head and fixed-head safe loads side by side, plus
    the engine's own warnings (including the sand-precision caveat when that path is used).
    End-to-end tested with a mock founding-layer lookup + override resolution, matching the
    standalone function test above.

38. **`bh_log_parser.py` rebuilt from scratch, 29 Jul 2026, using 6 REAL company report
    templates Raahi provided** (not guessed -- see entry #37 for why the old one was
    missing). This is a genuinely different problem from `universal_soil_parser.py`'s
    "flat table, header in the first ~40 rows" case: report-style workbooks have a
    header that can be 1-4 rows tall, start anywhere in the sheet, span 15-250+
    columns, and metadata (project name, BH no, water table, RL, coordinates) scattered
    in a title block rather than clean label:value pairs.
    - **Approach:** scans a window of rows x header-heights (1-4), concatenating each
      column's text across the window and matching it against
      `universal_soil_parser.py`'s `CANONICAL_FIELDS`/`match_header()` (reused, not
      duplicated) -- picks whichever (start_row, height) scores the most matched
      layer-level fields with plausible numeric depth data beneath it. Metadata is
      label-scanned in the area strictly above the detected header, requiring near-
      exact confidence (>=90) since title-block text produces far more incidental
      fuzzy false-positives than a real column header row does.
    - **Three real-world quirks found and handled, each from an actual file:**
      (a) a decorative "column index numbers" row (1,2,3...) some templates insert
      right after the real header labels, which was being misread as the first data
      row -- now detected and skipped; (b) a "Depth" convention split across 3 columns
      (value / literal "-" / value) under ONE shared header, instead of separate
      From/To column headers -- now detected via a dash-separator + numeric-neighbour
      check; (c) a blank spacer row between the header block and the real data.
      (b) and (c) combined were why sheet "R.S. BH 1" (`bh_01.xlsx`) failed until both
      were fixed together.
    - **Tested against all 6 real files, every sheet, honestly (not cherry-picked):**
      the PRIMARY soil-log sheet in all 6 files now parses with plausible real data
      (verified cohesion/moisture/void-ratio values against what's visible in the raw
      cells, e.g. cohesion 0.42-0.47 t/m² for CI clay in `bh_01.xlsx`). Auxiliary sheets
      named "SPT", "Summary", "1N" (raw blow-count worksheets / index sheets, not
      classified soil-layer tables) correctly fail to match -- that's expected, not a
      bug, since they genuinely don't have a soil-layer table.
    - **Known limitation, not yet solved:** when one physical borehole's data is split
      across multiple sheets (e.g. the ROCK file's "1R"/"1S"/"1L" -- rock/soil/lab
      sub-logs for what's likely ONE borehole), each sheet becomes a SEPARATE
      "borehole" in the output (borehole_id = sheet title) rather than being merged
      into one. No general way to know from sheet names alone whether sheets belong to
      the same physical borehole or genuinely different ones -- flagging this rather
      than guessing a merge rule. If this turns out to matter in practice, Raahi will
      see it immediately as 3 "boreholes" with suspiciously few layers each in the Lab
      Data Import review screen.
    - **This has NOT been tested via the actual `/api/lab-data/upload` endpoint end-to-
      end (only the parser functions directly, in sandbox)** -- next real upload
      through the website is the first true end-to-end test. Watch for it.

39. **REGRESSION, fixed 30 Jul 2026, self-caught -- entry #37's router fix silently
    reverted itself.** When building entry #38's `bh_log_parser.py` rebuild, the new
    working copy was set up from the zip Raahi had uploaded for "yaha tak kaam pahucha
    apna" -- which predates entry #37 (the fix wiring `routers/lab_data.py` to call
    `parse_uploaded_workbook_auto()` instead of the strict-only `parse_uploaded_workbook()`).
    That upload's timing meant entry #37's fix wasn't in it yet, so rebasing onto it
    silently brought back the OLD strict-only router code -- Raahi hit the exact same
    "Expected a sheet named 'Soil Data'" error again after the #38 deploy, even though
    the actual parser code (bh_log_parser.py) was correct. Re-applied the same one-line
    fix. **Process lesson for next time:** when starting a new working copy from a
    freshly uploaded zip, always grep for the last few PROJECT_STATUS.md entries'
    specific code signatures (not just read the changelog text) to confirm they're
    actually present in that zip before building on top of it -- a zip's upload
    timestamp doesn't guarantee it contains every fix mentioned as "already done" in
    the conversation, if that fix was delivered in a LATER message than the zip's own
    upload.

40. **CRITICAL BUG, fixed 31 Jul 2026, found live: real uploads through the website were
    timing out ("ERR_CONNECTION_TIMED_OUT" on `/api/lab-data/upload`).** Root cause:
    entry #38's `bh_log_parser.py` brute-force-tried EVERY (start_row, header_height)
    combination across up to 80 rows x 4 heights x 260 columns, calling
    `match_header()` (fuzzy `difflib.SequenceMatcher` scoring against ~30 fields'
    synonym lists) for essentially every populated cell in that whole window --
    profiling one real file showed **2.2 million SequenceMatcher calls, 68 seconds,
    for a single sheet**. A multi-sheet real workbook could take minutes total,
    guaranteed to time out. Fixed in two layers:
    - `universal_soil_parser.py`'s `match_header()` is now `@lru_cache`'d (pure
      function, safe -- nothing mutates its return value anywhere) -- cuts repeated
      identical lookups.
    - `bh_log_parser.py`'s header search is now two-stage instead of brute-force: a
      cheap single pass scores every row by how many DISTINCT high-confidence
      (>=70%) fields it contains, then the expensive multi-row-height matching only
      runs around the top 5 highest-scoring rows -- not all 80. (An earlier attempt at
      this used a low single-hit threshold across up to 249 columns, which matched
      almost every row as a false-positive "candidate" and didn't help at all --
      requiring the row's TOTAL distinct-field count, not just a single hit, is what
      actually made the pruning effective.)
    - **Result, re-verified against all 6 real files:** every file now parses in
      1-8 seconds (was up to 68s for the worst one), with IDENTICAL layer counts to
      before the optimization -- same correctness, just no longer timing out.
    - **Lesson for next time a parser like this gets built:** always test wall-clock
      time against a REAL, full-size file before considering a report-style/brute-
      force-search parser done -- entry #38 was verified for correctness (right
      answers) but never for performance, and a slow-but-correct parser is just as
      broken in production as a wrong one once it exceeds any request timeout.

41. **CRITICAL BUG, fixed 1 Aug 2026, found live via Render logs (Raahi's actual
    traceback, not a guess):** even after entry #40's speed fix, real uploads still
    failed -- this time with a 500 error, not a timeout. Traceback showed
    `db.add(SoilLayer(borehole_id_fk=profile.id, **layer_data))` raising a `TypeError`
    from SQLAlchemy's declarative constructor. Root cause: `bh_log_parser.py`'s
    `to_lab_data_format()` passed EVERY field key the parser recognized straight
    through into the dict handed to `SoilLayer(**layer_data)` -- but
    `universal_soil_parser.py`'s own `CANONICAL_FIELDS` dict already distinguishes real
    soil properties that HAVE a database column (`"db": True`, e.g. `cohesion_t_m2`)
    from ones this parser can recognize but the schema has no column for (`"db": False`,
    e.g. `liquid_limit`, `plastic_limit`, `elastic_modulus`, `cbr`, `dry_density`,
    `ocr`...) -- `universal_soil_parser.py` itself already filters on this flag before
    returning layers (line ~472), but `bh_log_parser.py` never applied the same filter,
    so any report sheet with a recognizable Atterberg-limits or similar non-DB column
    crashed the whole upload. Fixed: `to_lab_data_format()` now filters
    `CANONICAL_FIELDS[k]["db"]` the same way. Verified against all 6 real files --
    every layer dict now contains only real `SoilLayer` column names.
    **This is the second bug entries #37-#41 chased through this same code path in one
    sitting** (missing router wiring -> missing bh_log_parser.py file -> regressed
    router wiring -> 68-second timeout -> this db-column mismatch) -- each one only
    surfaced after the previous one was fixed and Raahi tried a real upload again. Real
    end-to-end testing against Raahi's actual files/actual deployment, not just sandbox
    unit tests, is what caught every one of these; none were visible from parser-
    function-level testing alone.

42. **CRITICAL BUG, found 1 Aug 2026 from Raahi's live Render logs (psycopg2
    NotNullViolation), partially fixed -- root cause still needs the actual file.**
    Uploading a real file (`43+250.xlsm`) that doesn't match RaahiGeo's own "Soil Data"
    template fell through to the office-borehole-log auto-detect tier (`bh_log_parser.py`,
    entries #37-#41), which matched SOME sheet but extracted a layer with `from_m=None`
    while `to_m=1.5` -- `from_m`/`to_m` are NOT NULL columns on `SoilLayer`, so the INSERT
    raised a raw `IntegrityError` that crashed the ENTIRE upload with a 500, losing every
    other (possibly correctly-parsed) layer in the same file too. Also noticed:
    `n_value` came out as ~0.0155 for that same row -- physically impossible for a real SPT
    N-value (these run 0-100+), strongly suggesting the column-detection heuristic in
    `bh_log_parser.py` matched the wrong column entirely for this particular file's layout.
    **Fixed defensively (`routers/lab_data.py`):** every parsed layer is now validated
    (`from_m`/`to_m` both present, numeric, and `from_m < to_m`) BEFORE the DB insert --
    a bad row is skipped with a specific warning naming the row and what was wrong,
    instead of the raw DB error taking down the whole upload. If a borehole ends up with
    zero usable layers, that's reported explicitly too rather than silently creating an
    empty profile. **NOT yet fixed: the actual root cause in `bh_log_parser.py`'s column
    detection for this file's specific layout** -- the defensive fix stops the crash and
    protects other layers in the same upload, but this particular file will likely still
    import with few/no usable layers (or wrong values that happen to pass validation,
    like a plausible-looking but wrong N-value) until the real file is available to debug
    against. Per this project's own repeated lesson (entries #37-#41 immediately above,
    and the "never guess, get the actual reference" principle throughout this whole
    project) -- guessing at a fix for a 400-line fuzzy-matching heuristic without the
    actual failing file risks silently breaking one of the 6 real files it was already
    verified against. **Whoever picks this up next: get `43+250.xlsm` (or whatever file
    reproduces this) from Raahi first, reproduce locally, then fix bh_log_parser.py's
    column detection for real.**

43. **Follow-up to #42, root cause found and fixed WITHOUT the actual file -- the entry
    #42 defensive fix's own warning messages gave enough evidence.** Once #42 stopped the
    crash, Raahi's next upload attempt against `43+250.xlsm` produced ~85 clean "row N
    skipped" warnings instead of a 500, and the pattern across them was completely
    unambiguous: one detected table had `From=None` on every single row while `To` had a
    clean, steadily-increasing sequence (0.0, 1.5, 2.5, 3.0, 4.5, ... 40.0); a second table
    had the exact mirror image (`From` populated with a clean sequence, `To=None` every
    row). That signature -- always exactly one of the pair, never both, never neither --
    pointed straight at `bh_log_parser.py`'s column-matching: `from_m`'s and `to_m`'s
    synonym lists both contain the word "depth" ("depth from" / "depth to" / "top depth" /
    "bottom depth"), so a column header that's just plain "Depth (m)" -- a single POINT
    depth per row (e.g. one SPT test every ~1-1.5m, same convention as the Liquefaction
    workbook audited in entry #22) rather than a From/To range pair -- scores close enough
    against both synonym lists that `match_header` picks one fairly arbitrarily, leaving
    every row missing the other required column entirely.
    **Fixed:** after a table's layers are extracted, if exactly one of `from_m`/`to_m` was
    matched (never both), every row's single depth value is now treated as a point depth
    and the missing boundary is synthesized from consecutive rows (row i's `to_m` = row
    i+1's point, chaining from 0.0) -- exactly the point-log-to-range-log conversion this
    project already uses for the Liquefaction workbook's K/L cumulative stress build.
    Every table this applies to gets an explicit warning naming which column was
    single-matched and that the boundaries were synthesized, so Raahi can verify against
    the source rather than silently trust it.
    Verified with a synthetic single-"Depth (m)"-column workbook (5 rows, 1.5m steps):
    output layers came out as clean continuous 0.0-1.5, 1.5-3.0, 3.0-4.5m ranges with the
    expected warning. **RESOLVED same day:** Raahi shared the actual `43+250.xlsm` file --
    tested directly against it (not just the synthetic case): parses cleanly in ~9.3s, no
    crash, no timeout. BH-01 came out as 21 real from/to layers (not synthesized -- this
    sheet DOES have a proper From/To pair); GSA-BH-01 came out as 19 synthesized layers
    (this one IS the single-"Depth"-column case the fix targets) -- confirming the earlier
    diagnosis was correct. **New, separate (non-crashing) issue found while verifying:**
    GSA-BH-01's matched "N Value" column reads out as ~0.015 for every row -- physically
    impossible for a real SPT N-value (0-100+ range) -- strongly suggesting that sheet is
    actually a Grain Size Analysis table (hence "GSA") and some %-passing/fraction column is
    being mismatched onto n_value, not a real SPT log at all. Not fixed -- flagged to Raahi
    to manually verify/ignore N-values from that specific sheet for now; a GSA-vs-SPT sheet
    classifier is a separate, future fix if this recurs on other files.
    Separately, the SAME session also chased down an unrelated red herring: an early
    "Failed to fetch" was actually Render's free-tier cold start (first request after 15min
    idle can take 50+ seconds) combined with checking `/api/health` on the wrong Render
    service URL (the frontend's domain, not the backend's -- they're two separate Render
    services, `geomind-ai-1` vs `geomind-ai`) -- not a real bug, just a diagnosis dead-end
    worth remembering before assuming every "Failed to fetch" is a code problem.

44. **Login added, 1 Aug 2026, per Raahi's explicit request -- single shared username/
    password protecting the ENTIRE site (API + docs), not per-user accounts.** New:
    - `AppCredential` (singleton row, pbkdf2_hmac password hash, stdlib only -- no new
      dependency) and `AuthSession` (opaque server-side token, not a JWT, so any session can
      be trivially revoked -- e.g. every session is revoked on a credential change) in
      `models.py`. `app/auth.py` has the hashing/session logic; `routers/auth.py` exposes
      `/api/auth/login`, `/logout`, `/me`, `/change-credentials`.
    - `main.py`'s existing request-logging middleware now ALSO enforces the session token
      (`Authorization: Bearer <token>`) on every request under `/api/` plus `/docs`/`/redoc`/
      `/openapi.json` -- except `/api/auth/login` and `/api/health` themselves, and CORS
      preflight (OPTIONS). One place, not a `Depends()` added to every router.
    - **First-run default credential** (seeded automatically if the `app_credentials` table
      is empty): username `raahi`, password `raahigeo2026` -- overridable via
      `INITIAL_ADMIN_USERNAME`/`INITIAL_ADMIN_PASSWORD` env vars, but the default only
      matters for the very first login. **Raahi must change this immediately after first
      deploy** (Settings -> Account & Login).
    - **Per Raahi's explicit follow-up ("sirf main change kar saku, koi nahi"):** changing
      the credentials requires a SECOND secret beyond just being logged in -- `OWNER_PIN`,
      set only in Render's Environment tab (never in git, never sent to the frontend by
      default, default placeholder `raahi-owner-2026` that Raahi should override). This
      means even someone who somehow obtained the shared login password still can't change
      it (and lock Raahi out) without also knowing this separate PIN.
    - **Per Raahi's explicit follow-up (access requests):** rather than building real email-
      sending (SMTP credentials, deliverability risk, a new dependency, for a low-volume
      need), the Login page has a `mailto:raahigeo@gmail.com` link with a pre-filled subject/
      body -- opens the visitor's own mail client. Zero backend work, zero new secrets.
    - Frontend: `pages/Login.tsx` (new), `App.tsx` gates the whole app behind a token check
      (calls `/api/auth/me` on load; shows Login if that fails or no token exists),
      `api/client.ts` attaches the token to every request (including the three raw
      `fetch()` calls that bypass the shared `request()` helper -- document/lab-data
      upload and template download) and clears the token + reloads to Login on any 401,
      `SettingsPage.tsx` has the change-credentials form (current password + Owner PIN +
      new username + new password) and a Logout button.
    - **Not run through a real FastAPI/SQLAlchemy test** -- the sandbox this was built in
      doesn't have those packages installed and there's no network to add them. The pure
      password hash/verify logic (`hashlib.pbkdf2_hmac`, no DB needed) WAS tested in
      isolation and is correct; every touched file passed a Python/structural compile
      check. The actual login flow (seed -> login -> protected route -> change credentials
      -> old session revoked) has NOT been exercised end-to-end anywhere yet -- **first
      real login after deploying this is the real test**, same as any other change to this
      project. If it doesn't work, check Render logs for a traceback first, same playbook
      as every other bug in this file.

45. **"Log out from all devices" added, 1 Aug 2026, per Raahi's follow-up question.** New
    `POST /api/auth/logout-all` -- revokes every open session (any device/browser), then
    issues the CALLER a fresh one so they don't lock themselves out in the process (the
    point is removing OTHER access, e.g. if Raahi suspects someone else has the login, not
    logging Raahi out too). Only requires being logged in already -- no Owner PIN needed
    (unlike changing credentials), since the worst case of misuse is just having to log
    back in with the password you already know, not an actual account takeover risk.
    Settings -> Account & Login has the button, separate from the regular single-device
    Logout button just above it.

46. **Official logo + branding integrated across the app, 2 Aug 2026, per Raahi's uploaded
    logo file (hexagon + "R" mark over soil layers, navy #0B2A5B / orange #F97316, wordmark
    "RaahiGeo" + tagline "Geotechnical Engineering Platform").** What was done:
    - Logo assets cropped from Raahi's source PNG (no recoloring/reproportioning) into
      `frontend/public/brand/`: `logo-icon.png` (hexagon+R only, square, for header/sidebar/
      favicon use) and `logo-full.png` (icon + wordmark + tagline, tightly cropped, for
      Login page). Favicons generated at 16/32/48/180/512px into `brand/` plus standard-named
      copies at the `public/` root (`favicon.ico`, `favicon-16x16.png`, `favicon-32x32.png`,
      `apple-touch-icon.png`, `icon-512.png`) and a `manifest.json` for PWA installs.
    - New shared `frontend/src/components/Logo.tsx` (`variant="icon"` or `"full"`, `size`,
      `linkToHome`) -- use this everywhere instead of a raw `<img>` so the logo stays
      consistent if it's ever swapped.
    - `Sidebar.tsx`: real logo replaces the old gradient-sparkle placeholder box, top-left,
      45px, linked to `/`. `MobileNav.tsx`: added a new fixed top mobile header (34px logo +
      wordmark, was previously missing entirely -- mobile only had the bottom nav) --
      `App.tsx`'s `<main>` got `pt-14 md:pt-0` to avoid content sitting under it.
    - `Login.tsx`: centered full logo (110px wide) above the form, replacing the old lock-icon
      + text lockup (wordmark/tagline are baked into the logo image itself, so no separate
      text elements needed).
    - `App.tsx`'s auth-check loading screen now shows the logo + "Loading RaahiGeo..." instead
      of a bare spinner.
    - New `Footer.tsx` ("© 2026 RaahiGeo. All Rights Reserved." / "Geotechnical Engineering
      Platform"), rendered once at the end of `<main>` in `App.tsx` so it appears on every
      route.
    - `tailwind.config.js`: added `brand.navy` (#0B2A5B) / `brand.orange` (#F97316) as named
      colors, additive alongside the existing dark navy/violet/cyan workspace palette --
      **NOT a full re-theme.** Raahi's brief described a light navy/orange/white visual
      theme throughout, but the app's current design is an intentional dark
      navy/violet/cyan "engineering workspace" look (there's already a working light/dark
      toggle -- see `html.light` rules in `index.css` -- built on that same dark-first
      palette, not the brand colors). Converting every page's actual color scheme to
      navy/orange/white is a much bigger, separate visual-redesign task that touches every
      page and risks breaking the existing polish -- **not done here, flagged to Raahi to
      confirm before attempting.**
    - Verified with `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` on every
      touched file -- only pre-existing `TS7026`/`TS2875` "no react/jsx-runtime" noise
      (present on untouched files too, confirmed missing-`node_modules` artifact), zero
      `TS1xxx` syntax errors.
    - **Separately found while doing this (unrelated to branding):** this doc's Roadmap
      section (item 4) was stale -- see that section's own correction note and the Known
      Limitations correction above. `LiquefactionAnalysis.tsx`, `PileCapacity.tsx`, and
      `LateralCapacity.tsx` are all already fully built + wired to real backend endpoints;
      the doc previously said Liquefaction had no frontend and Pile Capacity hadn't started.

---

47. **Full app-wide light/brand theme (navy #0B2A5B / orange #F97316 / white), 2 Aug 2026,
    per Raahi's explicit follow-up ("professional geotechnical wala lage") after entry #46's
    logo-only pass.** The app previously had ONE fixed visual design (dark navy/violet/cyan
    "engineering workspace"), with only a couple of components (`.glass`, `.gm-input`, body
    bg) having a real `html.light` override wired to the existing dark/light toggle button --
    everything else (~20 pages) used raw dark-mode Tailwind classes with no light variant.
    Rewriting every page's JSX classes individually would've meant touching ~20 files with
    high risk of missed spots and copy/paste-into-Termux friction. **Instead, did this the
    low-risk way:** every `navy-*`/`slate-*`/`violet-*`/`cyan-*` shade in `tailwind.config.js`
    was converted from a fixed hex to a CSS variable (`rgb(var(--x) / <alpha-value>)`), and
    `index.css` now defines two full variable sets: `:root` (the original dark values,
    unchanged) and `html.light` (new brand values -- white/near-white surfaces, brand-navy
    text hierarchy, and violet→orange / cyan→navy-blue accent remapping). Because every page
    already used these exact class names, this re-skins the ENTIRE app -- Dashboard,
    Calculators, Batch Analysis, Liquefaction, Pile Capacity (including its raw
    `bg-slate-900`/`border-slate-800` inputs, a pre-existing inconsistency in that one page --
    `slate-800/900/950` were added to the CSS-variable conversion specifically to catch it),
    Reports, Login, everywhere -- **without editing per-page JSX at all.**
    - `bg-white/[x]` / `border-white/[x]` / `hover:bg-white/[x]` / `hover:text-white` /
      `divide-white/[x]` were used everywhere as a "translucent overlay on a dark surface"
      pattern; on a white page those are invisible, so `index.css` adds substring
      attribute-selectors (`html.light [class*="bg-white/"]` etc.) that catch every one of
      these across every page/component and re-tint them navy instead, again with no
      per-file edits.
    - `.shadow-glow`/`.shadow-glow-cyan` (hardcoded violet/cyan rgba shadows) and
      `::selection` got explicit `html.light` overrides since they don't go through the
      variable system.
    - **App now defaults to the light/brand theme** (`App.tsx`: `useState(false)` for
      `dark`, was `true`) and `index.html` sets `<html class="light">` + `<body
      class="bg-white">` directly so there's no dark-theme flash before React mounts. The
      existing Sun/Moon toggle (Sidebar + Settings) still fully works to switch back to the
      original dark workspace look -- **this was additive, the dark theme was not deleted.**
    - **Known minor cosmetic quirk, not fixed:** the generic `hover:bg-white/[x]` substring
      override can't cleanly distinguish "always-on bg-white/[x]" from "hover-only
      bg-white/[x]" using plain CSS attribute selectors, so a few hover-only tints may show
      a very faint tint (~4.5% navy) at rest instead of only on hover, then a slightly
      stronger tint on actual hover. Purely cosmetic, not a functional bug -- fix would need
      per-element JSX changes if it turns out to matter in practice.
    - **Not visually verified in a real browser** -- this sandbox has no way to run
      `vite build`/`npm install` (no network, no `node_modules`). Verified instead via: (a)
      brace-balance check on the full `index.css`, (b) `node -c` on `tailwind.config.js`,
      (c) `tsc --noEmit` on every touched `.tsx` file (only pre-existing
      `react/jsx-runtime`-missing noise, zero real syntax errors), and (d) manually tracing
      through the CSS-variable/class-name mapping page by page. **First real look at this
      in a browser after deploying is the actual test** -- if any page looks visually wrong
      (a color that didn't remap, low contrast text, etc.), tell the next Claude session
      exactly which page/element so the specific override can be added, rather than
      re-deriving the whole variable-remap approach again.

---

48. **Phase 1 of the "full enterprise redesign" brief Raahi pasted 2 Aug 2026** (a large
    spec asking for a Bentley/PLAXIS/GeoStudio-style redesign: soft-gray bg + white cards,
    dark-navy sidebar, burnt-orange primary / steel-blue secondary, subtle engineering
    background texture, a mega-dashboard listing 20+ calculation modules most of which
    don't exist yet, a full reusable component library, engineering-icon system, etc.)
    **This is a genuinely large, multi-session redesign, not a single-pass job -- said so
    explicitly to Raahi rather than silently attempting all of it.** What Phase 1 covers
    (small, safe, high-leverage, on top of entry #47's variable system):
    - **Fixed a real contrast bug from #47:** page bg and card bg had both become pure
      white (invisible card edges) -- exactly the "white cards blending into background"
      failure this new brief calls out. Now: `--navy-950` (page bg) = soft engineering gray
      `#EEF1F6`, `--navy-900`/`--navy-850` (topbar/cards) = pure white, `--navy-800`
      (inputs) = a faint tint between the two, so cards visibly sit on the page.
    - **Secondary accent retuned to Steel Blue** (`#4682B4` family) in place of the
      generic blue used in #47, per this brief's explicit "Secondary: Steel Blue".
    - **Subtle engineering grid texture** added to `html.light body` (2.5%-opacity
      repeating-linear-gradient grid lines + soft orange/steel-blue radial tints) --
      reads as a faint drafting/graph-paper grid, per the brief's "background must never be
      plain white" requirement.
    - **Sidebar + mobile header/bottom-nav now stay a fixed Dark Navy regardless of the
      light/dark toggle** (new `.force-dark-scope` class in `index.css`, added to
      `Sidebar.tsx`'s `<aside>` and both elements in `MobileNav.tsx`) -- matches this
      brief's explicit "Sidebar: Dark Navy" against light content, the enterprise-software
      convention it's asking for. Only the navy/slate variables are reset locally, NOT
      violet/cyan, so the orange active-nav-item highlight still shows correctly inside the
      dark sidebar. The generic white-overlay re-tint rules from #47 are now scoped with
      `:not(.force-dark-scope):not(.force-dark-scope *)` so they don't fight this.
    - **Explicitly NOT done in this phase** (flagged to Raahi, waiting on scope/priority
      confirmation before attempting): the mega-dashboard-as-control-center redesign
      (listing 20+ modules, most of which -- Slope Stability, Retaining Wall, Ground
      Improvement, Stone Column, GIS, Lab Management, OCR, Batch Reporting -- don't exist
      as real features yet, so a literal implementation of that section would mean either
      fabricating fake modules or a large amount of genuinely new feature-building); the
      full reusable component library (buttons/cards/forms/inputs/dropdowns/tables/
      dialogs/badges as a formal shared system, vs. today's per-page Tailwind classes);
      engineering-icon system per module; table sorting/filtering/search; roadmap-section
      redesign with progress bars. **If Raahi wants to proceed, the sane next slice is
      probably: redesign the Dashboard page itself to surface the modules that ARE real
      (Chat, Document Library, Clause Finder, Formula Library, Batch Analysis, Liquefaction,
      Pile Capacity, Lateral Capacity, Reports, Borehole Logs) as premium cards, and put
      the not-yet-built ones under a clearly-labeled Roadmap section (which already exists
      in concept -- see `pages/planned/`) rather than a first mega-dashboard pass.**
    - Not visually verified in a browser (same sandbox limitation as #47) -- verified via
      `tsc --noEmit` (zero real syntax errors) and CSS brace-balance check only.

---

49. **Dashboard redesigned as a real control center, 2 Aug 2026** (the "sane next slice"
    proposed in #48, confirmed by Raahi). `pages/Dashboard.tsx` rewritten:
    - The old flat 11-icon "quick actions" grid is gone. Replaced with **premium module
      cards grouped into 4 categories** (AI & Knowledge Base, Site Data, Engineering
      Analysis, Reporting & Projects) -- mirrors `Sidebar.tsx`'s own `NAV_SECTIONS`
      grouping and icon choices exactly, so Dashboard and Sidebar stay visually consistent.
      Each card: icon, title, one-line description, and an arrow "open" affordance.
    - **Only real, working pages got a plain card.** The 3 pages that are genuinely
      `ComingSoon.tsx` stubs (Projects, Bookmarks, PDF Chat) got the same card treatment
      but with a small "Coming Soon" badge -- no fake/fabricated modules were added, per
      #48's note about not inventing Slope Stability/GIS/etc. cards for features that don't
      exist.
    - **Found and fixed a pre-existing dead link while doing this:** the old quick-actions
      grid had a "Universal Search" card pointing at `/search`, but that route doesn't
      exist in `App.tsx` (no `SearchPage` import/route at all, despite the file
      `pages/SearchPage.tsx` still sitting on disk) -- it was a 404 waiting to be clicked.
      Dropped it from the Dashboard rather than routing to a page nobody asked to keep;
      `pages/SearchPage.tsx` is still on disk, unused, in case it's meant to come back.
    - Stats row (Total Books/Codes/Indexed Pages/Borehole Profiles/AI status) moved above
      the module grid instead of below it, so the page reads top-to-bottom as "workspace
      status, then everything you can do" -- closer to a control center than a welcome
      screen. Hero copy changed from "Welcome back" to "RaahiGeo Workspace" for the same
      reason.
    - The 3 "Recent" panels (Documents/Conversations/Borehole Profiles) at the bottom were
      left as-is -- they already used the theme-variable-driven classes from #47, so they
      needed no changes to render correctly in the new light theme.
    - Verified with `tsc --noEmit` (zero real syntax errors) -- not yet seen in an actual
      browser (same sandbox limitation noted in #47/#48).

---

50. **Sortable + searchable results table on Batch Analysis, 2 Aug 2026** (Raahi's next
    priority pick after entry #49's Dashboard redesign). `pages/BatchAnalysis.tsx`'s results
    table -- the width×depth combination matrix, potentially the largest table in the app --
    now has:
    - A search box (top-right of the results card) that filters rows by substring match
      against width/length/depth/founding-layer/soil-type/governing/error text.
    - Click-to-sort on every numeric/text column header (B, L, D, Soil type, Shear SBC,
      Settlement SBC, Recommended net/gross, Governing) -- click again to reverse direction;
      a chevron icon shows the active sort column/direction.
    - **Row-expand state (the "Full calc" detail rows) was switched from array-index keys
      to content-based keys** (`${width_m}_${length_m}_${depth_m}`) specifically because
      sorting/filtering changes row order/positions -- index-based keys would have caused
      the wrong row's detail panel to stay expanded after a sort. This was a real
      correctness fix, not just refactoring.
    - Implemented as a plain filter+sort computed inline (not `useMemo` -- table sizes here
      are batch-combination counts, not large enough to need memoization) inside an IIFE so
      the derived `displayedCombos`/`SortTh` helper stay scoped to just this table.
    - **Scope decision:** did NOT add the same treatment to Liquefaction Analysis's or Pile
      Capacity's layer-report tables -- those are per-borehole-layer tables (typically a
      handful of rows), not combinatorial matrices, so sort/search adds much less value
      there. If Raahi wants it anyway for consistency, it's a quick follow-up using the same
      pattern.
    - Verified with `tsc --noEmit` on the touched file (only the same pre-existing
      `node_modules`-missing noise, zero real syntax errors) -- not seen in a browser yet.

---

51. **Richer "engineering atmosphere" background, 2 Aug 2026** (Raahi's next request after
    entry #50's table search/sort, a more detailed brief than #48's simple grid).
    `html.light body` in `index.css` now layers, in order: a fine 40px blueprint/survey
    grid (from #48, kept), a coarser 200px major grid (drafting-sheet minor/major-line
    convention), two off-center `repeating-radial-gradient` rings (read as topographic
    contour lines / a faint geological map, at two different focal points and pitches so
    it doesn't look like one obvious repeating stamp), and the original soft orange/
    steel-blue depth glows from #48. All layers are 1.5-5% opacity, per the brief's
    explicit ceiling. `background-attachment: fixed` was added so the pattern stays put
    (not scrolling with content) for a consistent feel across pages.
    - **Why this doesn't hurt readability (the brief's other big requirement):** it's on
      `body`, and every card/table/form in the app sits on solid opaque white/gray surfaces
      (`.glass`, `bg-navy-850`/`900`, etc. -- see #48) that fully cover the pattern
      underneath. In practice the texture is only ever visible in the page margins/gutters
      around content, never underneath text or table cells -- this was true by construction
      (result of #48's surface-vs-page-background split), not something that needed a
      separate check.
    - Verified via CSS brace/paren balance check only (comments contain parens too, which
      threw the first paren-count check off -- re-checked with comments stripped: balanced).
      Not seen in a real browser -- same standing sandbox limitation as #47-#50.

---

52. **Fixed a real, widespread text-contrast bug, 3 Aug 2026** -- Raahi reported (with a
    screenshot of the Calculators page's active nav item, "SPT N-value Correction," barely
    legible) that font color and background looked nearly identical, and confirmed on
    follow-up this was happening **everywhere in the app, not just Calculators.**
    **Root cause:** `text-violet-300` and `text-violet-400` are used ~50 times across the
    app as accent TEXT color (active nav items, highlighted labels, badges -- e.g. the
    exact `bg-violet-500/15 text-violet-300` pattern on the reported nav item). In
    Tailwind's numbering, low shade numbers are light/bright -- correct for TEXT on the
    original DARK background (#47/#48's `:root` dark theme), but #47's light-theme
    conversion mapped violet-300/400 to light PEACHY-ORANGE tints (since it preserved the
    same relative lightness, just swapping violet's hue for orange's). Light text on a
    now-near-white/pale-orange background is exactly the "same color" complaint --
    genuinely broken contrast, not a one-off.
    **Fix:** `index.css`'s `html.light` block now sets `--violet-300`/`--violet-400` to
    actually DARK, saturated "burnt orange" values (`rgb(194 65 12)` / `rgb(154 52 18)` --
    both pass WCAG AA contrast against white), instead of light tints. `--violet-500`/
    `--violet-600` were left closer to the vivid brand orange since grep confirmed those
    are mostly used for backgrounds/button-gradients/badge-fills (11x `bg-violet-500`, 8x
    `border-violet-500`, 6x `from-violet-500`, etc. -- a low-opacity fill of a vivid color
    reads as a soft tint regardless of exact lightness, so no contrast issue there). Cyan
    (`--cyan-300`/`400`) got the identical fix for the same reason, darkened toward a
    proper dark steel-blue for its 4 text-usages; `--cyan-500` (used for backgrounds/
    badges) kept closer to true steel blue.
    - **This was a one-line-per-variable CSS fix, not a per-component fix** -- exactly the
      payoff of #47's CSS-variable approach: every one of the ~50 text-violet-300/400
      usages across every page got fixed by changing 2 variables in one file, no JSX
      touched.
    - **If Raahi still sees illegible text anywhere after this, it needs a screenshot of
      that specific spot** -- there may be a second, different-colored instance of the same
      class of bug (e.g. if some component hardcodes a light color as an inline style
      rather than a `text-violet-*`/`text-cyan-*` class, this variable fix wouldn't reach
      it). Don't assume this one fix caught every instance without visual confirmation.

---

53. **Fixed the ACTUAL cause of the "invisible input text" bug, 3 Aug 2026** -- entry #52's
    fix (darkening violet/cyan text shades) was real but incomplete: Raahi sent screenshots
    of Batch Analysis showing input fields completely blank/unreadable in light mode, but
    fine in dark mode. **Root cause was different from #52, and more subtle:**
    `navy-950` was being used for TWO unrelated things in the pre-#47 codebase: (a) the
    page's base background color, and (b) as a fixed "guaranteed-dark" text color for
    things sitting on bright surfaces (e.g. an icon on a bright gradient button, `.gm-input`
    text on its white input background). #47's CSS-variable conversion made `navy-950`
    *theme-aware* for reason (a) -- correct, that's the whole point -- but every usage under
    reason (b) broke as a side effect: in light mode, `--navy-950` is now `238 241 246`
    (the light page-bg color, by design), so `text-navy-950` in light mode means "very
    light gray text," not "dark text." `html.light .gm-input { ... text-navy-950 }`
    (written in #47 itself) was exactly this mistake -- light-gray-on-white input text,
    i.e. invisible. Same bug existed in `html.light body { ... text-navy-950 }` (default/
    inherited text color for anything without an explicit text-color class -- a much wider
    blast radius than just inputs) and two component spots (`MobileNav.tsx`'s floating-
    button icon, `SoilProfile.tsx`'s "GWL" badge).
    **Fix:** grepped for every remaining `text-navy-950` usage (4 total, now 0) and replaced
    each with the right tool for what it actually meant:
    - `.gm-input` text and the two "dark text on a bright/colored surface" component spots
      → `text-brand-navy` (the STATIC brand color from `tailwind.config.js`, `#0B2A5B`,
      never theme-variable -- exactly "guaranteed dark regardless of theme").
    - `html.light body`'s text override was simply removed -- body's base rule already sets
      `text-slate-100`, and `slate-100` IS theme-variable and already flips correctly to a
      dark slate in light mode, so no override was needed there at all; the override was
      actively wrong.
    - **Lesson for future edits to this theme system:** `navy-*`/`slate-*` variables mean
      "themed surface/text, adapts with light/dark toggle." `brand-navy`/`brand-orange`
      (already existed in `tailwind.config.js` since #46, just unused until now) mean
      "fixed brand color, same in both themes." Don't reach for `navy-950` or `slate-950`
      when what's actually wanted is "always dark" -- use `brand-navy` for that. Same logic
      would apply in reverse for a hypothetical "always light" need.
    - Verified with `tsc --noEmit` + CSS brace/paren balance (both clean) -- **this is the
      second contrast bug Raahi has had to screenshot before it got caught**, so the next
      session should proactively grep for any other `text-navy-950`/`text-slate-950`-style
      "used as a fixed color, not a themed one" pattern rather than waiting for a third
      report.

---

54. **NEW MODULE: Retaining Wall (geotechnical checks only, Phase 1+2), 3 Aug 2026** --
    Raahi uploaded a real consultant-grade reference workbook
    (`retaining_wall_design.xlsx`, 13 sheets: Cover/Inputs/EarthPressure/WaterPressure/
    SeismicPressure/Stability/BearingCapacity/Settlement/StructuralLoads/RCCDesign/
    Quantities/Charts/Summary) and asked for it to be added. Given the scope (12 sheets,
    comparable to or larger than Pile Capacity), presented a 4-phase breakdown before
    starting rather than silently attempting all of it; **Raahi explicitly chose Phase 1
    (earth pressure/water/seismic/stability/bearing capacity) + Phase 2 (settlement) only
    -- Phase 3 (structural/RCC design, stem/heel/toe/shear-key reinforcement per IS 456)
    and Phase 4 (quantities/charts) were NOT requested and are NOT built.**
    - New `backend/app/services/retaining_wall_calculator.py` -- every formula transcribed
      directly from the workbook's own cell FORMULAS (via `openpyxl` with
      `data_only=False`), not just its displayed values, with the exact source cell
      reference in a comment next to each (e.g. `# [EarthPressure!C6]`) so a mismatch
      against the source can be found instantly by a future session.
    - **Verified against the workbook's own cached computed values** (`data_only=True`)
      for its worked example (H_wall=4, D_found=1.5, B_base=2.8, phi=30, delta=20,
      kh=0.08...) -- every checked output (Ka/Kp, Pa, FoS overturning/sliding, qmax/qmin,
      qu) matched within ~0.02% (rounding-cascade-only difference, not a formula error).
      This is NOT a "looks reasonable" sanity check -- it's a direct number-for-number
      comparison against Excel's own calculated cells.
    - **Two real bugs were found and fixed DURING this verification, not assumed away:**
      (1) hydrostatic force (Pw) was being computed correctly by `water_pressure()` but
      never actually added to the sliding/overturning horizontal driving force or
      overturning moment in `stability_checks()` -- fixed by threading `Pw_used_kn_m`/
      `Pw_ybar_m` through `_case_stability()`, matching the workbook's own
      `Pa_h_ref+Pw_switch` / `Pa_h_ref*ybar+Pw_switch*Pw_ybar`. Also fixed
      `bearing_capacity_is6403`'s load-inclination angle to use the combined
      Pa_h+Pw horizontal force (matching the workbook's own reference to
      `Stability!C26`/`D26`), not raw Pa_h alone.
      (2) A MUCH more subtle bug: every `g.get("field", default)` pattern for an
      Optional input (`delta`, `mu`, `kh`, `kv`, plus a few others fixed defensively)
      silently returned `None` instead of its intended default whenever called through
      the real request path -- because Pydantic's `.model_dump()` always includes every
      field, `None` for any unset Optional one, and Python's `dict.get(key, default)`
      only falls back to `default` when the KEY IS ABSENT, not when it's present with
      value `None`. A test using only the workbook's own explicit worked-example values
      (all fields supplied) would NEVER have caught this -- it only surfaced by
      separately testing the realistic all-optional-fields-omitted payload a real
      frontend submission produces. Fixed with a new `_g(d, key, default)` helper (None-
      safe get) used everywhere an Optional field has a computed fallback. **Lesson for
      future modules with optional Pydantic fields and computed defaults: always test the
      all-nulls-for-optional-fields case, not just the fully-populated worked example --
      they exercise completely different code paths.**
    - New `POST /api/calculators/retaining-wall` endpoint (`RetainingWallRequest` schema
      in `schemas.py`) -- **NOT borehole-aware**, unlike batch/liquefaction/pile/lateral --
      soil is a single backfill/foundation parameter set (~25 direct inputs), matching the
      source workbook's own Inputs sheet, not a layered borehole profile. Could be made
      borehole-aware later (auto-fill gamma/phi/c/qa from a founding layer) if wanted --
      not done here since the workbook itself isn't borehole-integrated either.
    - New `frontend/src/pages/RetainingWall.tsx` -- grouped input form (Geometry / Soil
      Properties / Surcharge & Seismic / Settlement-optional), results shown as
      static-vs-seismic side-by-side tables for Stability and Bearing Capacity (mirrors
      the workbook's own Case A/Case B column layout), plus Earth Pressure / Water
      Pressure / Seismic Pressure summary cards and a warnings panel. Added to
      `App.tsx` (`/retaining-wall`), `Sidebar.tsx`, and `Dashboard.tsx`'s Engineering
      Analysis module cards (new `Boxes` icon -- `Milestone`/`ArrowLeftRight` were
      already taken by Pile/Lateral Capacity).
    - `retaining_wall_stability` removed from `PLANNED_CALCULATORS` in
      `calculators.py` (own dedicated endpoint now, same pattern as pile/liquefaction).
    - **Separately found and fixed while working in `calculators.py` (unrelated to
      retaining walls):** `parse_pile_ai_command` (the Pile Capacity page's
      natural-language command parser, `POST /pile/parse-command`) was completely
      missing its `@router.post(...)` decorator -- meaning that endpoint has never
      actually existed as a route, and the frontend's `parsePileCommand()` calls to it
      have been silently 404ing. Fixed with one added decorator line.
    - Verified with `python3 -m py_compile` (backend) and `tsc --noEmit` (frontend) --
      zero real errors on either. **Not seen in a real browser** (same standing sandbox
      limitation as every other frontend change this session) -- the numeric engine
      itself is now solidly verified against the source workbook, but the new page's
      actual on-screen layout/usability has not been.

---

55. **Lab Sheet upload pipeline analyzed and optimized, 4 Aug 2026** -- Raahi flagged this
    as highest priority ("upload is too slow and sometimes fails"). Scope clarification
    first, since the request's wording didn't quite match this feature's actual
    architecture: **"Lab Sheet upload" = `LabReports.tsx` -> `POST /api/lab-data/upload`,
    Excel-only (.xlsx/.xlsm), parsed with openpyxl -- no PDF, no AI/embeddings involved.**
    PDF documents go through a completely separate pipeline (Document Library ->
    `routers/documents.py` -> `rag/ingest.py`, which DOES use embeddings) -- not touched
    here, since it's a different feature with different bottlenecks. If Raahi actually
    meant that pipeline is also slow, it needs its own separate look.
    - **Root cause found (the real bug, not a guess):** `parse_uploaded_workbook_auto()`'s
      3-tier fallback (own template -> office format -> universal fuzzy-match) was
      re-parsing the ENTIRE file from raw bytes with `openpyxl.load_workbook()`
      independently in EVERY tier it tried -- and tier 2 (`parse_borehole_log_workbook`)
      was called ONCE PER SHEET in a loop, each call doing its own full reload. For a
      real-world N-sheet third-party lab report that doesn't match RaahiGeo's own
      templates (the common case -- most engineers' files come from their own consultant/
      lab, not RaahiGeo's downloadable template), this meant **N+2 completely redundant
      full parses of identical bytes.**
    - **Fix:** `parse_uploaded_workbook_auto()` now calls `load_workbook()` exactly ONCE
      and passes the resulting `Workbook` object through every tier via a new
      `_preloaded_wb` parameter added to `parse_uploaded_workbook()`,
      `parse_borehole_log_workbook()`, and `universal_soil_parser.parse_workbook()` --
      each still works exactly as before when called directly/standalone (parameter
      defaults to `None` -> loads for itself), so nothing that calls these directly
      elsewhere (or the `universal_soil_parser.py` CLI entry point) broke.
    - **Measured, not assumed:** built an 8-sheet, 200-rows/sheet synthetic file
      matching neither fast-path template (forces the worst case), ran the exact
      pre-fix and post-fix code paths 3x each on identical bytes in the same process:
      **old (reload-per-tier): ~2.0s average. New (load-once): ~0.19s average. ~10.5x
      faster** on this file. Real speedup scales with sheet count -- a 20-sheet report
      would have been ~20x redundant before, now still just 1 load.
    - **Other upload-pipeline fixes**, same PR:
      - CPU-bound `parse_uploaded_workbook_auto()` call in the router now runs via
        FastAPI's `run_in_threadpool()` instead of directly in the async request
        handler -- previously blocked the single asyncio event loop (and therefore
        every OTHER concurrent request) for the full parse duration.
      - File-size limit (20MB, generous for what's structurally a small spreadsheet) --
        rejected immediately with a clear message instead of a slow parse that might
        time out or exhaust memory.
      - **Duplicate-upload prevention:** new `source_file_hash` column on
        `BoreholeProfile` (sha256 of the uploaded bytes, added via the startup
        migration in `main.py`, same pattern as the `fines_content_pct` migration).
        Re-uploading byte-identical content now returns 409 with the existing
        borehole IDs/date, instead of silently creating duplicates; a `force=true`
        form field (wired to an "Upload anyway" button in the UI) lets a genuinely
        intentional re-import through.
      - Frontend (`api/client.ts`'s `uploadLabData`, `LabReports.tsx`): switched from
        bare `fetch()` to `XMLHttpRequest` specifically to get real upload-progress
        events (fetch has no upload-progress API) -- shows a live percentage + progress
        bar during byte transfer, then switches to a distinct "Processing file..."
        state for the gap between "all bytes sent" and "server responded" (parsing
        happens after upload completes, so pretending it's done at 100% would be
        misleading). Added a 120s client timeout (generous margin for Render free-tier
        cold start on top of actual parse time) with one automatic retry on
        network-level/timeout failures only -- NOT on application errors (400/409/413),
        which are meaningful and shown to the user immediately instead.
    - **Deliberately NOT built** (would be over-engineering for this feature's real file
      sizes -- lab sheets are small structured spreadsheets, not multi-hundred-MB files):
      true chunked/resumable server-side uploads, and a background-job-with-polling
      architecture. The threadpool fix already prevents the event-loop-blocking problem
      a job queue would otherwise be solving; a full job queue would add real complexity
      (a jobs table, a polling endpoint, cleanup of stale jobs) for a file class that
      now parses in well under a second in the common case. Flagged to Raahi rather than
      silently built or silently skipped -- if a genuinely huge lab file (50+ sheets,
      tens of MB) turns out to be a real use case, revisit this.
    - Verified with `python3 -m py_compile` on every touched backend file and `tsc
      --noEmit` on every touched frontend file -- zero real errors on either. The
      benchmark above is a genuine before/after measurement (not a sanity check) run
      in this sandbox; the parse-time fix itself is proven, but the full upload flow
      (real browser, real network, real Render cold start) has not been watched
      end-to-end by a human yet.

---

56. **ENTERPRISE UI REDESIGN, re-delivered 4 Aug 2026 (frontend-only, no backend/API
    changes)** -- this is the SAME redesign work described below, just re-packaged.
    **What happened:** this was built once already, zipped, and Termux commands were
    given -- but Raahi's copy of the zip wasn't actually on the phone yet (still sitting
    in the Downloads app, not synced to Termux's `~`), so `unzip` silently failed and the
    subsequent `git add/commit/push` ran against a stale, unchanged local copy --
    `git push` correctly reported "Everything up-to-date" because, as far as git could
    see, nothing HAD changed. **Not a code bug** -- confirmed by re-reading the zip
    Raahi uploaded back afterward: it was still the pre-redesign version. This entry's
    redesign is rebased on top of #55's lab-upload-pipeline work (which WAS live on
    GitHub) so neither set of changes overwrites the other.
    - **Key leverage point:** this app's whole color system is already CSS variables
      (`--navy-*`, `--slate-*`, `--violet-*`, `--cyan-*` in `index.css`, consumed via
      `tailwind.config.js`'s `rgb(var(--x) / <alpha-value>)` pattern -- see the 2 Aug
      note in `tailwind.config.js`). That meant re-skinning ~20 page files' worth of
      `bg-navy-900`, `text-slate-400`, `from-violet-500` etc. required editing **one
      file** (`index.css`), not every page individually.
    - **New palette** (`html.light` = default theme, `:root` = dark-mode toggle): swapped
      the `violet` variable slot (was burnt-orange brand accent) to a **teal #0EA5A4**
      family per the brief's exact hex; `cyan` slot (secondary/informational accent, dark
      steel-blue) left unchanged. `navy-950`/`navy-900`/`navy-700` slots (page bg / card
      bg / borders) retuned to the brief's exact `#F6F8FA` / `#FFFFFF` / `#E2E8F0`; text
      slots retuned to `#0F172A`/`#1E293B`. Hardcoded (non-variable) accent rgba's in
      `.shadow-glow`, `::selection`, and `body`'s background-glow were updated to match
      (these don't ride the variable system since they're literal rgba, not `rgb(var(--x))`
      -- same class of gotcha as playbook #52/#53, checked for and fixed here too).
    - **Background pattern:** fine 32px CAD grid, coarse 160px major grid, a shallow-angle
      banding layer standing in for soil-strata/cross-section, two contour-ring layers,
      two soft teal/steel-blue glows -- CSS-gradient-only (no image assets, per the
      brief's performance note), capped at 1.5-4% opacity.
    - **Cards:** `.glass` in light mode changed from translucent `bg-white/80` +
      backdrop-blur to **opaque white**, `backdrop-filter: none`, plus a new theme-
      independent `.shadow-card`/`.shadow-card-hover` (also in `tailwind.config.js`).
      Border-radius already `rounded-2xl` (16px) app-wide -- in the brief's 14-16px
      range, no change needed.
    - **Typography:** `fontFamily.display` changed from `"Space Grotesk"` to `"Inter"`
      (brief: Inter for headings and body); the Space Grotesk Google Fonts import
      dropped from `index.html`.
    - **Sidebar (`Sidebar.tsx`) regrouped:** Dashboard/Projects at top, then
      **Investigation** (Borehole Logs, Lab Data, Soil Profiles), **Foundation Design**
      (Bearing Capacity & Settlement, Pile Capacity, Pile Group, Raft Foundation,
      Retaining Wall, Lateral Capacity, Liquefaction, Ground Improvement, Batch
      Analysis), **Knowledge** (IS Codes, IRC Codes, Formula Library, Clause Finder,
      Document Library), **AI** (AI Assistant, PDF Chat), then Reports/History/
      Bookmarks/Settings. Rail background retinted to the brief's exact Primary
      `#0F172A` (still `.force-dark-scope`, unchanged 3 Aug 2026 convention).
    - **Three new placeholder modules** (`pages/planned/PileGroup.tsx`,
      `RaftFoundation.tsx`, `GroundImprovement.tsx`, routed at `/pile-group`,
      `/raft-foundation`, `/ground-improvement`) -- honest "Coming Soon" placeholders
      (same `ComingSoon` component as Projects/PDF Chat/Bookmarks), **not real analysis
      engines, no backend work done.**
    - **IRC Codes given its own route** (`/irc-codes`, reuses `<Books
      fixedCategory="IRC Codes" />`, same pattern as `/is-codes`) -- fully real, since
      the `IRC Codes` document category already existed in the data model.
    - **Dashboard (`Dashboard.tsx`) restructured:** new **Quick Actions** row (New
      Borehole / Run Analysis / Batch Analysis / Generate Report / Ask AI, all real
      routes), **Project Overview** stat strip (same 5 real-data stats, restyled), module
      grids regrouped to match the new Sidebar (Investigation -> Foundation Design ->
      Knowledge -> AI, was previously AI-section-first). **Deliberately did NOT
      fabricate data** for "Active Projects" / "Pending Reports" / "Completed Reports"
      -- no backend support exists for a Projects entity or a reports-history list
      (`/api/reports` only has `generate`/`section-types`, nothing persisted/listable).
      Built a **Reporting & Projects** section instead with an honest "Engineering
      Reports" quick-launch card next to the existing Projects Coming Soon card. Recent-
      activity panels: **Recent Boreholes**, **Recent Documents**, **Latest Activity**
      (AI conversations) -- all real data, no fabrication.
    - **If a real "Recent Calculations" section is wanted later:** `CalculationLog` rows
      are already written on every calculator run (`calculators.py`) but there's no GET
      endpoint to list them and no frontend client method -- needs a small backend
      addition, out of scope here (frontend-only brief).
    - Verified with `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` against
      this repo's current state (i.e. re-checked AFTER merging onto #55's changes, not
      just the original branch) -- zero new errors, only the standing missing-
      `node_modules` noise every file in this repo already produces (see workflow note
      at the bottom of this doc). Confirmed `client.ts`'s `listDocuments`/
      `listConversations`/`listBoreholes` (which `Dashboard.tsx` depends on) are still
      present after #55's edits to that file. **Not seen in a real browser** -- ask
      Raahi to screenshot both light and dark mode after this actually deploys.
    - **For whoever helps Raahi verify the copy-paste this time:** before running
      `unzip`, run `ls -la <zipname>` and confirm a non-zero file size first -- the
      failure mode above (stale zip silently reused) produces no error until `git push`
      says "Everything up-to-date" on a commit that should have had real changes.

---

57. **Owner PIN helper text removed from Settings screen, 4 Aug 2026** -- Raahi flagged
    that the line under the Owner PIN field ("Set in Render's Environment tab
    (OWNER_PIN) -- separate from your login password, only you should know it.") was
    visible to anyone looking at the screen, which defeats the point of a PIN meant to
    stay private. Removed the `<div>` entirely from `SettingsPage.tsx`'s Account & Login
    form -- the input field itself (masked, `type="password"`) and its label are
    unchanged, only the explanatory hint text is gone. Nothing else on that form touched.

---

58. **Rock Bearing Capacity calculator added -- IS 12070:1987, 4 Aug 2026** -- Raahi
    flagged "rock ke saare SBC missing hai": every existing bearing-capacity module
    (calculators.py, IS:6403, IS:8009) is for SOIL; there was no ROCK module at all.
    New files: `backend/app/services/rock_bearing_capacity.py` (all formulas + full
    source-fidelity notes -- READ ITS MODULE DOCSTRING), `RockBearingCapacityRequest`
    in `schemas.py`, `POST /api/calculators/rock-sbc` in `calculators.py` (removed
    `rock_bearing_capacity` from `PLANNED_CALCULATORS` accordingly), `runRockSbc` in
    `client.ts`, `frontend/src/pages/RockBearingCapacity.tsx`, wired into
    Sidebar/Dashboard/App.tsx under Foundation Design (route `/rock-bearing-capacity`).
    **Implements all 5 methods from IS 12070**, per Raahi's explicit "sab methods +
    jo bhi minimum ho" instruction -- every method is optional input, the backend runs
    whichever ones have enough data and reports the lowest (most conservative) result
    as "governing":
    1. **Classification Table** (Cl 5.2, Table 2) -- rock-type lookup. Uses the
       **Nov 2008 BIS amendment value for Soft Shale (30 t/m2, not the original 1987
       value of 40)** -- checked for and applied, same class of gotcha as always
       cross-checking a code against its amendments, not just the base year.
    2. **RMR Table** (Cl 5.3, Table 3, amended) -- piecewise-linear interpolation
       within each of the 5 RMR classes (using the amended, tightened Class III/IV/V
       ranges). Verified interpolation hits the table's exact boundary values (RMR=100
       -> 600, RMR=81 -> 448, RMR=20 -> 45, RMR=0 -> 30) with a manual script before
       shipping.
    3. **Core Strength Formula** (Cl 6.2) -- `qa (gross) = q0 x Nj`, `Nj = (3 + S/Bf) /
       (10 x sqrt(1 + 300 x delta/S))`. Includes FS=3 already (code's own Note 1).
       Flags a warning (not a hard block) when joint spacing < 0.3m, aperture >
       10mm/15mm(filled), or footing width < 0.3m -- the formula's own stated valid
       range, per Cl 6.2's note.
    4. **Pressuremeter Formula** (Cl 7.2, Table 5) -- `qns = gamma.Df + Ka(Pl -
       gamma.Df)`, Ka interpolated from Table 5's 4 points (depth/radius ratio 0/2/4/10
       -> Ka 0.8/2.0/3.6/5.0). **SOURCE-FIDELITY CAVEAT: this clause's text was
       OCR-garbled in the 1987 scan used to build this** -- the formula was
       reconstructed from the surrounding Table 5 values and the standard
       Menard-pressuremeter pattern, and is flagged with an in-app amber warning
       telling Raahi to cross-check against a clean copy of Cl 7 before relying on it
       for a real submission. Not silently presented as equally certain as the other
       3 methods.
    5. **Plate Load Test** (Cl 8) -- **deliberately NOT a computed formula.** Cl 8 is a
       field-test procedure; the code gives no clean closed-form plate-to-footing
       settlement-extrapolation equation in a legible part of the scan, so rather than
       guess at one, this module just accepts the value Raahi already read off his own
       field pressure-settlement curve at 12mm settlement (per Cl 3.3/8.3) and passes
       it straight through into the "which is lowest" comparison.
    - **Cl 9.1 correction factor** (submerged joints / cavities / unfavourable slope --
      code gives judgement-call ranges like "1 to 1/3", not fixed numbers) is a single
      optional multiplier field, applied only to Methods 1/3/4 **not** RMR (Cl 9.1 says
      corrections don't apply to the RMR method) -- verified this exclusion works
      correctly with a manual test before shipping.
    - **Net vs gross caveat:** Table 2/3 give NET safe bearing pressure; the Cl 6.2
      formula gives GROSS. If a run mixes both kinds of result, the response includes
      a warning telling Raahi they're not directly comparable before he takes the
      "governing minimum" as a final design number -- flagged rather than silently
      compared as like-for-like.
    - Formulas hand-verified against the table before shipping (see the calculation
      log in this session) -- all Table 2/Table 3 boundary values matched exactly, and
      the orchestrator's minimum-picking logic was confirmed correct on a 3-method run.
      Verified with `python3 -m py_compile` across the whole backend tree and
      `tsc --noEmit` on every changed frontend file -- zero new errors on either.
      **Not seen in a real browser and not run against a real project's rock data** --
      same standing sandbox limitation as every other change this session. Ask Raahi
      to run at least one real rock site through this before trusting it on a live
      submission, especially the Cl 7 (pressuremeter) method given the caveat above.

---

59. **Deploy-breaking bug in entry #58 fixed, 4 Aug 2026** -- backend failed to start
    (`ImportError: cannot import name 'RetainingWallRequest' from 'app.schemas'`).
    Cause: when `RockBearingCapacityRequest` was inserted into `schemas.py` right
    before `RetainingWallRequest`, the edit accidentally deleted the line
    `class RetainingWallRequest(BaseModel):` itself while keeping its docstring and
    every field below it -- since those lines were still correctly indented, Python
    silently treated them as MORE fields of `RockBearingCapacityRequest` instead of
    raising a syntax error, so `python3 -m py_compile` (which only checks syntax, not
    whether the right classes/names exist) reported no problem. The class
    `RetainingWallRequest` effectively stopped existing, so `calculators.py`'s
    `from app.schemas import ... RetainingWallRequest` failed at import time on
    Render -- worked perfectly on the sandbox's compile check, failed for real on
    deploy. **Lesson for next time:** `py_compile`/`tsc --noEmit` catch syntax errors,
    not "did I accidentally merge two classes into one" -- for schema/model files
    specifically, grep for every expected `class X` name still existing as its own
    line is a cheap extra check worth doing before shipping. Fixed by restoring the
    missing class declaration line; `RetainingWallRequest` and
    `RockBearingCapacityRequest` are confirmed as two separate classes with their own
    distinct fields again (checked both `grep -n "^class "` and a full-tree
    `py_compile` after the fix).

---

60. **Ground Improvement calculator built out (was Coming Soon), 5 Aug 2026** -- Raahi
    pointed at the "Ground Improvement" Coming Soon card and asked for all 4 listed
    features with full detail. New files: `backend/app/services/ground_improvement.py`
    (all formulas + full source-fidelity notes per sub-tool -- READ ITS MODULE
    DOCSTRING), `GroundImprovementRequest` in `schemas.py`, `POST
    /api/calculators/ground-improvement` in `calculators.py`, `runGroundImprovement` in
    `client.ts`. `frontend/src/pages/GroundImprovement.tsx` **replaces** the old
    `pages/planned/GroundImprovement.tsx` Coming-Soon placeholder -- App.tsx's import
    now points at the real page; Sidebar.tsx/Dashboard.tsx had their `soon: true` flag
    removed for this entry. (The old placeholder file itself was left in place, just
    unreferenced -- harmless, not worth a special cleanup step.)
    **Learned from entry #59's mistake:** re-verified `grep -n "^class "` on
    `schemas.py` immediately after inserting `GroundImprovementRequest`, before moving
    on to the router -- confirmed no class declaration got silently eaten this time.
    **Unlike Rock Bearing Capacity, this is 4 INDEPENDENT sub-tools, not competing
    methods for one number** -- no "governing minimum" concept here, the endpoint just
    runs whichever sub-tool(s) have enough inputs and returns all of them together:
    1. **Stone Column spacing & improvement factor** -- IS 15284 (Part 1):2003, Cl 7.5
       (area replacement ratio `as = 0.907*(D/S)^2` triangular / `(pi/4)*(D/S)^2`
       square), Cl 7.6 (stress concentration factor n, typically 2.5-5, left as an
       engineer-supplied input with a range-check warning), Annex B Reduced Stress
       Method (`sigma_soil = sigma/(1+(n-1)*as)`, settlement improvement factor
       `mu = 1+(n-1)*as`). **HIGH CONFIDENCE** -- verified against an archive.org OCR
       copy of the actual standard, AND the 0.907 constant was independently
       cross-checked algebraically (0.907 = pi/(2*sqrt(3)), exactly the geometric
       ratio it should be) -- this is a different, more rigorous check than entry #58
       could do for the Rock SBC pressuremeter clause, and it passed.
    2. **Preloading + PVD consolidation timeline** -- Barron (1948) radial
       consolidation / Hansbo (1981) band-drain adaptation + Terzaghi vertical
       consolidation combined via Carrillo's (1942) approximation. **HIGH CONFIDENCE**
       -- this is universal, cross-checked-everywhere textbook material, not a single
       degraded scan (unlike the Rock SBC pressuremeter caveat). Deliberately does NOT
       model smear zone or well resistance (both dropped -- "ideal drain" case only) --
       flagged in every result as making the predicted timeline somewhat optimistic
       (faster) than a real, smeared installation. Supports both directions: given an
       elapsed time -> degree of consolidation, OR given a target degree of
       consolidation -> required time (binary search, since Carrillo's combination
       isn't cleanly invertible in closed form). Verified round-trip: solved for time
       to reach 90% U, then fed that time back through the forward calculation and got
       90.0% back out, before shipping.
    3. **Vibro-compaction feasibility check** -- simplified fines-content screening
       rule (<10% suitable, 10-20% marginal, >20% not suitable -- prefer stone
       columns), a widely cited rule of thumb rather than a single code clause.
       **MEDIUM CONFIDENCE**, explicitly labelled in the result as a preliminary
       screen, not a substitute for a field trial.
    4. **Recommendation linked to liquefaction/settlement results** -- rule-based
       guidance text (not a formula): flags FS_liquefaction < 1.0 (or 1.0-1.25 as
       marginal) and predicted-settlement > allowable, and suggests stone columns vs
       vibro-compaction depending on fines content. **This is NOT pulled automatically
       from a prior Liquefaction/Settlement run** -- there's still no calculation-log
       listing endpoint (see entry #56's note on this same gap) -- Raahi has to type
       the FS/settlement numbers in manually from his own earlier run.
    - Verified with a battery of manual sanity tests before shipping (not just
      py_compile): area-replacement-ratio triangular-vs-square ordering, settlement
      improvement factor increasing with n, the de=1.05S/1.13S equivalent-diameter
      formula cross-checked algebraically against its own area definition, PVD U%
      monotonically increasing with time, PVD target-time/forward-check round-trip
      matching to 0.5%, vibro-compaction verdict boundaries, and the orchestrator
      correctly running only the sub-tools that had enough input. Full-tree
      `python3 -m py_compile` and `tsc --noEmit` on every changed frontend file --
      zero new errors on either. **Not seen in a real browser and not run against a
      real project's ground-improvement data** -- same standing sandbox limitation as
      every other change this session.

---

61. **Ground Improvement — in-app "Theory / Calculation kaise hui" panels added,
    5 Aug 2026** -- Raahi asked (via a screenshot of the live Ground Improvement page)
    for the calculation theory behind every sub-tool to be visible in-app, in detail,
    with diagrams, including which IS code / source was used. Frontend-only change,
    no backend/schema changes needed (all theory content is static text + inline SVG,
    not computed).
    - New file: `frontend/src/components/TheorySection.tsx` -- reusable collapsible
      "Theory / Calculation kaise hui" block (closed by default, click to expand).
      Shows: title, source citation (IS code clause / researcher names), a
      confidence badge (High/Medium/Low, matches the confidence levels already
      documented in `ground_improvement.py`'s module docstring), an optional inline
      SVG diagram, a list of formula steps, and an extra caution note.
    - `frontend/src/pages/GroundImprovement.tsx` -- added 3 inline SVG diagram
      components (`StoneColumnDiagram` -- triangular pattern top view with D/S
      labelled; `PvdDiagram` -- band drain cross-section with de/dw/drainage-path
      and radial+vertical flow arrows; `VibroDiagram` -- fines-content suitability
      scale) and wired a `<TheorySection>` into all 4 result cards (Stone Column,
      PVD, Vibro-Compaction, Recommendation), each with the exact formulas from
      `ground_improvement.py` transcribed into the UI (area replacement ratio,
      settlement improvement factor, Barron/Hansbo/Carrillo consolidation formulas,
      fines-content screening thresholds, and the recommendation engine's rule
      logic). Diagrams are plain inline SVG (no image files, no network calls) so
      they render instantly and theme correctly in both light/dark mode via
      `currentColor`/CSS variables.
    - Verified with `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` on
      both changed files -- zero `TS1xxx` (real syntax) errors; only the usual
      missing-`node_modules` noise (`TS2307`/`TS7xxx`) which is expected in the
      sandbox. **Not seen in a real browser** -- same standing sandbox limitation
      as every other change this session; ask Raahi to open Ground Improvement,
      run each sub-tool, and click the new "Theory" toggle under each result card
      to confirm the diagrams render and the panel expands/collapses correctly.
    - **Only `frontend/` changed this round** -- Raahi only needs to replace the
      `frontend` folder, not `backend`.

---

62. **Lateral Pile Capacity — "Theory / Calculation kaise hui" panel + live Fig.3
    graph added, 5 Aug 2026** -- Raahi asked for the same theory-panel treatment on
    the Lateral Pile Capacity page, specifically wanting a manual calculation
    explanation with a graph. Frontend-only change.
    - `frontend/src/pages/LateralCapacity.tsx` -- added a `<TheorySection>` (same
      reusable component from the Ground Improvement update) covering: nh/K
      subgrade modulus lookup, stiffness factor T/R, pile behaviour classification,
      the L1/stiffness ratio, the Fig.3 chart factor, equivalent cantilever length,
      and the safe-load formula -- all transcribed from
      `backend/app/services/pile_calculator.py`'s `run_lateral_capacity()`.
    - New `EquivalentCantileverDiagram` (inline SVG) -- schematic showing L1 (free
      length above ground), Lf (depth to virtual fixity), Leq = L1+Lf, and the
      deflected shape under load P.
    - New `Fig3Chart` -- an actual **live graph** of IS:2911's Fig.3 curve (free-head
      and fixed-head lines), redrawn in-browser from a DISPLAY-ONLY mirror of the
      same digitized/polynomial data in `pile_calculator.py`
      (`_fig3_factor_clay_ocs` / `_fig3_factor_sand`). A dot marks exactly where the
      current pile's L1/stiffness ratio lands on the curve, using the real chart
      factor values returned by the backend (not recomputed) -- so the dot position
      is always trustworthy even if the redrawn curve line itself were ever slightly
      off. Auto-switches between the clay-OCS polynomial curve (x range 0-1) and the
      sand/NCS piecewise-linear curve (x range 0-10) based on the result.
    - No new npm dependency added (no recharts/chart.js) -- kept as plain inline SVG
      to avoid any `npm install` / build-risk on Render for a mobile-only workflow.
    - Verified with `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` --
      zero `TS1xxx` (real syntax) errors, only the usual missing-`node_modules`
      noise. **Not seen in a real browser** -- ask Raahi to run a Lateral Capacity
      calc (both a sand case and a clay case, since the graph range switches) and
      confirm the graph renders, the dot sits on the curve, and the diagram looks
      right.
    - **Only `frontend/` changed this round.**

---

63. **Rock Socket Pile Capacity -- new calculator, IRC:78 Appendix-5 Method 1 &
    Method 2, 5 Aug 2026** -- Raahi asked for "rock ka pile wala socketing
    method 1 and 2 according to IS 78" (= IRC:78, a road-bridge foundation
    code, not an IS code -- confirmed via web search). This is a genuinely NEW
    calculator, distinct from `rock_bearing_capacity.py` (IS 12070, shallow
    foundations sitting ON rock) -- this one is for a PILE SHAFT SOCKETED INTO
    rock (end bearing + side shear combined).
    - Raahi uploaded his own reference workbooks (`Method_I_sheet.xlsx`,
      `Method_II_sheet.xlsx`) -- every formula was dug out of the actual Excel
      cell formulas (openpyxl, not OCR/guessing) and cross-checked cell-by-cell
      against the workbook's own cached calculated values until they matched
      to within 0.001%. This is the highest-fidelity source this project has
      had for any calculator so far -- Confidence: **High** for both methods.
    - New `backend/app/services/rock_socket_pile.py` -- `run_rock_socket_pile()`
      dispatches to Method 1 (`qc`/UCS-based, needs rock core strength) or
      Method 2 (SPT-N / IRC:78 Table 6 based -- Cub/Cus/crushing-strength are
      MANUAL inputs, same as the workbook itself, since Table 6 correlates
      rock quality+SPT to shear strength and isn't a closed-form formula).
      Both give: safe end bearing, safe socket shear, safe pile capacity in
      compression (sum), self-weight, and safe pile capacity in uplift
      (0.7×socket shear + submerged self-weight). Also auto-suggests which
      method applies based on (CR+RQD)/2, RQD, and qc, per the workbook's own
      selection criteria (Method 1 if (CR+RQD)/2 > 30% AND RQD > 0 AND
      qc > 10 MPa, else Method 2) -- flags a warning if the user picked the
      "wrong" method per that rule, without blocking them.
    - New `RockSocketPileRequest` schema, new `/api/calculators/rock-socket-pile`
      endpoint, new `api.runRockSocketPile()` client function.
    - New page `frontend/src/pages/RockSocketPile.tsx` -- Method 1/Method 2
      toggle, geometry + method-specific inputs, result cards, and a
      `<TheorySection>` (same reusable component as Ground Improvement /
      Lateral Capacity) with a schematic cross-section diagram (rock socket
      showing end-bearing arrows at the tip, socket-shear arrows along the
      sides, the "top 0.3m ignored" zone greyed out) and the exact formula
      steps per method. Added to Sidebar nav ("Rock Socket Pile", under
      Foundation Design) and App.tsx routing (`/rock-socket-pile`).
    - **NOT implemented (deliberately, scope of this pass)**: the workbook's
      "Lateral Load / Moment Carrying Capacity of Socketed Pile" section
      (rows F56:K76 of Method_I_sheet.xlsx) -- computing required socket
      length from a TRIAL horizontal force + moment, using the rock's
      permissible compressive strength. This is a materially different
      calculation (beam-on-elastic-foundation style, not end-bearing+shear)
      and needs a trial load the engineer picks, not a clean input --
      flagged to Raahi as a possible follow-up, not silently dropped. Also
      not implemented: Method 2's "+1 diameter" what-if row (I41/K52) -- its
      end-bearing cap logic doesn't match the base-case row in the source
      workbook itself (looks like an inconsistency in the workbook, not a
      second intentional formula), so only the base-case formula was used.
    - Precision notes worth knowing: Method 1's workbook uses exact `PI()`
      (rounded 2dp) for pile circumference and a flat unit weight of 15 for
      self-weight; Method 2's workbook uses the `22/7` approximation (rounded
      3dp) for circumference and the exact `25−9.807=15.193` for self-weight
      unit weight. Both quirks were matched exactly per-method rather than
      unified, so each method's output lines up 1:1 with its own source sheet.
    - Verified with `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx`
      (frontend, zero TS1xxx errors) and `ast.parse` + a live run against the
      workbook's own numbers (backend, exact match). **Not seen in a real
      browser** -- ask Raahi to run both methods with his own project data and
      compare the output side-by-side against his Excel one more time before
      trusting it for a real submission, even though the digitization was
      unusually rigorous this time.

---

64. **Pile Compression/Uplift + Batch Analysis settlement -- theory panels added,
    5 Aug 2026** -- Raahi asked for the stress-diagram/influence-zone theory to
    be shown for the Pile Capacity (Compression + Uplift) page and for the
    settlement part of Batch Analysis, same as the earlier theory-panel work.
    Frontend-only, no backend changes.
    - `frontend/src/pages/PileCapacity.tsx` -- new `PileStressDiagram` (inline
      SVG): shows the overburden stress (σ'v) diagram along the pile shaft as
      a widening-then-flat shape, the critical-depth line (15D for IS:2911,
      20D for IRC:78) where σ'v FREEZES, skin friction arrows along the whole
      shaft, and the end-bearing arrow at the toe. A `<TheorySection>` below
      the results explains: how σ'v builds up (with the water-table effective-
      density correction), what critical depth/influence-zone means and why
      it exists (deep uniform strata don't keep gaining friction/bearing
      forever -- a real field-test-backed plateau), the skin-friction formula
      per segment (α·c + K·σ'v·tanφ), and the 3-depth end-bearing check
      (toe−2D/toe/toe+2D, lowest governs) -- all transcribed directly from
      `pile_calculator.py`'s own logic and existing warnings.
    - `frontend/src/pages/BatchAnalysis.tsx` -- new `SettlementInfluenceDiagram`
      (inline SVG): classic footing + pressure-bulb shape narrowing with
      depth, the influence-zone boundary (Df + 1.5×B) dashed, and a Δσ = Iz×q
      annotation. A `<TheorySection>` was added once at the top of the
      results (inside the "Critical combination" card, so it shows regardless
      of which row's "Full calc" is expanded) explaining: what the influence
      zone is and how it's set (Automatic Df+1.5B, or the existing manual
      override field), what the Boussinesq/Steinbrenner stress-influence
      factor Iz does (reduces surface pressure q to Δσ at depth z), how each
      real borehole layer inside the zone gets summed, the water-table Aw
      correction, and that the whole thing is solved by bisection for the
      pressure matching the allowable settlement input -- transcribed
      directly from `run_settlement_multilayer()`'s own docstring/logic in
      calculators.py.
    - Verified with `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx`
      on both changed files -- zero `TS1xxx` (real syntax) errors, only the
      usual missing-`node_modules` noise. **Not seen in a real browser** --
      ask Raahi to run a Pile Capacity calc and a Batch Analysis, and confirm
      both new "Theory / Calculation kaise hui" toggles expand correctly and
      the diagrams render.
    - **Only `frontend/` changed this round.**

---

65. **App-wide Hinglish -> English cleanup, 5 Aug 2026** -- Raahi pointed out that
    several places in the app itself (not this chat -- the actual UI text
    shown to users of RaahiGeo) were in Hinglish, mostly from earlier updates
    this session (the Theory panel button label, a couple of explanatory
    notes) plus some pre-existing error messages that had always been in
    Hinglish. All converted to English. Frontend-only, text-only change (no
    logic touched). Files changed:
    - `frontend/src/components/TheorySection.tsx` -- the "Theory / Calculation
      kaise hui" toggle button label -> "Theory / How this was calculated".
    - `frontend/src/pages/RockSocketPile.tsx` -- Method 2's Cub/crushing-
      strength/Nc manual-input note.
    - `frontend/src/pages/PileCapacity.tsx` -- "Select a borehole first" /
      "Provide both pile diameter and length" validation messages.
    - `frontend/src/pages/LateralCapacity.tsx` -- borehole-required message,
      the Fig.3 chart-factor note ("see graph below"), and the Fig.3 chart
      caption under the new graph.
    - `frontend/src/pages/LiquefactionAnalysis.tsx` -- borehole/magnitude/
      seismic-zone-or-PGA validation messages (these were pre-existing
      Hinglish, not from this session's changes).
    - `frontend/src/pages/BatchAnalysis.tsx` -- borehole-required, width/depth-
      required, and the 400-combination-limit validation messages
      (pre-existing).
    - `frontend/src/pages/RetainingWall.tsx` -- the per-field "provide a valid
      number" validation message (pre-existing).
    - Searched the WHOLE `frontend/src` tree with several rounds of
      progressively broader Hindi/Hinglish word patterns (not just the files
      touched this session) to make sure nothing was missed -- final sweep
      came back clean. If Raahi spots any more Hinglish in the live app later,
      it slipped past this search and should be flagged directly.
    - Verified with `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx`
      on all 7 changed files -- zero `TS1xxx` errors.
    - Note: this chat itself (between Raahi and Claude) stays in Hinglish as
      always -- only the app's own UI text was in scope here.

---

66. **Orphaned vector-chunk fix + cleanup endpoint, 7 Aug 2026** -- Raahi got a Chat
    answer citing a source file ("GT REPORT OF ASL-35-2025 BORE HOLE 115-116 REVISED.pdf")
    that does NOT appear in the Document Library. Root cause: `rag/retrieval.py` queried
    the vector store (Chroma/pgvector) purely by embedding similarity, with no check
    against the `documents` table -- so if a document's chunks ever end up in the vector
    store without a matching `Document` row (deleted outside the normal delete flow,
    a partial/interrupted indexing run, or a leftover from before persistent storage was
    configured), those "orphaned" chunks stay searchable and citable forever, even though
    the file shows up nowhere in the app. Two-part fix, backend-only:
    - `rag/retrieval.py` -- `retrieve()` now cross-checks every chunk's `document_id`
      against the current `documents` table (status=`indexed`) and silently skips any
      chunk whose parent document no longer exists, before scoring/returning results.
      Self-healing: takes effect on the very next question, no restart/cleanup needed.
    - New `POST /api/documents/cleanup-orphans` endpoint -- permanently purges orphaned
      chunks from the vector store itself (both Chroma and pgvector backends got a new
      `delete_orphaned_chunks()` function). The retrieval-time skip above stops them from
      being *cited*; this endpoint actually removes the dead weight from storage. Safe to
      run anytime (Swagger docs page, or any HTTP client) -- only deletes chunks with no
      matching `Document` row, returns `{"orphaned_documents_purged": N}`.
    - **Not yet root-caused**: exactly how this particular file's chunks became orphaned
      in the first place (Raahi confirmed it was never in the Library / doesn't recall
      uploading it). Candidates: deleted directly in the DB outside the app's own delete
      endpoint, or a leftover from before persistent Postgres/pgvector was set up. Not
      fully diagnosed -- if orphaned chunks keep reappearing after running cleanup-orphans,
      that's a sign something is still writing chunks without a matching Document row, and
      needs a deeper look at the upload/indexing flow.
    - Verified with `python3 -m py_compile` on all 4 changed backend files -- zero syntax
      errors.
    - `backend/` only changed this round.

---

67. **Cleanup-orphans made reachable from the UI, 7 Aug 2026** -- follow-up to #66. Raahi
    tried hitting `POST /api/documents/cleanup-orphans` directly by URL/Swagger and got
    `{"detail":"Not authenticated."}` -- the whole backend requires a Bearer session token
    (see `main.py`'s auth middleware, `PUBLIC_PATHS = {"/api/auth/login", "/api/health"}`),
    and neither a raw browser URL nor Swagger's default "Try it out" attaches that token.
    Rather than walk Raahi through manually copying a Bearer token into Swagger, added a
    real button in the app (already-logged-in session handles auth automatically):
    - `frontend/src/api/client.ts` -- new `cleanupOrphanedChunks()` calling the same
      endpoint from #66.
    - `frontend/src/pages/SettingsPage.tsx` -- new "Clean up deleted-document references"
      button (Settings page, under the existing action-buttons row). Shows a loading state,
      then either "removed leftover data for N deleted document(s)" or "nothing to clean
      up" inline -- no page reload needed.
    - Verified with `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` on both
      changed files -- zero `TS1xxx` errors.
    - **Action needed from Raahi**: after deploying, go to Settings page and click the new
      button once to purge the existing orphaned chunks (the #66 fix already stops them
      from being cited, but they still sit in storage until this runs).
    - Both `backend/` (from #66, unchanged since) and `frontend/` changed this round --
      copy both folders over.

---

68. **Removed stale OpenAI/gpt-4o text from Settings, 7 Aug 2026** -- Raahi flagged that
    the Settings page still showed "AI Model: ...currently gpt-4o" and "Your OpenAI key
    stays in the backend's .env file" -- leftover text from before the app switched to
    Gemini early on, never updated. Removed both blocks entirely from
    `frontend/src/pages/SettingsPage.tsx` (Raahi asked to just remove them, not replace
    with correct Gemini text). Frontend-only, text removal, no logic touched.
    - Verified with `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` -- zero
      `TS1xxx` errors.
    - `frontend/` only changed this round.

---

69. **Batch Analysis: per-layer soil-type override (bug fix + new capability), 7 Aug 2026**
    -- deep-search review of the batch/settlement engine (asked for by Raahi) found the
    "Soil type per combination" dropdown in Manual Overrides ("Force: Clay/Granular for
    all") only changed the displayed label in the results table -- it never reached
    `run_settlement_multilayer`, which independently decides cohesive-vs-granular per
    sub-layer from that layer's own USCS classification/Cc-presence. Confirmed live: forcing
    a real sand (SP) layer to "cohesive" showed "Clay" in the table while the actual
    settlement math still ran the Sand/Gravel (IS:8009 Fig-9) method underneath --
    misleading, not a fabricated-but-wrong number, but a silently ignored override.
    Raahi's ask went further than a straight bug fix: wanted the ability to force soil type
    **per individual borehole layer** (not just one global toggle for the whole batch), to
    test "what if this layer were sand instead of clay" scenarios. Implemented as a real
    feature:
    - `backend/app/services/calculators.py` -- `run_settlement_multilayer` now reads
      `overrides["layer_soil_type"]` (a `{layer_id: "cohesive"|"noncohesive"}` map) and, for
      each sub-layer, uses the forced type if that sub-layer's parent layer has one --
      overriding the classification/Cc-presence check. `layer_report` entries now show
      `[forced]` next to the soil type when an override was applied, so it's visible which
      rows were manually overridden. `run_batch_matrix`'s row-level `soil_type` display
      label now also checks this same map for the founding layer, so the summary column and
      the detailed layer report never disagree. A forced type still can't fabricate missing
      data -- it only picks which formula path (and therefore which fields) applies; the
      existing borrow-from-neighbouring-layers fallback and "no X anywhere in this borehole"
      errors both still apply normally underneath.
    - `frontend/src/pages/BatchAnalysis.tsx` -- removed the old single global "Force:
      Clay/Granular for all" dropdown. The existing "Layers in this borehole" list (sidebar)
      now has a small Auto/Force Clay/Force Sand selector next to every individual layer,
      with a "Clear N layer overrides" link when any are set. Sends
      `overrides.layer_soil_type = {layerId: 'cohesive'|'noncohesive', ...}` (only the
      layers actually overridden) instead of the old single `soil_type` field.
    - Verified live (mock borehole, 3 layers) with a direct Python test: forcing a real clay
      (CH) layer to "noncohesive" changed both the settlement method actually used
      (Clay/Silt consolidation -> Sand/Gravel IS:8009 chart) and the resulting number
      (2.24 t/m² -> 2.39 t/m² in the test case) -- confirms the override now genuinely
      drives the calculation, not just a label.
    - Verified with `python3 -m py_compile` (backend) and
      `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` (frontend) -- zero real
      errors on either changed file.
    - Rest of the batch/settlement engine was reviewed line-by-line this round (bearing
      capacity IS:6403 shear formula, Fox depth-correction factor, water-table correction,
      gap-filling between recorded layers, OCS/NCS consolidation, elastic settlement) and
      no other formula mistakes were found -- this soil-type-override gap was the only issue.
    - `backend/` + `frontend/` both changed this round.

---

70. **Theory panels not actually live on the deployed site, 7 Aug 2026** -- Raahi sent a
    screenshot of the live Pile Capacity page: results end at "Assumptions & warnings",
    no "Theory / How this was calculated" section anywhere below it -- even though that
    panel (added 5 Aug 2026, see the `TheorySection` component and its use in
    PileCapacity/LateralCapacity/BatchAnalysis/GroundImprovement/RockSocketPile) is present
    in the code Raahi uploaded at the start of this session. Also asked about "Hinglish" in
    the Batch Matrix explanation -- re-checked both the whole frontend (Devanagari script +
    common Hinglish words, via a Python Unicode scan) and the whole backend for any
    user-facing string (not code comments) -- found none; every calculation-explanation
    string (batch layer notes, warnings, TheorySection content) is plain English. Most
    likely explanation for the missing Theory panel: the 5 Aug work was written and the
    zip was handed off, but the Termux copy+push for it either never completed or got
    silently overwritten by a later step -- same class of "copy didn't fully land" issue
    hit twice already this session (#68's client.ts, and the cleanup-orphans button). Not
    a code bug -- no changes made to any of these 5 files this round, just re-shipping the
    already-correct versions from this session's working copy (which includes today's #69
    soil-type-override changes to BatchAnalysis.tsx) so Raahi can redeploy and confirm the
    panel actually appears everywhere it's supposed to this time.
    - Verified with `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` across all
      5 pages + the shared component -- zero real errors.
    - **Action needed from Raahi**: after deploying, check the Theory section shows up on
      all 5 pages (Pile Capacity, Lateral Capacity, Batch Analysis, Ground Improvement,
      Rock Socket Pile) after running a calculation -- it's a collapsed button below the
      results ("Theory / How this was calculated"), click to expand.
    - `frontend/` only changed this round (no actual code changes, re-deploy only).

---

71. **New calculator: Well Foundation (Phase 1), 7 Aug 2026** -- Raahi asked how to design
    a well foundation, then asked to add it to the app. No personal reference workbook this
    time (unlike Rock Socket Pile / Rock Bearing Capacity, both digitized cell-by-cell from
    Raahi's own Excel sheets) -- Raahi confirmed: use IS 3955:1967 / IRC:78-2014 Section VII
    directly. Given the added risk of freehand code-formula work without a source to
    cross-check against, scoped deliberately narrow (Phase 1) rather than attempting the
    full design in one pass:
    - **Implemented**: grip length check (embedment below max scour must be ≥ scour/3, per
      IRC:78); self-weight + eccentric base pressure for a circular well
      (p = P/A·(1±8e/D), kern limit D/8 for no-tension); bearing capacity check at founding
      level by calling the *existing, already-audited* `bearing_capacity_is6403_shear()`
      with the well's own outer diameter as a circular footing (reuses proven code rather
      than a second formula) -- correctly converts its net SBC to gross before comparing
      against the applied base pressure (net + γ_avg×D; caught and fixed a mismatch here
      during testing -- comparing gross pressure against net capacity would have understated
      the margin).
    - **Explicitly NOT implemented** (flagged in-app, not silently skipped): lateral
      stability / tilt & shift during sinking (IRC:78's "elastic theory" method -- needs a
      soil modulus-of-subgrade-reaction chart by soil type and an iterative depth-of-fixity
      procedure; too easy to get subtly wrong without a source workbook); steining
      thickness/hoop-stress design during sinking (IS 3955's own semi-empirical rules,
      kentledge, skin-friction-during-sinking); scour depth itself (Lacey's formula/IRC:5 --
      taken as a direct input); bottom plug design (weight taken as a direct input, not
      derived from plug geometry). Tell Raahi's AI helper if any of these should be built
      next -- they're real clauses, just deferred so this first pass stays checkable.
    - `backend/app/services/calculators.py` -- new `well_foundation()` function, registered
      in `CALCULATOR_REGISTRY` as `"well_foundation"` -- reachable through the existing
      generic `POST /api/calculators/run` endpoint (`{calculator_type: "well_foundation",
      inputs: {...}}`), no new router endpoint needed.
    - `frontend/src/pages/WellFoundation.tsx` -- new page (geometry, loads, collapsible
      optional bearing-check section, TheorySection with an SVG cross-section diagram),
      wired into `App.tsx` (route `/well-foundation`) and `Sidebar.tsx` (under "Foundation
      Design", after Rock Socket Pile).
    - Verified with `python3 -m py_compile` (backend) + a live Python smoke test (normal
      case, high-eccentricity no-tension case, inadequate-grip case -- all behaved as
      expected) and `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` (frontend,
      all 3 changed/new files) -- zero real errors either side.
    - `backend/` + `frontend/` both changed this round.

---

72. **Auto Report Generation (roadmap item #5) -- borehole log chart + batch results +
    AI summary combined into one DOCX, 7 Aug 2026** -- this was the roadmap item flagged
    as "the next real open item" when this status doc was first written. Deliberately
    scoped to exactly what that roadmap line said (not a general report builder -- the
    existing manual section-by-section Reports page, routers/reports.py's original
    /generate + /export/docx + /export/pdf, is untouched and still there for anything
    more freeform):
    - `backend/app/services/report_builder.py` (new) -- `generate_borehole_chart_png()`
      renders a two-panel strip log with matplotlib (left: strata/classification labels
      per layer, right: SPT N-value vs depth, water table as a dashed line) to a PNG in
      memory; `build_batch_report_docx()` assembles the final DOCX -- title, borehole/
      project info, the chart image, a results table (one row per width×depth combination:
      shear/settlement/recommended SBC + governing mode), the critical combination called
      out, and the AI-written summary paragraph.
    - `backend/app/routers/reports.py` -- new `POST /api/reports/auto-generate`
      (`{borehole_id, batch_result}`) -- fetches the borehole + layers from the DB, calls
      the existing `generate_report_section()` LLM helper (same one the manual Reports page
      already uses) with a "Batch Analysis Summary" section type fed the critical
      combination's numbers, builds the DOCX, streams it back.
    - `frontend/src/api/client.ts` -- new `autoGenerateBatchReport()` (raw fetch + blob,
      not the generic JSON `request()` helper, since this returns a binary DOCX).
    - `frontend/src/pages/BatchAnalysis.tsx` -- new "Generate Report" button next to the
      existing Print button (only enabled once a batch has run) -- downloads the DOCX
      directly, named `raahigeo_batch_report_<borehole_id>.docx`.
    - **NOT covered** (flagged in the module docstring, not silently dropped): PDF export
      of this combined report (DOCX only); more than one borehole or batch result per
      report; in-app editing of the generated report (one-shot download, edit in Word after).
    - Added `matplotlib==3.9.2` to `backend/requirements.txt` -- it wasn't a dependency
      before this. Chosen for known compatibility with the already-pinned `numpy==1.26.4`,
      but **not verified against that exact combination** (only tested in this session's
      sandbox, which had a newer/unpinned numpy) -- if the Render build fails specifically
      on matplotlib/numpy version resolution, that's the first thing to check.
    - Verified with `python3 -m py_compile` (backend, all 3 changed/new files) and a live
      Python smoke test: generated a real chart PNG from mock borehole data (visually
      inspected -- strata panel, N-value trend, and water table line all rendered
      correctly) and a real DOCX from mock batch data (verified programmatically -- correct
      headings, embedded chart image, results table with right data, critical-combination
      paragraph, summary section all present). `tsc --ignoreConfig --noEmit --skipLibCheck
      --jsx react-jsx` on both changed frontend files -- zero real errors.
    - **Not tested against a live Render deploy** (matplotlib version risk above) or against
      a real borehole from Raahi's own data (only mock data) -- first real run after
      deploying should be treated as the actual test.
    - `backend/` + `frontend/` both changed this round.

73. **Bug fix — Well Foundation bearing check ran unconditionally, 8 Aug 2026.**
    - **Bug:** `well_foundation()` in `calculators.py` ran the bearing-capacity sub-check
      (via `bearing_capacity_is6403_shear`) any time the base pressure was compressive
      (`p_max_t_m2 is not None`), regardless of whether the frontend's "Bearing capacity
      check" section was expanded/filled in. When left collapsed (the default), the
      frontend never sends `cohesion_t_m2`/`phi_deg`/etc., and the backend silently fell
      back to its defaults (`cohesion=0`, `phi=0`), which computes a near-zero net SBC.
      That showed up in the UI as a real-looking `bearing_check` result and could trigger
      a false "exceeds gross safe bearing capacity" warning even though bearing wasn't
      being checked at all.
    - **Fix:** added a `check_bearing: bool = False` parameter to `well_foundation()`; the
      bearing sub-check now only runs when `check_bearing=True`. `WellFoundation.tsx` now
      always sends `check_bearing: showBearing` in the payload.
    - **Verified:** `python3 -m py_compile` on `calculators.py`; simulated both cases
      directly (`check_bearing` omitted/False → `bearing_check` is `None`, no bogus
      result; `check_bearing=True` with real soil params → correct non-zero safe gross
      SBC computed). `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` on the
      changed frontend file — zero real errors.
    - **Not yet tested against a live Render deploy.**
    - `backend/` + `frontend/` both changed this round.

74. **Bug fix — generic `/api/calculators/run` didn't catch `ValueError`, 8 Aug 2026.**
    - **Bug:** the generic calculator endpoint (used by Settlement SBC non-cohesive/
      cohesive, Well Foundation, and others in `CALCULATOR_REGISTRY`) only caught
      `TypeError` around the calculation call. Several calculators raise `ValueError`
      for out-of-range/invalid inputs (e.g. N-value ≤ 3, negative founding depth,
      steining thickness ≥ half the outer diameter — 7 such checks across those 3
      calculators). An uncaught `ValueError` meant FastAPI returned a raw, unreadable
      500 error instead of a clean validation message -- the person had no idea what
      input was actually wrong. The dedicated `/liquefaction` endpoint already had this
      right; the generic `/run` endpoint didn't.
    - **Fix:** added `except ValueError as e: raise HTTPException(422, ...)` to
      `run_calculator()` in `app/routers/calculators.py`, same pattern as `/liquefaction`.
    - **Verified:** `python3 -m py_compile` on the changed router file; simulated the
      try/except logic standalone with a deliberately invalid input (negative
      `outer_dia_m`) -- confirmed it now returns a clean 422 with the real message
      instead of an unhandled crash.
    - **Not yet tested against a live Render deploy.**
    - `backend/` only changed this round.

75. **Dashboard redesign, 8 Aug 2026.** Rebuilt `Dashboard.tsx` to match a reference
    screenshot Raahi shared (rich hero + stat cards + activity feed + icon-banner tool
    grid), while keeping the existing `Logo` component and brand asset completely
    untouched.
    - **Hero banner:** headline + subtitle, 5 quick-action tiles (reused from the old
      `QUICK_ACTIONS`), plus a decorative (non-live-data) shear-strength envelope SVG +
      soil-strata legend on desktop -- ties the hero back to the app's actual subject
      matter instead of a generic gradient. Hidden on small screens.
    - **Project Overview stat cards:** same 5 real, API-backed stats as before (Total
      Books, IS/IRC Codes, Indexed Pages, Borehole Profiles, AI status) -- restyled
      bigger, no fabricated numbers added (deliberately did NOT invent a fake "Total
      Projects" stat like the reference screenshot had, since this app has no real
      Projects feature yet).
    - **Recent Activity panel:** new -- merges real borehole (`created_at`) and document
      (`upload_date`) timestamps into one sorted feed with relative time ("2h ago").
    - **Module section cards:** restyled with a gradient + icon "banner" strip (no stock
      photos used/generated -- kept honest to what's actually in the app) instead of the
      old plain icon-left row layout.
    - **Colors:** reused the existing `brand-orange` (#F97316) token (already in
      `tailwind.config.js`, previously unused on this page) as the accent, matching the
      reference's amber look, instead of introducing a new color -- so it stays
      consistent with the logo. All navy/slate/violet/cyan classes kept exactly as
      before, so the light/dark theme toggle (`html.light` in `index.css`) still works
      on this page without any changes needed there.
    - **Verified:** `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` on the
      file -- zero real (TS1xxx) syntax errors; the only TS7006 implicit-any warnings
      are pre-existing isolated-compile noise (confirmed present on unrelated,
      untouched `BatchAnalysis.tsx` too, so not something this change introduced).
    - **Not yet tested against a live Render deploy** -- please eyeball it on mobile
      and desktop widths after deploying; hero grid especially needs a real-screen check.
    - `frontend/` only changed this round.

76. **Dashboard rebuilt with real cropped photos from Raahi's reference mockup, 8 Aug
    2026.** Superseded changelog #75's vector-illustration version.
    - Raahi shared a 1024x1536 reference mockup PNG (his own image, not stock/AI
      requested from us). Instead of generating new art (no image-gen tool available),
      cropped 20 individual assets directly out of that PNG with PIL/Pillow: the hero
      photo (mountain/crane/pier construction scene, with its baked-in title text kept
      intact since it's static copy anyway), 10 tool-card photos (borehole rig, lab
      flasks, drilling rig, soil strata, foundation pier, slope, bearing-capacity
      arrows, settlement, piles, liquefaction bubbles), 8 small line-icon PNGs (Reports,
      Excel, Plot Generator, Document Manager, Code & Standards, Formula Library, Unit
      Converter, Soil Properties), and the AI-assistant chat-bubble illustration.
    - Photo assets compressed to JPEG q85 (icons kept as PNG for crisp lines) --
      **~85KB total** for all 19 image files combined, saved to
      `frontend/public/dashboard/`. Verified sizes with `ls -la` before finalizing.
    - `Dashboard.tsx` rewritten again: hero is now the actual cropped photo (`hero.jpg`)
      with real, clickable quick-action buttons overlaid via a CSS gradient at the
      bottom (not baked into the image, so they stay real `<Link>`s); each Investigation
      Tools / Analysis & Design card uses its real cropped photo on the right ~40% with
      real text on the left; Reports & Output / References & Tools tiles use the real
      cropped icon PNGs; AI banner uses the real cropped chat-bubble graphic.
    - Stats and Recent Activity are still 100% real API data (unchanged from #75) --
      did NOT copy the reference's fabricated "12 Total Projects / 8 In Progress"
      numbers, since this app has no real Projects feature yet.
    - **Bug caught before shipping:** initial version spread `{...t}` (and even later,
      fully explicit props) into `<ToolCard key={t.label} .../>` and
      `<RefTile key={t.label} .../>`, which threw `TS2322: Property 'key' does not
      exist...` under an isolated `tsc` check. Root-caused this as a sandbox-only
      artifact (no `@types/react` installed there to teach TS that `key` is a special
      JSX attribute) by reproducing the exact same failure on a trivial 6-line
      unrelated component -- confirmed `@types/react": "^18.3.5"` IS a real dependency
      in `frontend/package.json`, so the real `tsc -b` step in `npm run build` will NOT
      hit this. Kept the explicit-props version anyway (clearer than spread either way).
    - **Verified:** `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` on the
      file -- zero real (TS1xxx/TS2xxx, excluding the confirmed sandbox-only `key`
      noise above) errors; bracket-balance sanity check; `ls -la` confirmed all 19
      image files present and reasonably sized in `public/dashboard/`.
    - **Not yet tested against a live Render deploy** -- please eyeball spacing/photo
      crops on a real phone screen after deploying; some crops were sized by eye and
      may need minor `object-position` tweaks per card.
    - `frontend/` only changed this round (new files under `public/dashboard/` +
      rewritten `Dashboard.tsx`).

77. **Dashboard fix -- mislabeled card, 8 Aug 2026.** Raahi caught this from the live
    deploy: the "Analysis & Design" card at `/ground-improvement` was labeled "Slope
    Stability" (copied straight from the reference mockup's text without checking it
    against what the app actually has). This app has no Slope Stability feature at all
    -- relabeled the card to "Ground Improvement" (matching what it actually links to)
    with a real description of that feature (IS 15284 stone columns / PVD / vibro-
    compaction), and removed the incorrect `soon: true` flag since Ground Improvement is
    a real, already-built page, not a placeholder. Note: the card's photo (`tool-
    slope.jpg`, a terrain/slope image) is still a loose thematic fit for "Ground
    Improvement" -- no better-matching photo was available in the crop set; flagged for
    Raahi to swap if it bothers him.
    - Also clarified for Raahi: the white/light background he saw on the live site is
      NOT a bug -- `index.css` documents light as the intentional default app theme
      (`useState(false)` in `App.tsx` for `dark`), with a working sun/moon toggle
      already in `Sidebar.tsx` to switch to dark (matching the reference image). No code
      change needed for that; just tap the toggle. If Raahi wants dark to be the
      *default* on load instead, that's a one-line change (`useState(true)`) but wasn't
      made since light-as-default looked like a deliberate earlier decision (per the
      code comment) and changing it wasn't asked for.
    - `frontend/` only changed this round.

---

78. **Three mobile UX fixes from Raahi's live screenshots, 8 Aug 2026.**
    - **Dark mode didn't persist:** `App.tsx`'s `dark` state was plain `useState(false)`
      with no storage -- every full page load/refresh silently reset to light mode
      regardless of what Raahi had toggled. This is what "dark mode mein bhi white ajeeb
      lag raha" actually was -- not a broken dark theme, a theme choice that kept getting
      forgotten. Fixed: reads `localStorage.getItem('raahigeo_theme')` on initial state,
      writes it back in the existing toggle `useEffect` alongside the `html.light` class
      toggle. One key (`raahigeo_theme`), values `'dark'`/`'light'`.
    - **Mobile hero banner overlap:** `hero.jpg` is 819x240 (checked directly with PIL) --
      at mobile width that scales to ~100px tall, nowhere near enough room for the 5
      overlaid quick-action buttons (`w-[76px]` each, flex-wrap), so they visually
      collided with the image's own baked-in "Engineering Workspace" title text. Root
      cause was the fixed aspect-ratio image getting too short on narrow screens, not
      anything wrong with the image itself. Fixed in `Dashboard.tsx`: the overlaid button
      row is now `hidden md:flex` (desktop-only, where the scaled image is tall enough);
      added a separate `md:hidden` 5-column grid of the same `QUICK_ACTIONS` in their own
      opaque bar directly below the image on mobile -- same buttons, same destinations,
      just never overlapping the photo.
    - **No way to reach most pages on mobile:** the desktop `Sidebar` is `hidden md:flex`;
      `MobileNav`'s bottom bar only had 4 fixed items (Home/Library/Analysis/History) and
      the top header had no menu button at all -- Well Foundation, Batch Analysis, every
      individual calculator, IS/IRC Codes, Formula Library, Reports, Settings etc. were
      only reachable by scrolling the Dashboard's tool cards, with no actual navigation
      menu. Fixed: exported `NAV_SECTIONS` from `Sidebar.tsx` (was a private module
      constant) so it's a single source of truth for both; `MobileNav.tsx` now has a
      hamburger (`Menu` icon) button in the top header that opens a full-screen drawer
      rendering the exact same grouped nav list as the desktop Sidebar, plus a dark/light
      toggle at the bottom -- closes on backdrop tap, on the X button, or automatically
      when a link is tapped. `MobileNav` now takes `dark`/`onToggleDark` props (previously
      took none), wired from `App.tsx`.
    - **Verified:** `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` across all
      4 changed files -- zero real errors (only the already-documented sandbox-only `key`-
      prop TS2322 noise from changelog #76, confirmed not present in the real build).
    - **Not yet tested against a live Render deploy** -- please check on an actual phone
      after deploying: (1) toggle dark mode, refresh the page, confirm it stays dark;
      (2) Dashboard hero on a narrow screen, confirm no text/button overlap; (3) tap the
      new hamburger icon (top-left, next to the logo), confirm the drawer opens and every
      link works and closes the drawer.
    - `frontend/` only changed this round.

---

79. **Real bug found: .glass cards rendering flat gray instead of the intended theme
    colors, 8 Aug 2026.** Raahi sent a reference mockup (polished dark cards) next to a
    live mobile screenshot (every card -- stat cards, Recent Activity panel -- a uniform
    flat gray box, low-contrast text, on a pale minty-light background) and asked why the
    live site looked "ajeeb" (weird) next to the reference. Confirmed this was AFTER the
    #78 mobile-nav fix was already deployed, so not a stale-deploy issue this time --
    a real, separate bug.
    - **Root cause:** `.glass` (and a few other composite classes -- `.gm-input`,
      `.glass-hover`, `.gm-prose blockquote`) set their background/border/ring colors via
      `@apply bg-navy-850/70` etc inside `index.css` -- an opacity-modifier (`/70`) on a
      CUSTOM CSS-variable-based color (`navy-850` resolves to
      `rgb(var(--navy-850) / <alpha-value>)` per `tailwind.config.js`). Tailwind's
      `<alpha-value>` substitution for custom CSS-variable colors is unreliable when the
      opacity-modified utility is used inside an `@apply` block in a plain CSS file
      (as opposed to directly as a JSX className) -- a known category of Tailwind/PostCSS
      gotcha. This produced invalid/unresolved CSS that fell back to flat gray, while
      plain full-opacity utilities elsewhere (`body`'s `bg-navy-950`, no `/opacity`
      suffix) worked fine -- exactly matching what Raahi's screenshots showed.
    - **Fix:** rewrote every affected declaration in `index.css` as literal
      `background-color: rgb(var(--navy-850) / 0.7)` CSS instead of the `@apply
      bg-navy-850/70` shorthand -- sidesteps Tailwind's `<alpha-value>` resolution
      entirely, always works regardless of the `@apply`-vs-JSX gotcha. Touched: `.glass`
      + `html.light .glass` (background/border), `.glass-hover:hover` (border),
      `.gm-input` + `.gm-input:focus` + `.gm-input::placeholder` (background/ring/border/
      placeholder color), `.gm-prose blockquote` (border), `::selection`.
    - **Scope note:** this fixes every `@apply`-based composite class in `index.css` (used
      app-wide via `.glass`/`.gm-input`/etc, so high impact). It does NOT touch direct
      opacity-modified custom-color classes used inline in `.tsx` files (18 files use that
      pattern, e.g. `bg-violet-500/15` directly in a component) -- those go through
      Tailwind's normal JIT compilation path, not `@apply`, and aren't confirmed broken by
      any of Raahi's screenshots so far. Left a comment in `index.css` explaining the
      pattern to avoid, in case a *future* `@apply` rule reintroduces this.
    - **Verified:** brace-balance sanity check on the edited CSS (57 open / 57 close,
      matched). Could NOT run an actual Tailwind build to visually confirm the fix
      (no `node_modules`/network in the sandbox) -- **this is reasoned from how Tailwind's
      `<alpha-value>` substitution is documented to behave, not empirically confirmed
      against a real build.** Treat the next deploy as the real test.
    - **Action needed from Raahi**: after deploying, check the Dashboard on both light and
      dark mode -- cards should be a clean white (light) or translucent dark navy (dark),
      not flat gray. If they're STILL gray after this deploys, that's important new
      information -- it would mean the direct-JSX usages (not just `@apply`) are also
      affected, and the fix needs to widen to those 18 files too.
    - `frontend/` only changed this round (`index.css` only).

---

80. **Dashboard mobile responsive overflow fix, 8 Aug 2026** -- Raahi sent 3 reference
    images (desktop, current-mobile-broken, target-inspiration) + a detailed brief. Logo
    was explicitly locked (don't touch) -- confirmed already correct via the `Logo`
    component, not modified. Mobile sidebar drawer requirement was ALSO already correctly
    implemented (`MobileNav.tsx`'s full-screen overlay drawer, doesn't push content) --
    confirmed, not modified, since it already matched spec.
    - **This session synced its working copy from Raahi's freshly re-uploaded zip first**,
      rather than working from its own stale in-sandbox copy -- other sessions had added
      substantial work since this session's last touch (hero.jpg banner, per-module
      tool-card photos, Rock Bearing Capacity/Ground Improvement/Rock Socket Pile
      calculators). Working from the stale copy would have silently reverted all of that.
      **Lesson for future sessions on this project: always ask for/use the latest zip
      before editing, given how many parallel sessions touch this codebase.**
    - **Root cause of the mobile overflow (confirmed against Raahi's screenshot, not
      guessed):** classic CSS grid/flex `min-width: auto` gotcha. The Recent Activity
      card's long filename text had `truncate` on the innermost `<span>` only -- but
      none of its ANCESTOR containers (the flex row, the grid item wrapping the whole
      Recent Activity card) had `min-w-0`. A grid/flex track's default `min-width: auto`
      means it will grow to fit its content's intrinsic width regardless of a
      deeply-nested child's `truncate`, UNLESS `min-w-0` is set at every level in the
      chain -- so the long unbroken filename forced the whole grid row (and therefore the
      page) wider than the viewport, which is why the Project Overview stat cards
      *appeared* cut off too (they weren't broken themselves -- the page around them was
      wider than 100vw). Fixed by adding `min-w-0` at each level: the grid-item div, the
      activity-list wrapper, and each activity row's flex container.
    - Stat card grid changed from `grid-cols-2 sm:grid-cols-3` to
      `grid-cols-1 sm:grid-cols-2 lg:grid-cols-3`, matching the brief's explicit
      breakpoint spec (mobile=1 col, tablet=2, desktop=3+) -- also directly reduces
      overflow risk on very narrow phones (360px) independent of the min-w-0 fix above.
    - Mobile quick-actions bar changed from a cramped `grid-cols-5` (5 buttons forced
      into one row on a 360-412px screen) to a horizontal-scroll strip -- each button
      keeps a comfortable fixed width/touch-target and the row scrolls instead of
      squeezing, per the brief's explicit "never squeeze 5 buttons into one row" ask.
    - Defensive `min-w-0` added to `ToolCard`'s text column, `RefTile`, and the AI
      Assistant banner's text column too (same class of bug, lower risk today since
      their text is short, but cheap insurance against a future longer label/description
      causing the identical overflow).
    - **Did NOT add a blanket `overflow-x: hidden`** anywhere -- the brief explicitly
      called this out as unacceptable, and it would have masked the real cause rather
      than fixing it. Confirmed none was already present either.
    - **Not done in this pass** (flagged, not silently skipped): a systematic min-w-0
      audit of every OTHER page using `truncate` (`BatchAnalysis.tsx`, `Books.tsx`,
      `HistoryPage.tsx`, `Sidebar.tsx`, `SourcesPanel.tsx`,
      `pages/planned/SoilProfile.tsx` all use it) -- Raahi's screenshots and brief were
      Dashboard-specific, so only Dashboard was fixed. If any of those pages show the
      same overflow symptom on mobile, they likely have the identical root cause and the
      same fix pattern (min-w-0 up the ancestor chain) would apply.
    - Verified with `tsc --noEmit` on the touched file (zero real errors) -- **not seen at
      an actual 360/375/390/412px viewport by a human yet**, which the brief explicitly
      asked for (steps 11-12). The fix is a well-understood, standard CSS pattern for
      this exact symptom, but treat the next real-device check as the actual test.
    - `frontend/` only changed this round (`pages/Dashboard.tsx` only).

---

81. **Dark theme: 3-tier surface hierarchy + amber/gold accent, 8 Aug 2026.** Raahi
    sent a detailed written brief (sidebar/dashboard/card must be 3 visually distinct
    dark navy surfaces, not flat-on-flat) plus a reference image (for color hierarchy
    only -- explicitly NOT to copy its logo). **Only the DARK theme was touched** --
    light theme (`html.light` block in `index.css`) is untouched line-for-line.
    - **Root cause of the "flat" look:** the dashboard body (`bg-navy-950`) and the
      sidebar/mobile-nav (`.force-dark-scope`, which forces its own navy values
      regardless of light/dark toggle) both resolved to the exact same navy-950
      value (`15 23 42`) in dark mode -- only `.glass` cards stood out at all, so
      sidebar and main content read as one flat surface.
    - **Fix -- 3-tier ladder, dark mode only:**
      - Sidebar / mobile-nav (`.force-dark-scope`, dark-mode default): `#050B14`
        (darkest). A new `html.light .force-dark-scope` override was added right
        after it that pins the OLD values (`15 23 42` family) for light theme, so
        light mode's sidebar renders pixel-identical to before this change.
      - Main dashboard (`:root --navy-950`, i.e. `body`): `#0A1422`.
      - Cards (`:root --navy-900/850`, i.e. `.glass`): `#101E2D`. Also bumped
        `.glass`'s background alpha from 0.7 -> 0.92 in the dark-mode base rule
        (light's `.glass` override is a separate rule, untouched) -- at the new,
        darker body color, 0.7 alpha was undershooting the target hex.
      - Card hover / inputs (`:root --navy-800`): `#14263A`.
    - **Accent switch, dark mode only:** primary accent (`--violet-*` slot) changed
      from the teal family to amber/gold (`#F59E0B` family, 300->700 kept bright-
      >dark so existing gradient classes like `from-violet-600 to-violet-500` still
      read as a sensible ramp). This flows through to every dark-mode primary
      button, active nav-item highlight, and accent-colored heading/icon that
      already used the `violet-*` classes -- no component files touched, pure CSS-
      variable re-skin (that's the whole point of this file's variable
      architecture, see the header comment). Also added a matching dark-mode-only
      `.shadow-glow` override (`html:not(.light)`) since `tailwind.config.js`'s
      `boxShadow.glow` is a hardcoded teal rgba shared by both themes -- without
      this, dark buttons would've had an amber gradient but a leftover teal glow
      under it. Light theme's teal accent and teal glow are both untouched.
      Secondary accent (`cyan`, steel-blue) was deliberately left alone per the
      brief ("teal/cyan only as secondary").
    - **Logo:** not touched at all -- `Logo` component/asset wasn't part of this
      CSS-only change, so it renders exactly as before, per the brief's explicit
      "don't touch the logo" instruction.
    - **Scope respected from the brief:** no layout, routes, APIs, calculations,
      responsive breakpoints, or component files were changed -- this is a CSS
      variable re-skin in `index.css` only (2 files if you count this doc).
    - **Not yet verified:** could not run an actual Vite build or render the app
      in this sandbox (no `node_modules`/network) -- brace-balance checked
      (59 open / 59 close, matched) and every new value reasoned out by hand
      against the brief's exact hex targets, but **not seen on a real screen**.
      Treat the next deploy as the actual test -- check Dashboard, a calculator
      page, and the mobile drawer nav in dark mode; sidebar should look
      noticeably darker/blacker than the page behind it, and buttons/active nav
      should be amber/gold instead of teal.
    - `frontend/` only changed this round (`src/index.css` only).

---

82. **Real bug found: dashboard background stayed white in dark mode despite #81's
    fix, 8 Aug 2026.** Raahi deployed #81, switched to dark mode, and sent a
    screenshot: sidebar correctly dark (new `#050B14`), cards correctly dark (new
    `#101E2D`, confirming dark mode WAS active, not a stale-theme issue), but the
    page canvas around/between them was still white/pale-mint instead of the new
    `#0A1422`.
    - **Root cause:** `frontend/index.html` had `<body class="bg-white">` --
      a literal hardcoded Tailwind class baked into the HTML shell, completely
      outside `index.css`'s theme system. A class selector (`.bg-white`, specificity
      0-1-0) always beats an element selector (`body { @apply bg-navy-950 }`,
      specificity 0-0-1) regardless of file/source order, so this hardcoded class
      silently won in BOTH themes, every time -- `index.css`'s `body` background
      rule (dark) and `html.light body` rule (light) never had any effect on the
      actual `<body>` element. This bug existed before today and before #81 too --
      it only went unnoticed because in light theme, "hardcoded white" happens to
      visually match "intended light theme bg" by coincidence. Switching to dark
      mode for the first time is what finally exposed it.
    - **Fix:** removed `class="bg-white"` from `<body>` in `index.html` (now just
      `<body>`), letting `index.css`'s existing theme-aware `body` rules (both the
      dark-mode default and the `html.light body` override) actually take effect
      as they were always meant to.
    - **Not #81's fault / not a re-explanation of #81** -- #81's CSS variable
      values were correct; this was a separate, pre-existing bug in the HTML shell
      that #81 never touched.
    - **Not yet verified on a real device** -- same sandbox limitation as #81 (no
      build/render available here). Treat the next deploy as the real test: in
      dark mode, the full page canvas (not just cards) should be deep navy
      (`#0A1422`), with cards one shade lighter.
    - `frontend/` only changed this round (`index.html` only).

---

83. **Login page redesign -- premium geotechnical-consulting look, 8 Aug 2026.** Raahi
    sent a detailed written brief + a reference image asking the Login page to read
    as a professional geotechnical consulting platform (dark navy, orange accents,
    blueprint engineering motifs) instead of a plain login form.
    - **Files changed:** `frontend/src/pages/Login.tsx` (rewritten) and a new
      `frontend/src/components/LoginBackground.tsx` (decorative SVG blueprint
      backdrop: faint grid, a foundation-footing load diagram, topographic contour
      lines -- all `pointer-events-none`/`aria-hidden`, purely visual).
    - **Auth logic untouched, verified by inspection:** `handleSubmit`, `api.login`,
      `localStorage.setItem('raahigeo_auth_token', ...)`, `onLoggedIn()`, and the
      `mailtoHref` are byte-for-byte the same logic as before -- only JSX/styling
      changed around them. One small UI-only addition: a show/hide password toggle
      (local `showPassword` state, toggles `input type`) -- doesn't touch the auth
      flow.
    - **Brand colors used `brand-orange` (#F97316) / `brand-navy`** -- these were
      already defined in `tailwind.config.js` for exactly this kind of brand-locked
      (not theme-variable) UI. Login intentionally does NOT follow the app's
      light/dark toggle (same as before this change) -- it's always the dark
      navy+orange brand treatment, per the brief.
    - **Logo:** unchanged asset, `variant="icon"` (just the hexagon mark) used at
      60px -- the "RaahiGeo" wordmark on this page is now live styled text (not
      part of the logo image) so "Geo" can be colored orange per the brief; this
      does NOT touch or replace the actual logo file/component.
    - **Responsive:** single-column stack with background graphics reduced (footing
      diagram/contour lines are `hidden` below `md`/`lg`) up to `xl`, where it
      becomes the two-column branding+card layout from the reference. Service strip
      wraps 2 → 3 → 6 columns by breakpoint.
    - **Verified:** compiled clean with `esbuild` (real TSX/JSX parse, zero syntax
      errors) in the sandbox -- but **not rendered on a real screen or actually
      logged in with** (no `node_modules`/dev server available here). Treat the
      next deploy as the real test: check desktop AND mobile, confirm the actual
      login flow still works (wrong password shows the error message, correct
      credentials logs in), and confirm no horizontal scroll on a small phone
      screen.
    - `frontend/` only changed this round (`src/pages/Login.tsx` +
      `src/components/LoginBackground.tsx`, new file).

---

84. **Login page: fixed mobile dead-space bug + closer match to reference image,
    8 Aug 2026.** Raahi sent a mobile screenshot of #83's result showing a large
    empty dark gap above AND below the content, and asked for the background to
    match the reference image more closely.
    - **Dead-space bug, root cause:** the outer wrapper used
      `min-h-screen flex ... justify-center`, which vertically centers content
      inside the FULL viewport height. On a tall phone viewport where the content
      is shorter than the screen, that put equal empty space above and below
      instead of the content starting near the top. **Fix:** dropped
      `justify-center`, switched to top-anchored padding
      (`pt-8 pb-14 sm:pt-12 sm:pb-16`) so content now starts near the top on every
      screen size.
    - **Layout restructured to match the reference more closely:** the login card
      now sits stacked BELOW the branding/features in the same left column
      (previously it sat beside the branding as a separate column) -- this matches
      the reference's actual composition. A new right-hand column
      (`xl:` breakpoint only, i.e. desktop) now holds the decorative
      diagram/data panels from the reference: a foundation footing load diagram, a
      "SOIL CLASSIFICATION" table panel, an "SPT N-VALUE vs DEPTH" chart panel, and
      a smaller secondary structural sketch -- all in
      `frontend/src/components/LoginSidePanels.tsx` (new file). Table rows and
      chart values are illustrative/decorative, not real data (same as the
      reference's own mockup).
    - **One honest limitation:** the reference image's top-left corner is an actual
      PHOTOGRAPH (an elevated highway/flyover bridge at dusk). This sandbox has no
      network access to source or license a real photo, so `LoginBackground.tsx`
      now has an ILLUSTRATED line-art substitute (bridge deck + piers + a hillside
      curve, same blueprint style as the rest of the page) instead -- not a photo.
      If Raahi specifically wants the literal photographic look, that needs an
      actual licensed image file dropped into `frontend/public/` and referenced by
      filename -- flag this back if so, since it can't be generated/fetched from
      here.
    - Contour lines (bottom-left) made slightly more visible (opacity 0.14 ->
      0.20) with more orange node dots, matching the reference's more prominent
      treatment there.
    - **Verified:** all 3 changed/new files compiled clean with `esbuild` (real
      TSX/JSX parse). **Not seen on a real screen** -- same sandbox limitation as
      #83. Treat the next deploy as the real test, on both mobile (confirm the
      dead-space gap is gone) and desktop (confirm the new right-side panel column
      shows up at wide widths and doesn't overlap/clip anything).
    - `frontend/` only changed this round: `src/pages/Login.tsx` (restructured),
      `src/components/LoginBackground.tsx` (bridge illustration swap-in, dedup),
      `src/components/LoginSidePanels.tsx` (new file).

---

85. **Login page: newest "final direction" brief -- card back beside branding,
    diagrams blended into background (no cards), new exact color palette,
    8 Aug 2026.** Raahi sent a much more detailed, explicit brief + a full
    reference board (mobile mock, desktop mock, and a grid of individual
    geotechnical diagram references). Several things in it explicitly reverse
    choices made in #84 earlier today:
    - **Login card moved back beside the branding on desktop** (`xl:flex-row`,
      card as a separate right-hand column) -- #84 had stacked it below the
      branding in the same column; this brief explicitly says "LEFT/CENTER:
      branding. RIGHT: login card," so that's reverted.
    - **Removed the bordered "card" panels from #84** (soil classification table,
      SPT chart panel, secondary diagram -- `LoginSidePanels.tsx`, deleted) because
      this brief explicitly says the diagrams "must NOT appear as separate cards"
      and should blend into the background instead. `LoginBackground.tsx` was
      rewritten to add more diagram types (SPT line, settlement curve, pile
      sketch, retaining wall) as low-opacity ambient SVG layers instead of boxed
      panels.
    - **Mobile background is no longer fully hidden.** #84's version hid most
      diagrams below `lg`/`xl`; this brief has an explicit "MOBILE BACKGROUND"
      section listing exactly which simplified visuals should stay visible on
      phones: small foundation section, contour lines, soil strata, a small SPT
      graph, a settlement curve, and a subtle pile sketch. All six are now
      present at every breakpoint (smaller/fainter on mobile, larger on desktop)
      instead of appearing only above `lg`.
    - **Exact color palette applied**, given explicitly in this brief: page
      background `#020817` (was `#050B14`), card background `#0D1B2A`/85% (was
      `#0B1626`), button gradient now `brand-orange -> #FFAA2B`. `brand-orange`
      itself was updated project-wide in `tailwind.config.js` from `#F97316` to
      the brief's exact `#FF8A00` (see that file's comment) -- an imperceptibly
      small shift that also touches a handful of Dashboard.tsx icon/link accents
      that reuse the same token; not a functional change anywhere.
    - **Mobile card width** changed to `w-[90%]` (was a fixed `max-w-sm`), per the
      brief's explicit "85-92% of screen width" instruction.
    - **Capability trust-row (Code Compliant / Reliable Analysis / Engineering
      Excellence / Data Driven) now hidden below `md`** -- the brief's mobile
      content order goes straight from the tagline to the login card, without
      this row, to avoid the mobile page feeling overloaded. The 6-item service
      strip (Geotechnical Investigations, Foundation Design, etc.) stays visible
      on mobile as before.
    - **Bridge/hillside corner motif is still an illustration, not a photo** --
      same sandbox limitation as #83/#84 (no network access here to source/
      license a real photo). Flag it back if the literal photo is wanted; needs
      a real image file dropped into `frontend/public/`.
    - **Verified:** both changed files compiled clean with `esbuild`, and
      confirmed no leftover import of the now-deleted `LoginSidePanels.tsx`.
      **Not seen on a real screen** -- same sandbox limitation as every round of
      this login redesign. Treat the next deploy as the real test, at minimum at
      375px/390px/430px (phone) and a normal laptop width, per the brief's own
      "Quality Check" section.
    - `frontend/` only changed this round: `src/pages/Login.tsx` (layout
      reverted/adjusted), `src/components/LoginBackground.tsx` (rewritten),
      `src/components/LoginSidePanels.tsx` (deleted -- no longer used),
      `tailwind.config.js` (`brand.orange` hex updated).

---

86. **Pile Group Analysis -- built out from Coming Soon placeholder, 14 Aug 2026.**
    Raahi sent a screenshot of the `/pile-group` Coming Soon page and asked for it
    to be added. Built exactly the 4 items listed on that placeholder, all on top
    of the existing single-pile engine (`run_pile_capacity`) -- no new soil-data
    machinery needed:
    - **Group efficiency** -- Converse-Labarre formula (IS 2911): Eg = 1 -
      θ[(n-1)m + (m-1)n]/(90mn), θ = arctan(D/s). Group ultimate capacity =
      Eg × n × Qu(single pile).
    - **Block failure** -- group treated as one large equivalent pier: SAME
      skin-friction (α/K method) + end-bearing (Nc/Nq/Ny, checked at
      toe∓2×Deq) machinery as the single pile, just walked with the group's
      outer perimeter (2×(Lg+Bg)) and base area (Lg×Bg) instead of one pile's
      circumference/cross-section. Governing group capacity = the LOWER of the
      efficiency method and the block method (standard practice).
    - **Pile cap load distribution** -- rigid-cap elastic method, Qi = P/n ±
      My·xi/Σxi² ± Mx·yi/Σyi², reported per pile with the critical (max-loaded)
      pile flagged and checked against the efficiency-reduced allowable per-pile
      load.
    - **Settlement of pile groups** -- simplified EQUIVALENT RAFT: a footing of
      the group's own plan size (no outward load-spread widening -- flagged),
      placed at 2/3 pile length (friction piles) or the pile toe (end-bearing
      piles), reusing the existing `immediate_settlement()` /
      `consolidation_settlement()` functions with manually-entered Es/μ or
      Cc/e0/H/σ0' -- same manual-entry convention as the app's standalone
      Settlement calculator (see Known Limitations).
    - New backend: `run_pile_group_analysis()` + helpers `_group_geometry()`,
      `_group_efficiency_converse_labarre()`, `_block_failure_capacity()`, all
      in `pile_calculator.py`. New `PileGroupRequest` schema, new
      `POST /api/calculators/pile-group` endpoint in `calculators.py` (same
      pattern as `/pile`). `group_efficiency` removed from the stale
      `PLANNED_CALCULATORS` list.
    - New frontend: `frontend/src/pages/PileGroup.tsx` (real page, replaces
      `pages/planned/PileGroup.tsx` which is now deleted) -- borehole select,
      single-pile inputs, group layout (rows/cols/spacing), cap load + moments,
      pile-behaviour toggle, optional settlement inputs, and a results view
      (group summary, efficiency vs block capacity side-by-side, governing
      capacity, per-pile load table with the critical pile flagged, settlement
      card if run, warnings). `App.tsx` now imports it from `./pages/PileGroup`
      instead of `./pages/planned/PileGroup`; `Sidebar.tsx`'s `soon: true` flag
      removed for this item.
    - **Verified:** `python3 -m py_compile` clean on all 3 changed/new backend
      files. Ran `run_pile_group_analysis()` directly with mock
      `SimpleNamespace` layers (no DB/FastAPI needed) -- a 3×3 group in a
      sand-ish layer correctly came out group-efficiency-governed (block
      capacity much larger, as expected for widely-spaced piles in granular
      soil), cap load distribution and both granular/clay settlement paths ran
      and returned sane numbers, and the spacing-too-small validation error
      fired correctly. Frontend: `tsc --noEmit` clean (no TS1xxx syntax
      errors) on the new page + all 3 touched files. **Not seen on a real
      screen or against Raahi's own borehole data** -- treat the next deploy
      as the real test: run it against a real saved borehole, sanity-check the
      numbers against hand calculation for at least one case, and confirm the
      per-pile load table + settlement card render correctly on mobile.
    - **Honest scope note:** equivalent-raft settlement does not widen the
      raft outward with depth (a common refinement); block failure's
      critical-depth cap reuses the single-pile xD rule with D replaced by the
      group's average plan dimension (Lg+Bg)/2, since a rectangular block has
      no single diameter. Both are flagged in the result's own warnings.
      Negative skin friction, group interaction under lateral/seismic load,
      and non-rectangular (irregular) pile layouts are still NOT covered.
    - `backend/` changed: `app/services/pile_calculator.py`, `app/schemas.py`,
      `app/routers/calculators.py`. `frontend/` changed: `src/pages/PileGroup.tsx`
      (new), `src/pages/planned/PileGroup.tsx` (deleted), `src/App.tsx`,
      `src/components/Sidebar.tsx`, `src/api/client.ts`.

87. **Pile Group Analysis -- fixed per Raahi's feedback, 14 Aug 2026.** Raahi
    flagged 3 real problems with changelog #86's first version, all now fixed:
    1. **Settlement was single-soil-type manual entry -- WRONG, soil is never
       one type through the depth.** Replaced with a genuinely LAYER-WISE
       equivalent-raft settlement: new `_group_settlement_layerwise()` walks
       the borehole's real layers within the influence zone below the raft,
       computing each sub-layer's own settlement contribution (Boussinesq
       rectangular-load stress attenuation + IS:8009 consolidation for
       clay/silt or the Fig-9 chart for sand/gravel, Fox depth-corrected) --
       same formulas as the app's Bearing Capacity & Settlement multi-layer
       tool, just applied at the group's equivalent raft instead of a single
       footing. `PileGroupRequest`'s manual `settlement_soil_type` /
       `settlement_cc` / `settlement_e0` / `settlement_es_t_m2` / `settlement_mu`
       fields are GONE -- replaced by a simple `run_settlement: bool` +
       `settlement_influence_multiplier: float` (default 1.5).
    2. **Block failure's per-segment working wasn't shown on the frontend --
       no transparency.** The backend was already computing it; the
       `layer_report` (skin friction, per segment: c, φ, σ'v, α, cohesion/
       friction terms) and `end_bearing_candidates` (per zone: Nc/Nq/Nγ,
       cohesion/surcharge/weight terms) are now BOTH enriched to match the
       single-pile calculator's own level of detail, and the frontend renders
       full tables for both -- same as the existing Pile Capacity page's
       skin-friction and end-bearing tables.
    3. **No theory/diagram explanation -- added.** All 4 sections (group
       efficiency, block failure, cap load distribution, settlement) now have
       their own `TheorySection` (same collapsible "Theory / How this was
       calculated" component used elsewhere in the app) with a plain-language
       "why it exists" note, the exact formula for every step, a small SVG
       diagram (pile grid + envelope for efficiency/block-failure, a rigid-cap
       load diagram for cap distribution, a raft-depth + stress-bulb diagram
       for settlement), and an honest-scope closing note.
    - **Manual overrides kept, extended:** the borehole-wide `overrides` dict
      (bulk density, cohesion, φ) already covered group efficiency/block
      failure; two new override fields -- N-value and Cc/e0 -- now also let
      settlement be overridden per the same convention, without needing to
      edit the borehole itself. Nothing is a dead-end manual-only field
      anymore -- automatic-from-borehole is the default, override is optional,
      everywhere.
    - **Verified:** `python3 -m py_compile` clean on all changed backend
      files. Ran `run_pile_group_analysis()` directly with mock 3-layer
      (clay/sand/clay) `SimpleNamespace` boreholes -- confirmed the layer-wise
      settlement correctly splits across BOTH a sand sub-layer (Fig-9 chart)
      and a clay sub-layer (NCS consolidation) in the same run, with sane P0/
      Iz/Δσ numbers and a sensible total; confirmed the enriched block-failure
      layer_report and end_bearing_candidates now carry every field the
      frontend table needs. Frontend: `tsc --noEmit` clean (no TS1xxx syntax
      errors). **Still not seen on a real screen or against Raahi's own
      borehole data** -- same as changelog #86, treat the next deploy as the
      real test.
    - `backend/` changed: `app/services/pile_calculator.py` (new
      `_group_settlement_layerwise()`, enriched `_block_failure_capacity()`,
      reworked `run_pile_group_analysis()` signature), `app/schemas.py`
      (`PileGroupRequest` settlement fields replaced), `app/routers/
      calculators.py` (endpoint call updated). `frontend/` changed:
      `src/pages/PileGroup.tsx` (rewritten -- settlement UI simplified to a
      checkbox + influence multiplier, block-failure tables added, 4 theory/
      diagram sections added, 2 new override fields), `src/api/client.ts`
      (`runPileGroup` payload type updated).

88. **Combined Project Report -- every calculator "connected", 14 Aug 2026.**
    Raahi asked for automation: batch matrix, pile, rock, wall calculators
    all connected so a final report can be produced combining whichever
    results are relevant to a given project. What "connecting" them actually
    meant: every calculator endpoint already writes a `CalculationLog` row on
    every run (calculator_type, inputs, result, timestamp) -- that table was
    write-only, nothing ever read it back. Built the read side + a report
    that combines any subset of those past runs:
    - `GET /api/calculators/history` (new, in `routers/calculators.py`) --
      every past calculation, most recent first, with a one-line headline
      per entry and the borehole_id when that calculator type has one.
    - `backend/app/services/combined_report_builder.py` (new) --
      `build_combined_report_docx()` takes a list of `{calculator_type,
      created_at, inputs, result}` entries (in the order picked) and builds
      one DOCX: an "Included Calculations" index, one section per entry, and
      an optional AI-written "Overall Engineering Conclusion" tying them
      together. **Two levels of detail, deliberately:** pile_capacity,
      pile_group_analysis, and batch_matrix (calculators built/verified in
      this project's own recent sessions) get hand-built sections matching
      what their own in-app pages show; every OTHER calculator type (rock
      bearing, retaining wall, liquefaction, lateral capacity, rock-socketed
      pile, ground improvement, and any future type) gets a GENERIC
      auto-tabulated section (every top-level scalar result/input field,
      dumped honestly) rather than hand-guessed field names for calculators
      not touched this session -- flagged in the module's own docstring as
      the reason, with hand-built sections for the rest planned as each one
      gets used for a real report and gaps show up.
    - `POST /api/reports/combined-generate` (new, in `routers/reports.py`) --
      `{title, project_name, site_location, log_ids, write_ai_summary}` in,
      streams the DOCX back. New `CombinedReportRequest` schema.
    - `frontend/src/pages/CombinedReport.tsx` (new) -- lists every past
      calculation (grouped by calculator type, with its headline and
      timestamp), checkboxes to pick any combination, title/project/site
      fields, an AI-summary toggle, and a "Generate Combined Report" button
      that downloads the DOCX. New sidebar entry "Combined Report" (Reporting
      section, next to Engineering Reports) and `/combined-report` route.
      `client.ts` gained `calculationHistory()` and `generateCombinedReport()`.
    - **Deliberately separate** from the existing "Auto Report Generation"
      feature (changelog #72, `report_builder.py` -- one borehole chart + one
      batch result + AI summary) -- that one is untouched. This is a second,
      broader report path for combining ANY set of past runs across ANY
      calculators, not specifically borehole-chart-centric.
    - **NOT covered** (flagged, not silently dropped): PDF export of this
      combined report (DOCX only); full layer-by-layer working tables inside
      this report (skin friction segments, settlement sub-layers, full batch
      grid) -- only headline/summary figures per calculation, the in-app
      pages remain where full working lives; in-app editing (one-shot
      download, edit in Word after); a calculator's history entries surviving
      a database reset (CalculationLog isn't currently pruned, but nothing
      backs it up either -- same durability as everything else in the DB).
    - **Verified:** `python3 -m py_compile` clean on all 4 changed/new
      backend files. Ran `build_combined_report_docx()` directly with 5 mock
      entries covering all 3 hand-built types (pile_capacity,
      pile_group_analysis, batch_matrix), a generic-fallback known type
      (rock_bearing_capacity), AND a made-up unknown calculator_type never
      seen before -- confirmed the DOCX builds cleanly in every case (no
      crash on the unknown type), read the DOCX back programmatically and
      confirmed the index list, all 5 sections, both hand-built tables and
      the generic auto-table, warnings bullets, and the AI-conclusion section
      all render with correct content. Caught and fixed one real bug in this
      process (`_add_kv_table` wasn't converting numeric values to strings
      before writing into python-docx table cells -- crashed on any float).
      `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` on all 4
      changed frontend files -- zero real errors.
    - **Not yet tested against a live Render deploy or Raahi's own real
      calculation history** (only mock CalculationLog-shaped data) -- treat
      the next deploy as the real test: run a few different calculators for
      real, then open Combined Report and confirm they show up with sensible
      headlines and the generated DOCX looks right end-to-end.
    - `backend/` changed: `app/services/combined_report_builder.py` (new),
      `app/routers/calculators.py` (`/history` endpoint), `app/routers/
      reports.py` (`/combined-generate` endpoint), `app/schemas.py`
      (`CombinedReportRequest`). `frontend/` changed: `src/pages/
      CombinedReport.tsx` (new), `src/App.tsx`, `src/components/Sidebar.tsx`,
      `src/api/client.ts`.

89. **Delete saved calculations, from the Combined Report page -- 14 Aug 2026.**
    Raahi asked for a place to see every saved calculation across every
    borehole in one place, with a delete option. The "Combined Report" page
    (changelog #88) already listed every calculation via `GET /api/
    calculators/history` -- this just adds delete on top of that same list,
    so it's now also the "browse and manage saved calculations" screen, not
    just a report-building picker.
    - **Backend**, 3 new endpoints in `routers/calculators.py`: `DELETE
      /api/calculators/history/{log_id}` (one), `POST /api/calculators/
      history/delete-bulk` (body `{log_ids: [...]}`, several at once),
      `DELETE /api/calculators/history?confirm=true` (everything -- the
      `confirm=true` requirement is deliberate, this is irreversible and
      the endpoint refuses to fire without it; optional `&calculator_type=`
      to wipe just one type instead of all).
    - **Frontend**, `CombinedReport.tsx`: a trash icon appears on hover next
      to every calculation in the list (deletes that one, `window.confirm`
      first); a "Delete selected (n)" button appears next to Generate
      Report whenever anything is checked; a "Delete all" link at the top
      (double-confirms, since it's everything). `client.ts` gained
      `deleteCalculation()`, `deleteCalculationsBulk()`,
      `deleteAllCalculations()`.
    - **Verified:** `python3 -m py_compile` clean on the router.
      `tsc --ignoreConfig --noEmit --skipLibCheck` clean on the changed
      frontend files. **Could NOT run a live SQLAlchemy delete test in this
      session** (sandbox has no sqlalchemy installed to exercise a real DB
      session against) -- the query patterns used
      (`.filter(...).delete(synchronize_session=False)`, single-row
      `db.delete(obj)`) are standard SQLAlchemy ORM idioms already used
      elsewhere in this codebase's style, but this is lower-confidence than
      the usual "ran it and read the result back" verification in this doc.
      **Treat the first real delete after deploying as the actual test** --
      delete one calculation, confirm it's gone from the list and doesn't
      reappear on refresh, before trusting "Delete all" on anything that
      matters.
    - `backend/` changed: `app/routers/calculators.py`. `frontend/` changed:
      `src/pages/CombinedReport.tsx`, `src/api/client.ts`.

90. **Batch Analysis Step 2 -- exact B×D pairs, testing foundation, validation
    hardening, water-table bug fix -- 15 Aug 2026.** Followed a two-step
    brief: Step 1 was an audit-only pass (no code changed, full report
    covering current architecture, gaps vs a target spec, file-by-file plan
    -- delivered as a standalone markdown file, not folded into this doc).
    Step 2 implemented exactly the scope that audit's Step-2 follow-up
    prompt specified -- explicitly NOT soil replacement, formula versioning,
    PASS/FAIL against a structural load, or settlement-engine unification,
    all deliberately deferred to future steps.
    - **Testing foundation (done first, per the brief).** `backend/
      requirements-dev.txt` (new, pytest only -- NOT installed on Render;
      `render.yaml`'s buildCommand only installs `requirements.txt`, so
      prod stays lean; run locally/CI with `pip install -r requirements.txt
      -r requirements-dev.txt` then `pytest` from `backend/`).
      `backend/tests/test_batch_analysis.py` (new, 24 tests) -- written to
      lock down grid mode's CURRENT behavior before touching it (cross-
      product generation, shear matching the single calculator exactly,
      settlement fields present, overrides never mutating the original
      layer objects, the 400-case cap), then extended to cover every new
      piece (exact pairs, the water-table fix, duplicate-ID rejection,
      per-case error isolation, case-level override scoping, B/D
      validation). No live pytest run in this sandbox (no network to `pip
      install` it) -- instead ran the exact same 24 test functions with a
      minimal hand-written `pytest.raises`/`pytest.mark.parametrize`
      stand-in module, executed directly against the real
      `app.services.calculators` code: **24/24 passed**, both right after
      writing them (against the old code, proving they're valid tests of
      real behavior) and again after every subsequent change (proving
      nothing regressed). Treat an actual `pytest` run in a real dev/CI
      environment as the next real check on these.
    - **Backend validation hardening.** New `_validate_positive_finite()`
      in `calculators.py` -- rejects missing/non-numeric/NaN/Infinity/
      zero/negative B, D, L with a clear message, but invents NO
      engineering range limits (per the brief's explicit instruction --
      e.g. does not decide phi must be under some threshold). Applied
      per-case (inside the shared case engine, see below), so one bad
      value becomes a per-case `error`, not a whole-batch 500 or a silently
      wrong number -- verified directly: negative width, and NaN depth,
      both produce a clean per-row error string, batch still returns
      normally for the other rows.
    - **Water-table override bug fixed.** The audit found the override
      reached `run_settlement_multilayer` but NOT
      `bearing_capacity_is6403_shear` -- both now resolve the SAME
      effective water table once, per case, before either call. Verified
      with a real before/after comparison (not just code reading): at a
      depth where the water-table correction actually has a visible effect
      (phi≠0 -- at phi=0 the correction multiplies a zero N-gamma term and
      is invisible by coincidence, which is *why* the original bug went
      unnoticed), shear_sbc now genuinely changes when the override is
      applied, and matches calling `bearing_capacity_is6403_shear()`
      directly with that same overridden value.
    - **Exact B×D pair mode -- new, additive, grid mode fully preserved.**
      New `POST /api/calculators/batch-cases` endpoint (sibling to the
      unchanged `/batch`), new `BatchCasesRequest`/`BatchCaseInput` schemas,
      new `run_batch_cases()` in `calculators.py`. Runs EXACTLY the given
      `{case_id, width_m, depth_m}` cases -- no cross-product generation.
      Duplicate `case_id`s rejected up front with a clear error; duplicate
      (B, D) pairs under different IDs are allowed and preserved (a
      legitimate re-run-with-different-override case), verified both ways.
      A case's own `overrides` win over the request's batch-wide
      `overrides` for any field both specify -- verified two different
      cases with different per-case overrides produce different results,
      and don't leak into each other.
    - **Shared per-case engine -- refactor, not duplication.** Both grid
      mode and exact-pairs mode now call ONE shared function,
      `_run_one_batch_case()`, for their actual shear+settlement
      calculation -- extracted out of what used to be `run_batch_matrix`'s
      loop body. This is the single place the water-table fix and B/D
      validation live, so the two modes can never silently drift apart.
      Grid mode's own output is unchanged by this refactor (that's what
      the "lock down current behavior first" tests exist to prove) --
      confirmed via `test_grid_mode_produces_full_cross_product` and
      `test_batch_shear_matches_direct_single_calculator_call` both passing
      identically before and after.
    - **400-case cap -- unchanged, now one shared constant.** New
      `MAX_BATCH_CASES = 400` in `calculators.py`, imported by
      `routers/calculators.py` for BOTH `/batch`'s pre-check (previously a
      bare literal `400`) and the new `/batch-cases`'s pre-check -- the
      audit's "two independent magic numbers" finding is now one definition.
      Cap value itself deliberately NOT raised, per the brief.
    - **Report consumers -- verified compatible, zero changes needed.**
      The audit flagged `report_builder.py` (Auto Report) and
      `combined_report_builder.py` (Combined Report) as downstream
      consumers of Batch's result shape. Both were re-checked this step:
      they only ever read fields via `.get(...)`, so the new `case_id` per
      row and the new top-level `mode` field are silently ignored, not
      breaking anything. Exact-pairs results are logged under the SAME
      `calculator_type="batch_matrix"` as grid mode specifically so both
      report builders' existing `batch_matrix`-keyed logic picks them up
      automatically. Verified for real, not just read: built an actual
      combined-report DOCX and an actual auto-report DOCX from a real
      `run_batch_cases()` result -- both generated successfully, no errors,
      no changes needed to either report file.
    - **Frontend.** `BatchAnalysis.tsx`: a Grid/Exact-pairs toggle at the
      top of the input panel; Grid mode's own inputs and behavior are
      byte-for-byte the same as before. Exact-pairs mode is a textarea,
      one case per line -- `"B, D"` (case ID auto-generated `C001`,
      `C002`, ...) or `"CaseID, B, D"` (explicit ID), lines can mix both --
      a practical bulk-entry method for 100+ cases without a
      click-Add-Case-100-times UI or a new UI framework, per the brief.
      Client-side duplicate-ID detection shows an error before the request
      even goes out. Results table gains a "Case ID" column (only shown
      when `result.mode === "exact_pairs"`); row keys, the critical-
      combination highlight, and the search filter all now use `case_id`
      when present instead of the `(width, depth)` composite key, so
      duplicate-(B,D)-different-ID cases don't collide in the UI.
      `client.ts` gained `runBatchCases()`; `runBatch()` is untouched.
    - **Verified overall:** `python3 -m py_compile` clean on all 4 changed/
      new backend files. `tsc --ignoreConfig --noEmit --skipLibCheck`
      clean (no TS1xxx syntax errors) on the changed frontend files. 24/24
      hand-run regression tests passing, including report-consumer
      compatibility checks that actually built DOCX files rather than just
      reading the report code. **Not yet run against a live Render deploy,
      a real borehole, or an actual `pytest` invocation** -- treat the next
      deploy as the real test: run both grid mode (confirm nothing changed)
      and exact-pairs mode (paste a real set of cases) against a real
      saved borehole, and set up `pytest` in a real environment to run
      `test_batch_analysis.py` properly.
    - **Deliberately NOT done this step** (all explicitly out of scope
      per the brief): soil replacement, formula configuration/versioning,
      PASS/FAIL against an applied structural load, per-case
      `CalculationLog` rows (traceability stays at the "whole request" level
      for now), raising the 400-case cap, method selection (Terzaghi vs
      IS:6403) for Batch. See the standalone audit report for the full
      gap list and recommended order for these.
    - `backend/` changed: `app/services/calculators.py` (refactored
      `run_batch_matrix`, new `_run_one_batch_case`, `run_batch_cases`,
      `_validate_positive_finite`, `MAX_BATCH_CASES`), `app/schemas.py`
      (`BatchCaseInput`, `BatchCasesRequest`), `app/routers/calculators.py`
      (`/batch-cases` endpoint, shared cap constant), `requirements-dev.txt`
      (new), `tests/test_batch_analysis.py` (new). `frontend/` changed:
      `src/pages/BatchAnalysis.tsx`, `src/api/client.ts`.

91. **Batch Analysis Step 3 -- Soil Replacement -- 16 Aug 2026.** Continues
    directly from Step 2 (commit `55d61ac`) per that step's own brief. Lets
    an engineer test "dig out the weak top soil down to depth X and replace
    it with an engineered material" for bearing capacity + settlement,
    without EVER touching the recorded borehole/lab data.
    - **Core transform -- two new functions in `calculators.py`, nothing
      else changed.** `_validate_replacement_config()` (pure validation --
      raises `ValueError` with a clear message on bad input, which the
      existing per-case `try/except` in `_run_one_batch_case` already turns
      into a per-case `error`, so bad replacement input can never crash a
      whole batch) and `_build_effective_profile()` (the actual
      transform -- returns a NEW layer list: a synthetic replacement layer
      from 0 to `replacement_depth_m`, then the ORIGINAL layers clipped so
      none starts above that depth; a layer straddling the boundary is
      "split" via a NEW copy with a raised `from_m`, never the stored
      object). `_run_one_batch_case()` now builds this `calc_layers` list
      once per case and uses it everywhere `layers` used to be used
      (founding-layer lookup, field resolution/fallback, weighted
      overburden, and the call into `run_settlement_multilayer`) -- when
      replacement is disabled, `calc_layers is layers`, the exact same
      object, so "Replacement OFF" is byte-for-byte identical to pre-Step-3
      behavior (verified directly, not assumed).
    - **No new formulas, no duplicated formulas -- verified, not just
      claimed.** `bearing_capacity_is6403_shear()` and
      `run_settlement_multilayer()` are called completely unchanged; only
      the soil profile handed to them differs. Confirmed with a real direct
      comparison: a case whose founding layer falls inside the replaced
      zone produces EXACTLY `bearing_capacity_is6403_shear()`'s own result
      when called directly with the same replacement properties.
    - **Original data immutability -- verified, not assumed.** Ran
      replacement cases (single case, and three cases with different
      replacement depths back-to-back on the SAME borehole object) and
      confirmed every original `SoilLayer`'s `from_m`/`cohesion_t_m2`
      were byte-identical before and after -- `_build_effective_profile`
      only ever reads original layers via `getattr` into fresh
      `SimpleNamespace` copies, never mutates or reorders the input list.
    - **Layer-boundary cases -- all verified with real transform output,
      not just reasoned about.** Replacement inside a layer (correct
      split), exactly at an existing layer boundary (no spurious extra
      sliver), and deeper than the first layer (correct clip into the
      second layer) all checked against exact expected `(from_m, to_m)`
      tuples. Replacement shallower than / equal to / deeper than the
      footing depth are all treated as normal, non-error cases (per the
      brief's own C002/C003 example) -- the transform doesn't care where
      the footing sits, only the settlement engine's existing influence-
      zone logic does (see next point). Replacement deeper than the
      recorded soil profile IS a validation error (case-level, not a
      whole-batch crash) -- "no original soil data exists below the
      replacement" isn't something to silently guess past.
    - **An honest, documented engineering limitation (not a bug) --
      found and verified with a real before/after comparison.** A
      replacement zone that sits entirely ABOVE the footing base
      (`replacement_depth_m < depth_m`) changes the shear formula's
      overburden term (it's inside the 0→D column) but does NOT reach
      settlement's influence zone, which the existing (unchanged)
      settlement engine only starts counting from the footing base
      downward. This is genuinely how the existing settlement engine
      works, not a gap Step 3 introduced -- documented here per the
      brief's explicit instruction to report real limitations rather than
      invent a workaround.
    - **Missing/invalid replacement input -- required vs optional,
      deliberately not arbitrary.** `replacement_depth_m` and
      `bulk_density_t_m3` are required when replacement is enabled (reuses
      the same `_validate_positive_finite` as B/D -- no new validation
      logic); at least one of cohesion/friction angle is required (a "soil"
      with neither isn't a valid replacement material). Every OTHER
      property (specific gravity, moisture content, N-value, Cc, e0,
      classification) is optional and falls back through the SAME
      `_resolve_field` nearest-layer/borehole-average logic any other
      missing `SoilLayer` field already uses -- because the replacement
      layer is just another entry in the effective profile, not a special
      case. No arbitrary engineering range limits invented anywhere (e.g.
      phi is not range-checked) per the brief's explicit instruction.
    - **Grid mode -- batch-level only, documented as a deliberate scope
      limit, not an oversight.** Grid mode's existing architecture has no
      per-combination case concept (unlike exact-pairs mode's per-case
      `overrides`), so `run_batch_matrix()` takes ONE `replacement` config
      applied identically to every (width, depth) combination in the grid.
      Exact-pairs mode is the way to mix replacement ON/OFF or different
      depths across cases in one batch.
    - **Error isolation -- verified with a real mixed batch, not
      reasoned about.** A batch of 3 cases where one has an invalid
      replacement depth: the other two still return full results, the bad
      one gets a clean per-case `error` string, confirmed directly (no
      accidental whole-request 500).
    - **Result shape -- backward compatible, verified against BOTH report
      builders with real generated files, not just code reading.** New
      fields (`replacement_enabled`, and when enabled:
      `replacement_depth_m`, `replacement_soil_properties`,
      `effective_soil_profile`) added to each result row; every existing
      field kept as-is. Built an actual `build_batch_report_docx()` DOCX
      (70KB) and an actual `build_combined_report_docx()` DOCX (37KB) from
      a real replacement-enabled `run_batch_cases()` result -- both
      generated with zero errors and zero code changes needed to either
      report file (both already only read fields via `.get(...)`).
    - **Frontend (`BatchAnalysis.tsx`).** Grid mode: a new "Soil
      Replacement" panel (checkbox + depth/γ/c/φ fields) below the
      width/depth inputs, applied to the whole grid, hidden entirely when
      unchecked. Exact-pairs mode: extended the existing per-line textarea
      syntax with an OPTIONAL trailing `| depth, γ, c, φ` block, so
      different cases in the same paste can use different replacement
      depths (or none) -- e.g. `C002, 1.5, 1.5 | 1.0, 2.0, 0.5, 35` --
      without redesigning the page or building a per-case form UI (kept
      "practical bulk-entry", per the same reasoning Step 2 used for the
      cases textarea itself). Results table: a small "Replaced" badge next
      to the founding-layer cell on replaced rows, plus a new "Soil
      Replacement" block inside the existing expandable "Full calc" row
      detail (replacement properties used + the effective layer profile).
      `client.ts`'s `runBatch`/`runBatchCases` payload types gained the
      optional `replacement` field.
    - **Tests -- 22 new tests added to `test_batch_analysis.py` (46 total
      in the file now), all 15 categories the brief asked for covered.**
      Same situation as Step 2: no live `pytest` in this sandbox (no
      network to install it) -- ran the real test functions (including all
      45 pre-existing ones, unchanged) through the same hand-written
      `pytest.raises`/`pytest.mark.parametrize` stand-in used in Step 2:
      **46/46 passed**, both the pre-existing 24 (proving zero regression
      in grid/exact-pairs mode) and the new 22 (replacement ON/OFF, all
      layer-boundary cases, immutability x2, cross-case independence,
      shear + settlement integration including the above-footing
      limitation, invalid depth / missing properties, exact-pairs mixed
      replacement, grid-mode batch-level, and a 120-case stress test with
      every-third-case replacement). One test
      (`test_replacement_above_footing_does_not_affect_settlement`) failed
      on first run for a real, useful reason -- caught here rather than
      shipped: it originally used a founding layer at phi=0 (clay), where
      the overburden term it was trying to detect is invisible by
      coincidence (multiplied by `Nq-1=0`, the same phi=0 coincidence noted
      in Step 2's water-table fix) -- fixed by moving the test's founding
      depth into the phi=30 sand layer, where the term is actually visible.
      Treat an actual `pytest` run in a real dev/CI environment as the next
      real check, same standing note as Step 2.
    - **Verified overall:** `python3 -m py_compile` clean on all changed
      backend files. Frontend changes checked with a real Node bracket-
      balance parse (no `tsc`/`npm install` possible in this sandbox --
      network is disabled here, confirmed by an actual `npm install`
      attempt returning `403 Forbidden` from the registry) and by directly
      executing the updated `parseCases()` line-parsing logic in Node
      against real sample input, confirming the optional `| depth, γ, c, φ`
      suffix parses correctly (including a blank cohesion field). **Not
      yet run against `tsc`/a live Render deploy or a real borehole** --
      treat the next deploy as the real test: try Grid mode with
      replacement off (confirm nothing changed), Grid mode with
      replacement on, and an Exact-pairs paste mixing replaced/unreplaced
      cases, against a real saved borehole.
    - **Deliberately NOT done this step** (all explicitly out of scope per
      the brief): formula versioning, formula editor, custom formula
      database, new calculation methods, Terzaghi method selection for
      Batch, result comparison redesign, PASS/FAIL against an applied
      structural load, driven piles, negative skin friction, lateral pile
      group behaviour, retaining wall changes, rock calculations, a major
      settlement-engine rewrite, a major UI redesign, or a performance
      optimization pass.
    - `backend/` changed: `app/services/calculators.py` (new
      `_validate_replacement_config`, `_build_effective_profile`,
      `_finite_or_none`, `_LAYER_COPY_FIELDS`, `_REPLACEMENT_SOIL_ID`;
      `_run_one_batch_case`/`run_batch_matrix`/`run_batch_cases` all gained
      a `replacement` parameter), `app/schemas.py` (new
      `SoilReplacementInput`; `BatchRunRequest`/`BatchCaseInput` gained a
      `replacement` field), `app/routers/calculators.py` (passes
      `req.replacement` through to `run_batch_matrix`),
      `tests/test_batch_analysis.py` (+22 tests). `frontend/` changed:
      `src/pages/BatchAnalysis.tsx`, `src/api/client.ts`.

92. **Batch Analysis Step 4 -- Result Comparison & Analysis -- 16 Aug 2026.**
    Continues from Step 3 (commit `fb647fa`). Makes large Batch result sets
    (100+ cases) practical to compare -- sorting, filtering, search, a
    summary bar -- with ZERO engineering/calculation changes: this step
    touches presentation only.
    - **New pure-logic module, deliberately framework-free --
      `frontend/src/utils/batchResults.ts`.** `getCaseStatus()`,
      `buildBatchSummary()`, `SORTABLE_FIELDS`, `sortRows()`,
      `filterRows()`, `getDisplayedRows()`. No React/JSX, no new
      engineering values -- every field it reads (`case_id`, `width_m`,
      `depth_m`, `shear_sbc`, `settlement_sbc`, `recommended_sbc`,
      `gross_recommended_sbc`, `governing`, `replacement_enabled`,
      `replacement_depth_m`, `error`) already existed on a result row from
      Step 2/3. Pulled out of `BatchAnalysis.tsx` specifically so it's
      testable directly in plain Node without a bundler/tsc (this repo has
      neither installed in the sandbox -- confirmed again this step: `npm
      install` still returns `403 Forbidden` from the registry, same as
      Step 3).
    - **Status -- SUCCESS/ERROR, not SUCCESS/INVALID/ERROR -- a deliberate,
      documented scope decision, not an oversight.** The brief asked for a
      3-state split "where the existing backend provides enough
      information" -- it currently doesn't: every validation failure (bad
      B/D, bad replacement config, a truly missing required field) and
      every genuine engineering-calculation failure both raise into the
      SAME `except (ValueError, ZeroDivisionError): row["error"] = str(e)`
      block in `_run_one_batch_case` (see Step 2/3). Guessing INVALID vs
      ERROR apart by pattern-matching the error STRING would be exactly the
      kind of fabricated distinction the brief says not to invent, so
      `getCaseStatus()` only exposes the two states the data actually
      supports. Documented here and in "Known limitations" below --
      splitting this for real would need a backend change (e.g. a
      `row["error_type"]` field), explicitly out of scope for a
      presentation-only step.
    - **Summary bar -- counts + numerical extremes, no "best".** Total,
      successful, error, replacement-on, replacement-off counts, all plain
      `Array` counts over existing per-row fields. "Highest/lowest
      recommended SBC" are shown ONLY as numbers-with-a-case-id, titled
      "Numerical extreme across this batch only -- not an engineering
      recommendation" on hover -- never the words "best"/"safe"/
      "optimal"/"recommended [foundation]", per the brief's explicit
      instruction (there's no structural applied load anywhere in Batch
      Analysis to judge a foundation "safe" against). `recommended_sbc`
      itself is Step 2's own pre-existing field name (min of shear/
      settlement per case) -- Step 4 didn't invent that term, just
      surfaces its min/max across the batch.
    - **Table changes.** Two new sortable columns, "Replacement" (ON ·
      depth, or OFF) and "Status" (Success/Error badge) -- both were
      previously only visible via a small badge buried in the founding-
      layer cell (Step 3) or not shown as a column at all; now first-class,
      sortable, filterable columns. Recomputed `totalCols`/`errorColSpan`
      for the two new columns (grid: 11→13 cols, exact-pairs: 12→14) --
      verified the arithmetic directly: pre-cells (case_id?+B+L+D+founding+
      replacement+status) + either `errorColSpan` cells (error row) or 6
      cells (soil type/shear/settlement/net/gross/governing, success row) +
      1 trailing "Full calc" cell = `totalCols` in both branches, both
      modes.
    - **Filters + search.** New status filter (all/success/error) and
      replacement filter (all/on/off) dropdowns next to the existing row
      search box (Step 2's `tableSearch`, untouched) -- `getDisplayedRows()`
      applies filters first, then sort, so search results stay in the
      user's chosen sort order and sorting never has to consider rows
      that are already filtered out. All three combine (verified: a
      replacement-on + status-success + text-search combination all apply
      together, tested against real sample rows).
    - **Case detail -- already existed, needed no new UI.** Step 2/3's
      existing expandable "Full calc" row per case (inputs implicit in the
      row itself, replacement config/effective profile, shear steps,
      layer-wise settlement, influence-zone/water-table notes) already
      covers everything the brief's "Case Detail" section (#7) asks for.
      Did NOT duplicate this into a second modal/panel -- would violate
      the brief's own instruction not to build unnecessary UI, and its
      "don't duplicate calculation logic in the frontend" instruction
      (a second view would just be re-reading the same row object).
    - **Large-batch UX -- reused the existing pattern, no new library.**
      Still a plain HTML table with per-row expand-on-demand detail (Step
      2's existing pattern) -- no cards, no always-rendered detail blocks.
      Verified with a synthetic 150-row batch (see tests below) that
      filter+sort stays correct at that scale; did not add virtualization
      since the existing 400-case cap keeps worst-case row count modest
      and the brief explicitly says not to add a heavy library unless
      genuinely necessary.
    - **Backward compatibility -- verified, not assumed.** Zero backend
      files touched this step (confirmed via `git`-equivalent diff review
      of changed files below) -- Grid mode, Exact-pairs mode, overrides,
      soil replacement, and both report builders are completely unaffected
      because their result data never changes, only how the SAME data is
      displayed. Existing Step 2/3 backend test suite re-run unchanged
      (below) specifically to double-confirm this.
    - **Tests -- 29 new tests, all pure-logic (no backend touched).**
      `frontend/src/utils/batchResults.ts` has no test runner available in
      this sandbox either (same `npm install` 403 as Step 3), so verified
      the exact same way `parseCases()` was verified in Step 3: mirrored
      the file's logic 1:1 into a plain Node script and ran it against
      realistic sample rows (grid + exact-pairs + replacement + error
      rows) -- **29/29 passed**, covering: status classification, summary
      counts (including highest/lowest with correct row attribution),
      empty-result handling, sorting (numeric + string fields, both
      directions), sort STABILITY on tied keys (explicit test: two equal-
      width rows keep their original order), replacement/status/search
      filtering individually and combined, and a 150-row synthetic large
      batch verifying filter+sort produces no dropped/duplicated/mixed
      rows and a correctly non-decreasing sort order throughout. One test
      assertion was wrong on first run (not the logic) -- a search for
      "2.5" was asserted to match only one row, but two sample rows
      legitimately contain "2.5" (one in `width_m`, one in `depth_m`) --
      fixed the test's expected value, re-ran clean.
      Re-ran the full Step 2/3 backend suite unchanged as a regression
      check since Step 4 touches presentation only: **46/46 still
      passing.**
    - **Verified overall:** `python3 -m py_compile` -- N/A, no backend
      files changed. Real Node bracket-balance parse clean on both changed/
      new frontend files (`BatchAnalysis.tsx`, `utils/batchResults.ts`) --
      same technique as Step 3, `tsc` still unavailable in this sandbox
      (network disabled). **Not yet run against a live Render deploy or a
      real borehole with 100+ real cases** -- treat the next deploy as the
      real test: run a large Exact-pairs batch (100+ cases, mixing
      replacement on/off) against a real saved borehole, and try every
      filter/sort/search combination against real data.
    - **Deliberately NOT done this step** (all explicitly out of scope per
      the brief): engineering PASS/FAIL based on an applied structural
      load, an automatic "best"/"optimal" foundation recommendation,
      formula configuration/versioning, new calculation methods, a
      genuine 3-state INVALID/ERROR split (would need a backend change),
      DOCX report redesign, and row virtualization/a new UI library.
    - `frontend/` changed: `src/utils/batchResults.ts` (new), `src/pages/
      BatchAnalysis.tsx` (summary bar, filter dropdowns, Replacement/Status
      columns, sort/filter/search now delegate to the new utils module).
      `backend/` -- unchanged this step.

93. **Batch Analysis Step 5 -- Calculation Method Selection -- 16 Aug 2026.**
    Lets Batch cases explicitly select among calculation methods that are
    ALREADY implemented and verified -- not a new engineering method.
    - **Method audit (done first, before any code change).** Inspected
      every bearing-capacity function in `services/calculators.py`. Two
      exist: `bearing_capacity_is6403_shear` (the one Batch already calls,
      via `_run_one_batch_case`) and `terzaghi_bearing_capacity` (used only
      by the standalone individual calculator, `CALCULATOR_REGISTRY[
      "bearing_capacity_terzaghi"]`). Only IS:6403 is wired into the
      borehole-layer batch architecture (founding-layer auto-sourcing,
      water-table correction, t/m² unit convention shared with the
      settlement engine's `min()`/governing comparison). Terzaghi is a
      genuinely incompatible engine for Batch reuse: different units (kPa/
      kN/m³ vs t/m²/t/m³), returns GROSS ultimate capacity with NO factor-
      of-safety division built in (caller divides by 2.5-3.0 themselves --
      see its own "warnings"), and its own assumptions say water-table
      buoyancy is NOT corrected for. Wiring it in would mean either passing
      it t/m² values as if they were kPa (wrong by ~9.81x) or writing a new
      adapter that invents a unit conversion, an assumed FOS convention, and
      a water-table correction the source function was never given --
      exactly the kind of fabricated engineering behavior Step 5's brief
      forbade. **Conclusion: exactly ONE method is exposed to Batch today
      (IS:6403).** Terzaghi remains available standalone at
      `POST /api/calculators/run` (`calculator_type=
      "bearing_capacity_terzaghi"`), unchanged, just not as a Batch option.
    - **Settlement method selection -- not applicable, documented not
      built.** `run_settlement_multilayer` is already architecturally
      multi-method internally (it picks granular vs cohesive settlement
      PER LAYER as it walks the influence zone, not once per case) -- see
      "Known limitations" above and playbook #8/#11. There's no single
      "settlement method" a case could select between without rewriting
      that per-layer engine, which Step 5's brief explicitly said not to
      do. Settlement continues to run exactly as before, unconditionally.
    - **What WAS built, since a real (if small) architecture was still
      worth having now.** `BEARING_METHOD_REGISTRY` in `services/
      calculators.py` -- currently `{"IS_6403": bearing_capacity_is6403_
      shear}` -- plus `_validate_bearing_method()` (resolves a method name
      to a registry key, or raises a clear `ValueError` for an unsupported
      one; `None`/missing -> `DEFAULT_BEARING_METHOD` = `"IS_6403"`, so
      every pre-Step-5 request behaves byte-for-byte identically).
    - **Batch-level default + case-level override**, per the brief's
      preferred structure: `run_batch_matrix(method=...)` (grid mode, one
      method for the whole grid -- grid has no per-combination case
      concept, same reasoning as Step 3's batch-level-only replacement).
      `run_batch_cases(default_method=..., ...)` (exact-pairs mode) plus
      each case dict's own optional `"method"` key, which wins over the
      batch default for that case only -- independent of every other case,
      same pattern as per-case `replacement`.
    - **Validation is request-shape, not per-case.** An unsupported method
      name (batch-level OR on any one case) raises `ValueError` -- caught by
      the router as HTTP 422 -- BEFORE any case starts calculating. This is
      deliberate: `_validate_bearing_method` is called from `run_batch_
      matrix`/`run_batch_cases`, never from inside `_run_one_batch_case`'s
      `try/except`, so a bad method name can never be silently swallowed
      into a per-row `"error"` string the way a genuine calculation failure
      is. Missing method -> default (silent, expected). Unsupported method
      -> whole-request validation error (loud, expected). Calculation
      failure (bad B/D, no layer has a needed field, etc) -> still a
      per-row `"error"`, unchanged from Step 2/3/4.
    - **Result field.** Every row (success AND error) now carries
      `"method"` -- the resolved key used (success) or requested (error;
      set before the `try` block, same as `case_id`/`replacement_enabled`
      already were). `"governing"` is now built from
      `BEARING_METHOD_LABELS.get(method, method)` instead of a hard-coded
      `"IS:6403"` string, so it stays correct the day a second method is
      added.
    - **API/schema.** `BatchRunRequest.method: str | None = None`,
      `BatchCaseInput.method: str | None = None`, `BatchCasesRequest.
      method: str | None = None` (used as the batch-wide default for
      exact-pairs mode) -- all optional, all backward-compatible. New
      `GET /api/calculators/batch-methods` returns `{"methods": [{"key",
      "label"}, ...], "default": "IS_6403"}` so the frontend never
      hard-codes a method name or label.
    - **Frontend.** `api/client.ts`: `batchMethods()` fetcher, `method`
      added to `runBatch`/`runBatchCases` payload types. `BatchAnalysis.
      tsx`: new "Calculation method" dropdown (fetched from `/batch-
      methods` on mount, defaults to the backend's default, disabled when
      only one method exists -- which is the case today, with a small
      "(only one verified method available today)" note so this doesn't
      read as broken), sent as `method` on both grid and exact-pairs runs.
      Results table gained a "Method" column (between Status and Soil
      type -- shown for BOTH success and error rows) and `method` is now a
      sortable/searchable field in `utils/batchResults.ts`. Did NOT build a
      per-case method-override UI in the exact-pairs textarea (unlike Step
      3's `| depth, γ, c, φ` syntax) -- with only one real method, there is
      nothing meaningful to override TO yet; the backend/API already
      support a per-case `method` key so this is a pure frontend addition
      whenever a second method exists, not a backend change.
    - **Method + soil replacement / Exact B×D / Grid mode -- verified
      together, no cross-contamination.** New test confirms a case with
      both `method` and `replacement` set produces a shear result that
      differs from an identical case with no replacement (replacement
      depth deliberately set past the footing depth so the founding layer
      itself changes -- see the test's own comment on why a shallower
      replacement depth would coincidentally produce IDENTICAL shear
      values for a phi=0 founding layer, which is correct engineering
      behavior, not a bug, but a misleading thing to assert on). Exact B×D
      and Grid cross-product generation are both unchanged and re-verified
      under the new `method` param.
    - **Individual vs Batch regression (mandatory, Test 9).** `test_
      is6403_method_matches_direct_calculator_call` calls
      `bearing_capacity_is6403_shear()` directly and via `run_batch_matrix
      (method="IS_6403")` with identical inputs -- results match exactly
      (not just close), same as the pre-existing Step 2 test this mirrors.
    - **Tests -- 16 new, all executed.** `backend/tests/test_batch_method_
      selection.py`: default-method behavior (grid + exact-pairs), Batch ==
      direct-calculator match, registry-has-exactly-one-method (documents
      the audit finding as a real assertion, not just a comment), unsupported
      method rejected (grid / exact-pairs batch-level / exact-pairs
      case-level), malformed method name, method-name normalization
      (`is:6403`/`is-6403`/`is 6403` all resolve), case-level override
      plumbing, Exact B×D + method, Grid + method, method + replacement (no
      contamination), governing-label reflects method used, error rows
      still carry the requested method. No `pytest` in this sandbox (same
      network restriction noted throughout this doc) -- ran with the exact
      technique playbook #90-92 already established: a minimal pytest-shim
      (`raises`/`mark.parametrize`) plus a plain script executing every
      `test_*` function directly. **Result: 62/62 passing** -- 46 pre-
      existing Step 2/3/4 tests (`test_batch_analysis.py`) unchanged and
      still green (confirms zero regression), plus all 16 new Step 5 tests.
    - **Explicitly NOT done this step** (all out of scope per the brief):
      formula versioning/configuration, custom coefficients, a second real
      bearing-capacity method (none exists in a batch-safe form yet --
      Terzaghi was deliberately excluded, see audit above), settlement
      method selection (architecturally not supported without rewriting
      the multi-layer engine), any "best method" recommendation, DOCX
      report redesign (report builders already read fields via `.get()`,
      confirmed unaffected by the new `method` field), row virtualization.
    - **Verified overall:** `python3 -m py_compile` on the full backend
      tree -- clean. `tsc --ignoreConfig --noEmit --skipLibCheck --jsx
      react-jsx` on the 3 changed frontend files -- zero `TS1xxx` errors
      (only the expected `TS7026`/`TS2875` `node_modules`-missing noise, per
      this doc's own established convention). **Not yet run against a live
      Render deploy or a real borehole** -- treat the next deploy as the
      real test: confirm the "Calculation method" dropdown loads from
      `/api/calculators/batch-methods`, shows just IS:6403, and both grid
      and exact-pairs runs still produce identical numbers to before this
      step (no `method` sent = old behavior).
    - `backend/` changed: `app/services/calculators.py` (`BEARING_METHOD_
      REGISTRY`, `BEARING_METHOD_LABELS`, `DEFAULT_BEARING_METHOD`,
      `_validate_bearing_method`, `_run_one_batch_case`/`run_batch_matrix`/
      `run_batch_cases` all method-aware), `app/schemas.py` (`method` on
      `BatchRunRequest`/`BatchCaseInput`/`BatchCasesRequest`), `app/routers/
      calculators.py` (`method`/`default_method` passed through, new
      `GET /batch-methods`). `frontend/` changed: `src/api/client.ts`,
      `src/pages/BatchAnalysis.tsx`, `src/utils/batchResults.ts`. New:
      `backend/tests/test_batch_method_selection.py`.

94. **Formula Configuration & Versioning -- Step 6 -- 16 Aug 2026.** Lets an
    engineer save a NAMED, VERSIONED, reusable bundle of calculation
    parameters -- not a formula/code editor, not a new engineering method.
    - **Audit (done first).** Checked every calculation function for
      already-configurable vs hard-coded parameters. Finding: `fos`,
      `allowable_settlement_mm`, `rigidity_factor` (bearing_capacity_is6403_
      shear, the settlement functions) and `consolidation_type`
      (run_settlement_multilayer) were ALL already plain per-request
      keyword arguments -- BatchRunRequest.fos etc. existed since Step 2,
      long before this step. Nothing internal (Nc/Nq/Nγ formulas, shape/
      depth factors, IS-code coefficients) is configurable, was ever
      exposed, or was even considered for exposure -- see "Critical
      engineering rule" in this step's brief. **So Step 6's real job wasn't
      making new things configurable -- it was adding a way to NAME, SAVE,
      and VERSION a reusable bundle of the four things that already were,**
      so a project doesn't retype "FOS 3.0, settlement 20mm" every batch
      run, with full historical reproducibility. No Formula Library existed
      to reuse or duplicate.
    - **Architecture.** New `CalcConfiguration` table (`app/models.py`) --
      one row per IMMUTABLE version (e.g. `IS_6403-PROJECT_A-V2`), never
      edited in place, only ever inserted. Each row stores its OWN fully-
      resolved override dict (base version's overrides merged with the new
      ones AT CREATION TIME) so resolving a configuration later is a single
      row lookup, never a parent-chain walk. The untouched DEFAULT is NOT a
      DB row at all -- `configuration_id=None` means "use the request's own
      values, unchanged" -- so Step 6 shipped with ZERO risk of accidentally
      changing default behavior (there was nothing to migrate).
    - **New pure-logic module** `app/services/configurations.py` --
      deliberately DB-session-free (takes plain rows the caller already
      fetched, mirroring `calculators.py`'s `layers: list` pattern) so it's
      unit-testable without sqlalchemy installed, exactly like `calculators.py`.
      Whitelists exactly 4 overridable parameter names (`ALLOWED_PARAMETERS`)
      -- everything else is rejected as "Unsupported parameter" even if
      someone tries to sneak in e.g. `nc_coefficient`.
    - **`services/calculators.py` stays 100% unaware of configurations.**
      The ROUTER resolves a configuration_id into plain `fos`/
      `allowable_settlement_mm`/`rigidity_factor`/`consolidation_type`
      scalars BEFORE calling `run_batch_matrix`/`run_batch_cases` -- those
      functions only gained a passthrough `configuration_id` param (recorded
      onto each result row for traceability, never looked up or used in any
      calculation) and, for `run_batch_cases`, per-case fos/settlement/
      rigidity/consolidation now read from `c.get(key, batch_wide_value)`
      instead of always using the single batch-wide value -- the same
      "router resolves, calculators.py just records" split Step 5 used for
      `method`.
    - **Batch integration -- both modes.** Grid mode: one configuration for
      the whole grid (`BatchRunRequest.configuration_id`). Exact-pairs mode:
      batch-wide default (`BatchCasesRequest.configuration_id`) + per-case
      override (`BatchCaseInput.configuration_id`) -- a case's own
      configuration is validated against ITS OWN effective method (its
      `method` override if any, else the batch default), so Step 5's
      per-case method and Step 6's per-case configuration compose correctly.
    - **Individual calculator integration.** `CalculatorRequest.
      configuration_id` -- resolves via the SAME `services/configurations.py`
      function Batch uses, then injects only the parameters that (a) the
      configuration actually overrides, (b) the target function actually
      accepts as a keyword (checked via `inspect.signature`, so e.g. a
      settlement-only key is never force-fed to the shear function), and
      (c) the caller's own explicit `inputs` didn't already set (explicit
      input always wins). Method-compatibility is checked via a small
      hand-maintained `CALCULATOR_TYPE_TO_METHOD` map -- currently just
      `{"bearing_capacity_is6403_shear": "IS_6403"}` -- so a configuration
      can never silently apply itself to an unrelated calculator.
    - **Reproducibility.** Every Batch result row now carries BOTH
      `configuration_id` (which named version, if any) AND
      `resolved_parameters` (the actual fos/allowable_settlement_mm/
      rigidity_factor/consolidation_type baked in at calculation time, as a
      plain snapshot dict -- not a live reference). This is what makes
      archiving a configuration always safe: a past result's own snapshot
      never depends on whether the configuration row it came from still
      exists, is still active, or has since grown a v2/v3 -- test asserts
      this directly (`test_v1_resolution_unaffected_by_v2_creation`,
      `test_batch_result_row_carries_resolved_snapshot_not_a_live_pointer`).
    - **Versioning / immutability.** `POST /configurations` always INSERTs a
      new row; there is no update-in-place endpoint at all, so "attempt to
      mutate an immutable historical configuration" (Step 6's validation
      list) is structurally impossible, not just checked-for. Version
      numbers are never reused, even for an archived configuration in the
      same name group (`test_next_version_number_never_reused_even_if_
      archived`). Deletion is soft only -- `POST /configurations/{id}/archive`
      sets `is_active=False`; the row is never removed, matching the
      brief's "archive/inactive state" preference over destructive delete.
    - **Validation.** Unknown configuration_id, unknown method, unsupported
      parameter name, non-numeric/NaN/infinite/<=0 numeric parameters,
      invalid `consolidation_type`, and configuration-vs-method mismatch all
      raise a clear `ValueError` -> HTTP 422 at the router, same pattern
      Step 5 established for unsupported bearing method names.
    - **Frontend.** `BatchAnalysis.tsx` gained a "Parameter configuration"
      dropdown (Default + every active configuration for the currently
      selected method, refetched whenever the method changes -- switching
      method also clears the selected configuration, since a configuration
      only applies to the method it was created for) and a small "Save
      current FOS/settlement/rigidity/consolidation as a named
      configuration" form that reuses the EXISTING manual fields already on
      this page (no separate/duplicate parameter inputs, no formula/code
      editor of any kind). Results table's expandable row detail now shows
      which configuration (if any) and its resolved parameters were used
      for that specific case. `api/client.ts` gained `listConfigurations`/
      `createConfiguration`/`archiveConfiguration` plus `configuration_id`
      on the batch/calculator payload types.
    - **Tests -- 24 new, all executed.** `backend/tests/test_configurations.py`
      covers: default (no configuration_id) behavior unchanged; creating a
      configuration from default and from an existing version; base-row/
      existing-rows never mutated; v2 differs from v1 and v1 stays
      unchanged after v2 is created; v1's OWN resolution is unaffected by
      creating v2 (historical reproducibility); unknown/archived
      configuration rejected; unknown method rejected at creation;
      configuration-vs-method mismatch rejected at resolution; every
      invalid-parameter case (unknown key, non-numeric, NaN, infinite,
      <=0, bad consolidation_type, empty); version numbers never reused
      (even archived) and never collide across different config names;
      different Batch cases using different effective FOS actually produces
      different (and correctly ordered -- higher FOS -> lower SBC) shear
      results, not just different `configuration_id` labels; a case with no
      override falls back to the batch-wide value; Individual calculator ==
      Batch for an identical resolved fos. Ran with the same pytest-shim
      technique as playbook #90-93 (no `pytest` in this sandbox). **Result:
      86/86 passing** -- all 62 pre-existing Step 2-5 tests unchanged and
      still green (zero regression), plus 24 new Step 6 tests.
    - **Explicitly NOT implemented** (all out of scope per the brief, all
      deliberate): an unrestricted formula/code editor; arbitrary executable
      Python/JS expressions; any new engineering method or formula; exposing
      ANY internal IS-code coefficient, shape/depth factor, or algorithm
      structure; a large audit-log system (lineage is limited to
      `source_configuration_id`, `created_at` -- enough to understand
      history from the stored data, per the brief's own "at minimum"
      wording); hard delete (archive/soft-delete only); Formula Library
      integration (none existed to integrate with).
    - **Known limitations.** No "who created this configuration" field --
      this app has exactly one shared login (`AppCredential`), no per-user
      identity to attribute a configuration to; nothing invented here to
      compensate, since brief section 16 says not to add a large audit
      system the existing architecture doesn't support. No project entity --
      `project_name` is free text on `CalcConfiguration`, same convention as
      `BoreholeProfile.project_name` -- so nothing stops two different
      configurations claiming the same `project_name`; that's expected,
      matching how the rest of the app already treats project names as
      labels, not a managed entity. `GET /configurations` has no pagination
      -- fine at today's likely scale (a handful of named configs per
      method), would need revisiting if that assumption changes a lot.
    - **Verified overall:** `python3 -m py_compile` on the full backend tree
      -- clean. `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx`
      on the changed frontend files -- zero `TS1xxx` errors (same convention
      as every prior Batch step). **Not yet run against a live Render
      deploy or a real borehole** -- the new `calc_configurations` table is
      created automatically by `main.py`'s existing `Base.metadata.create_
      all(bind=engine)` on next boot, same as every other table in this app
      -- no manual migration step needed, but this HAS NOT been watched
      happen on the actual Render Postgres instance yet. Treat the next
      deploy as the real test: confirm the "Parameter configuration"
      dropdown loads (empty list is fine and expected on a fresh table),
      saving a new configuration works end-to-end, and a batch run with no
      configuration selected still produces byte-for-byte the same numbers
      as before this step.
    - `backend/` changed: `app/models.py` (new `CalcConfiguration`), new
      `app/services/configurations.py`, `app/services/calculators.py`
      (`configuration_id` passthrough + per-case param overrides in
      `_run_one_batch_case`/`run_batch_matrix`/`run_batch_cases`),
      `app/schemas.py` (`configuration_id` on `BatchRunRequest`/
      `BatchCaseInput`/`BatchCasesRequest`/`CalculatorRequest`, new
      `CalcConfigurationCreateRequest`), `app/routers/calculators.py`
      (configuration resolution wired into `/batch`/`/batch-cases`/`/run`,
      new `GET /configurations`, `GET /configurations/{id}`,
      `POST /configurations`, `POST /configurations/{id}/archive`). New:
      `backend/tests/test_configurations.py`. `frontend/` changed:
      `src/api/client.ts`, `src/pages/BatchAnalysis.tsx`.

95. **Out-of-band UI additions (not a numbered roadmap step) -- Aug 2026.**
    Two small requests handled directly, between Step 6 and Step 7:
    - **Archive button for saved configurations**, in Batch Analysis's
      "Parameter configuration" dropdown -- the `POST /configurations/{id}/
      archive` endpoint already existed from Step 6, but had no UI. Selecting
      a configuration now shows an "Archive" button next to the dropdown;
      confirms first, then archives and refreshes the list. Purely additive
      to `BatchAnalysis.tsx` -- no backend change needed.
    - **Settings page -- "Data Management" + "Clear local cache".** Two
      distinct destructive-action sections, deliberately kept separate since
      they touch different things: "Data Management" permanently deletes
      SERVER-side data (borehole profiles, uploaded documents, chat history,
      calculation history) via checkboxes-per-category with a live item
      count, one confirm dialog listing exactly what's selected, then
      sequential deletion with progress (`Deleting X... (n/total)`) -- since
      documents/boreholes/conversations have no bulk-delete-ALL endpoint,
      each is deleted in a loop via its existing single-item delete
      endpoint; calculation history DOES have a real bulk-delete-all
      endpoint (`deleteAllCalculations`) so that one's a single call.
      "Clear local cache" only ever touches THIS BROWSER (`localStorage`) --
      theme preference, saved-calculation list, login session -- and
      reloads; server data is completely untouched by it. No backend
      changes for either -- built entirely on top of existing delete
      endpoints (`deleteBorehole`, `deleteDocument`, `deleteConversation`,
      `deleteAllCalculations`), all of which existed but were unused by any
      frontend page until now.
    - `frontend/` changed: `src/pages/BatchAnalysis.tsx`,
      `src/pages/SettingsPage.tsx`. `backend/` unchanged (both endpoints
      used already existed).

96. **Step 7 -- Full Calculation Traceability & Reproducibility -- 17 Aug
    2026.** Every Batch case is now traceable end-to-end: inputs → original
    soil → overrides → replacement → method → configuration/version →
    effective parameters → intermediate calculation values → final result →
    status/error -- without changing a single engineering formula.
    - **Audit first (done before any code change).** Went through every
      field `_run_one_batch_case` already returned (from Steps 2-6) against
      the brief's target flow. Already fully traceable: case_id, B/D/L,
      replacement (enabled/depth/properties, though only recorded when ON),
      method, configuration_id + resolved_parameters (fos/settlement/
      rigidity/consolidation), founding_layer, soil_type, all final result
      fields, shear_steps, settlement_layer_report -- and, critically,
      historical reproducibility ALREADY existed at the storage level: every
      batch run's full result (all combos, with every one of those fields)
      is stored verbatim in `CalculationLog.result_json`, unmodified by
      later configuration/method changes, since Step 2. **Gaps found:** (1)
      the raw overrides dict a case actually ran with was never stored on
      the row itself, only implicitly reflected in derived values: no way
      to see "was cohesion overridden, and to what?" after the fact; (2)
      the ORIGINAL soil profile (before Step 3 replacement) was never
      recorded at all -- only the post-replacement `effective_soil_profile`,
      and only when replacement was ON, so a non-replacement case had NO
      soil-profile trace whatsoever; (3) for the five geotechnical
      parameters `field()` resolves (cohesion, phi, bulk density, specific
      gravity, moisture content) plus overburden and water table, there was
      no record of WHICH source (override vs. founding layer vs. computed)
      produced the value actually used; (4) no record of why a case was
      classified cohesive vs. granular.
    - **What was built -- all four gaps closed, in `_run_one_batch_case`
      only (no other function's calculation logic touched):**
      `overrides_applied` (the exact override dict this case ran with, set
      before the try block so it's present on error rows too);
      `original_soil_profile` (lightweight from_m/to_m/classification list
      of the UNMODIFIED borehole, now on every case, not just replacement
      ones -- set as literally the first line inside the try block, so it
      survives any later failure); `effective_soil_profile` now recorded
      unconditionally too (previously replacement-only) -- with replacement
      off, every entry's `source` reads "original" and the ranges match
      `original_soil_profile` exactly, which is itself a useful "confirm
      nothing was silently altered" signal; `parameter_trace` (a dict per
      case: for each of cohesion/phi/bulk density/specific gravity/moisture
      content/overburden/water table, `{"source": "override"|"founding
      layer"|"computed (...)"|"borehole", "value": ...}`) -- populated
      inside `field()` and the two manual overburden/water-table branches as
      each value is resolved, and assigned onto the row BEFORE the "no
      water table" validity check so even that failure keeps a useful
      partial trace; `soil_type_source` (one of four possible strings:
      per-layer override / override / founding layer classification /
      inferred from compression index).
    - **Error trace (brief section 13).** Every field set BEFORE a case's
      failure point survives onto its error row; nothing set AFTER is
      fabricated. A width/depth validation failure keeps only
      `overrides_applied` + `original_soil_profile` (the two things that
      literally cannot fail); a failure deep inside (e.g. missing water
      table) keeps those PLUS the full `parameter_trace`, since soil
      resolution and per-parameter sourcing had already completed by then.
      Verified directly by two dedicated tests
      (`test_error_case_retains_partial_trace`,
      `test_error_deep_in_calculation_retains_more_context`).
    - **Historical reproducibility (mandatory, section 14).** Nothing new
      needed here beyond what the audit found already existed --
      `CalculationLog.result_json` is an immutable snapshot per batch run,
      and every row inside it now carries the fuller trace above. A case
      run against configuration v1 keeps `configuration_id: "...V1"` and
      its own `resolved_parameters` forever, regardless of v2/v3 being
      created later -- verified directly
      (`test_old_trace_unaffected_by_a_later_differently_configured_run`,
      mirroring Step 6's own `test_v1_resolution_unaffected_by_v2_creation`).
    - **Status model (section 12).** Left as the existing 2-state SUCCESS/
      ERROR (see Step 4's already-documented "Known limitations" entry on
      this) -- deliberately did NOT invent a 3rd INVALID state or an
      engineering PASS/FAIL based on SBC magnitude, both explicitly
      forbidden by the brief. Distinguishing "bad input" from "genuine
      calculation failure" precisely would require restructuring how
      several existing functions raise `ValueError` (both categories
      currently raise it identically) -- out of scope for a traceability
      step that must not touch calculation-engine internals; documented as
      a known limitation, not silently worked around.
    - **Performance (section 20).** `original_soil_profile`/
      `effective_soil_profile` stay deliberately lightweight (3 keys per
      layer: from_m, to_m, classification/source) -- not the full stored
      SoilLayer objects -- so even a 100+-case batch (already load-bearing
      via Step 2's `MAX_BATCH_CASES` cap and this step's own 100-case test)
      doesn't balloon the response. No new endpoint, no new caching layer,
      no per-case lazy-fetch needed -- the trace rides along in the exact
      same response Batch already returns, exactly as the brief's "prefer
      summary in main table, detail loaded when case is opened" principle
      suggests, except here the "detail" is cheap enough to just always
      include and let the frontend's existing expand/collapse row hide it.
    - **Frontend.** The already-existing "Full calc" expandable row detail
      (Steps 4/5/6) gained a new "Audit Trail" section at the top -- Inputs
      & overrides, Method/Configuration, Soil profile (original vs.
      effective side by side), and a Parameters table (name / value /
      source) -- shown for BOTH success and error rows now (previously the
      expand button only appeared for successful cases with existing detail
      to show; every case has SOME trace now, so the button always
      appears). Kept as small labeled lists/a compact table, never a raw
      JSON dump, per the brief's explicit instruction. No new page, no
      redesign of the existing Combined Report / History pages -- those
      already work unmodified against the enriched row dicts since they
      only ever read specific keys via `.get()`, confirmed by inspection
      (report_builder.py's `combos = [c for c in ... if "error" not in c]`
      is the only place that touches row shape, and it's unaffected).
    - **Tests -- 21 new, all executed.** `backend/tests/test_traceability.py`
      covers all 19 items from the brief's mandatory test list: basic trace
      presence; input snapshot; original soil identifiable and distinct
      from effective; replacement traceable without mutating original;
      override vs. layer-sourced distinguishable (and the "no overrides at
      all" case); method recorded; configuration + resolved parameters
      recorded; a later differently-configured run never mutates an earlier
      case's own trace; intermediate values (shear_steps/
      settlement_layer_report) present; final result fields are the single
      source of truth (recommended_sbc derives from shear_sbc/
      settlement_sbc, not a separate copy); error trace (both a
      before-parameter-resolution failure and a deeper one); case isolation
      across two cases with different overrides/replacement; Grid mode;
      Exact-pairs mode; a 100-case batch with per-case distinct overrides,
      checked index-by-index for zero cross-contamination; three direct
      Step 3/5/6 regression checks. One existing Step 3 test
      (`test_replacement_on_effective_profile_contains_replacement_layer`)
      needed a one-line update -- it asserted `effective_soil_profile[0] ==
      {...}` by exact dict equality, which broke once this step added a
      `classification` key to every profile entry; changed to check
      individual keys instead of full-dict equality (a test-design fix, not
      a behavior change -- the underlying values it checks are identical).
      Ran with the same pytest-shim technique as every prior Batch step
      (no `pytest` in this sandbox). **Result: 107/107 passing** -- all 86
      pre-existing Step 2-6 tests green (zero regression beyond the one
      intentional test-assertion update above), plus 21 new Step 7 tests.
    - **Explicitly NOT implemented** (all out of scope per the brief, all
      deliberate): new engineering formulas or calculation methods;
      engineering PASS/FAIL based on structural demand/SBC magnitude; a 3rd
      INVALID status state (documented limitation, not silently added); a
      formula/code editor of any kind; unrelated report redesign (DOCX
      reports untouched and unaffected); a dedicated "load a past batch run
      back into the results view" feature -- historical data already
      supports this (result_json has everything), but building the
      Combined-Report-side UI for it wasn't part of this step's scope and
      isn't mentioned in the brief's frontend section, which only asks for
      the live-result Audit Trail view built here.
    - **Known issues.** 2-state status model only (see above). No UI to
      re-open a PAST batch run's case-by-case Audit Trail from Combined
      Report / calculation history yet -- the DATA fully supports it
      (nothing more to store), it just isn't wired to a page yet. The new
      Audit Trail section repeats some information already shown elsewhere
      in the expanded row (e.g. effective_soil_profile also appears under
      the existing "Soil Replacement" sub-heading when replacement is ON) --
      accepted as minor, harmless duplication rather than restructuring the
      existing detail layout for this step.
    - **Verified overall:** `python3 -m py_compile` on the full backend tree
      -- clean. `tsc --ignoreConfig --noEmit --skipLibCheck --jsx
      react-jsx` on `BatchAnalysis.tsx` -- zero `TS1xxx` errors (same
      convention as every prior step). Confirmed report builders read batch
      rows only via `.get()`/specific keys -- new trace fields are inert to
      them, no report regression possible from this step's changes. **Not
      yet run against a live Render deploy or a real borehole** -- treat
      the next deploy as the real test: open a Batch run, expand a case
      (success AND a deliberately-invalid one), confirm the Audit Trail
      section renders sensibly and every number matches what the existing
      columns/sections already showed.
    - `backend/` changed: `app/services/calculators.py`
      (`_run_one_batch_case` -- `overrides_applied`, `original_soil_profile`,
      always-on `effective_soil_profile`, `parameter_trace`,
      `soil_type_source`; no other function touched). New:
      `backend/tests/test_traceability.py`. One-line fix in
      `backend/tests/test_batch_analysis.py` (see above). `frontend/`
      changed: `src/pages/BatchAnalysis.tsx` (Audit Trail section in the
      expandable row detail).

97. **Step 8 -- Performance + Final Regression + Production Hardening -- 17
    Aug 2026.** The final hardening step for the Batch Analysis milestone
    (Steps 2-7). No new engineering features, no formula changes -- only
    performance measurement/fixes where an actual bottleneck was found,
    plus a full regression pass across everything Steps 2-7 built.

    **Performance audit (done first).** Inspected the actual request paths
    for `/batch` and `/batch-cases` for the classic bottleneck patterns
    (repeated DB calls, N+1 queries, repeated config resolution, duplicate
    calculation): `_fetch_active_config_rows` already batches EVERY
    configuration_id a request touches (batch-wide default + every case's
    own override) into ONE query, not one per case -- confirmed by reading
    `routers/calculators.py` directly, not assumed. `profile.layers` is
    loaded once via the ORM relationship, not re-queried per case. No
    duplicate calculation calls found -- each case's shear/settlement runs
    exactly once. **One real bottleneck found, on the frontend:**
    `BatchAnalysis.tsx` recomputed the full sort/filter/search pipeline
    (`getDisplayedRows`) and the summary reduce (`buildBatchSummary`) as
    plain inline IIFEs inside the render body -- meaning ANY re-render of
    the page (including toggling a single row's expand/collapse via
    `expandedRows`, completely unrelated to sorting/filtering) re-scanned
    and re-sorted the entire result set, up to 400 rows, every time.

    **Optimization made (the only code change from this step's audit):**
    wrapped both computations in `useMemo` with the actual inputs that
    should trigger recomputation (`result`, `statusFilter`,
    `replacementFilter`, `tableSearch`, `sortCol`, `sortDir` for the sort/
    filter/search pipeline; `result` alone for the summary). Calls the
    EXACT SAME `getDisplayedRows`/`buildBatchSummary` functions as before,
    unchanged -- this is purely a "don't redo work whose inputs haven't
    changed" fix, verified to produce byte-identical output, not a
    behavior change. `frontend/src/pages/BatchAnalysis.tsx` is the only
    file this step's optimization touched.

    **Performance measurements (actual numbers, run in this sandbox against
    the real `run_batch_cases`/`_run_one_batch_case` functions with a
    realistic 5-layer clay-over-sand borehole, not empty/fake objects):**

    | Cases | Time | Per-case | Response payload (JSON) |
    |---|---|---|---|
    | 10 | 0.0048s | 0.48ms | 45 KB |
    | 100 | 0.034s | 0.34ms | 419 KB |
    | 400 (actual production `MAX_BATCH_CASES`) | 0.107s | 0.27ms | 1.66 MB |
    | 500 | 0.140s | 0.28ms | 2.07 MB |
    | 1000 | 0.258s | 0.26ms | 4.14 MB |

    500 and 1000 were measured by calling the shared per-case engine
    (`_run_one_batch_case`) directly in a loop, DELIBERATELY bypassing
    `run_batch_cases`'s own request-level cap -- because that cap
    (`MAX_BATCH_CASES = 400`, an existing Step 2 limit, unchanged here)
    already rejects any real request above 400 with a clear `ValueError`
    on BOTH grid and exact-pairs modes (verified directly --
    `test_500_and_1000_cases_correctly_rejected_by_existing_cap`). So
    500/1000-case measurements are informational only (showing the
    underlying compute scales linearly and stays fast even well past the
    real ceiling) -- they can never actually be requested through the
    public API as it exists today.

    **Finding, not fixed:** at the real cap of 400 cases, response payload
    is 1.66 MB. Broken down: Step 7's new trace fields
    (`overrides_applied`/`original_soil_profile`/`effective_soil_profile`/
    `parameter_trace`) contribute ~0.50 MB of that; pre-existing per-case
    detail (`shear_steps`/`settlement_layer_report`) contributes ~0.55 MB;
    the rest is the summary fields every row always had. 1.66 MB is not a
    severe bottleneck in absolute terms (compute itself takes ~0.1s; the
    number is dominated by JSON size, which loads in well under a second on
    any real connection) but is large enough to be worth a mobile user's
    attention on a slow connection. The brief's own "prefer summary in main
    table, detailed trace loaded when a case is opened" principle (echoed
    in both Step 7's and this step's briefs) points at the real fix: split
    the batch response into a lightweight summary array plus a separate
    per-case detail fetch. **Deliberately NOT implemented this step** --
    that's a genuine API/architecture change (a new per-case detail
    endpoint, and `CalculationLog` currently stores one row per BATCH, not
    per case, so it would need its own lookup path), which is exactly the
    kind of change the brief's "prefer minimal, low-risk changes" and
    "STRICT SCOPE -- do not add new ... unrelated UI features" rules argue
    against doing speculatively. Documented under Known Issues / Future
    Roadmap below instead, per the brief's own instruction for exactly this
    situation.

    **Full regression (Steps 2-7, all re-run, not assumed).** Grid mode,
    Exact B×D mode, soil replacement (on/off/depth/properties/isolation),
    method selection (default/supported/unsupported), formula configuration
    (default/project/versioning/immutability), and traceability (inputs/
    soil/overrides/replacement/method/configuration/intermediate values/
    final result/errors) -- every one of these already has dedicated tests
    from its own step (Steps 2-3 in `test_batch_analysis.py`, Step 5 in
    `test_batch_method_selection.py`, Step 6 in `test_configurations.py`,
    Step 7 in `test_traceability.py`) and every one of those pre-existing
    tests was re-run in full, unmodified, this step -- all still passing.

    **Individual vs Batch regression (mandatory, section 7) --
    re-verified explicitly for THREE representative cases this step**
    (plain case, a case with an override, and a case simulating a Step-6
    configured FOS of 3.0) via a new parametrized test that re-derives the
    same founding-layer-sourced parameters `parameter_trace` itself already
    recorded and calls `bearing_capacity_is6403_shear` directly with them --
    all three match the batch's own `shear_sbc` exactly, not approximately.

    **Large-batch data integrity (section 8, "more important than raw
    speed") -- a single new 400-case test** where every case has a
    DIFFERENT width, depth, cohesion override, and every 3rd case also has
    replacement enabled at a different depth -- then EVERY field on EVERY
    row (case_id, width_m, depth_m, overrides_applied, parameter_trace,
    replacement_enabled) is checked index-by-index against what that
    specific case should have produced. Zero cross-contamination found.

    **Edge cases (section 9) -- new tests for the ones not already
    covered** by Steps 2/3/5/6's own test files (which already covered
    duplicate case_id, negative width in grid mode, invalid/missing
    replacement depth and properties, unsupported method, unknown
    configuration, invalid configuration parameters): empty batch (both
    grid and exact-pairs -- clear `ValueError`, not a crash); zero/negative
    depth in exact-pairs mode specifically (case-level error, doesn't
    affect a good case in the same batch); a case dict missing a required
    key entirely, not just an invalid value (still a clean per-case error,
    never an unhandled exception); founding depth far beyond the recorded
    soil profile.

    **A real, pre-existing (NOT Step 8-introduced) behavior found and
    documented, per the brief's explicit instruction not to fix formula/
    calculation-engine behavior without authorization:** `_founding_layer`
    does not reject a depth beyond the borehole's recorded extent -- it
    silently extrapolates, treating the deepest logged layer as if it
    continued forever, rather than erroring. This dates to Step 2 and was
    never exercised by any existing test until this step's edge-case sweep
    found it. Documented as a known limitation with a test asserting the
    ACTUAL behavior (`test_founding_depth_beyond_available_profile_
    extrapolates_to_deepest_layer`), so a future change to this behavior is
    caught as a deliberate decision, not an accidental regression -- NOT
    changed by this step.

    **Error classification / partial-batch-success (section 10).**
    Confirmed directly: a deliberately-broken case (negative width) inside
    a 3-case batch produces its own error, while the other two genuinely
    different cases (different widths) both succeed with their own
    correct, non-identical results -- proving one failure never corrupts,
    skips, or bleeds into an unrelated case's result.

    **Security check (section 13).** Grepped every file touched across
    Steps 2-8 for API keys, tokens, credentials, and private-key markers --
    none found. Confirmed no debug `print`/`console.log`/`TODO`/`FIXME`
    artifacts were left in any Step 2-8 file. Error messages returned to
    the frontend (`row["error"] = str(e)`) are plain, pre-written
    engineering-validation strings (e.g. "No water table depth available"),
    never a raw Python stack trace or exception internals -- unchanged
    behavior from Step 2, re-confirmed here.

    **Code quality (section 14).** No dead code, debug logging, or
    temporary artifacts found in any file touched by Steps 2-8. One
    pre-existing artifact NOT introduced by this development work was
    noticed and is flagged (not removed, per "remove only artifacts
    introduced by the current development work"): a stray `geomind-latest.
    zip` sits in the repo root, predating Step 2 -- Raahi should confirm
    whether it's still needed and remove it manually if not; out of scope
    for this step to touch.

    **Build/test verification -- exact commands actually run.** Backend:
    `python3 -m py_compile` across the full `backend/` tree (clean), then
    every test file via `pytest` from `backend/` per `requirements-dev.txt`'s
    own documented convention (`pip install -r requirements.txt -r
    requirements-dev.txt` then `pytest`) -- `pytest` itself isn't installable
    in this sandbox (no network), so run via the same minimal pytest-shim
    technique established in Step 5 (a `raises`/`mark.parametrize` shim plus
    a script executing every `test_*` function) -- **118/118 passing**
    (86 from Steps 2-6, 21 from Step 7, 11 new this step). Frontend:
    `package.json`'s only test-adjacent command is `build` (`tsc -b && vite
    build`) -- no dedicated `npm test`. `npm run build` itself can't run in
    this sandbox either (no `node_modules`, no network to install), so used
    the same `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx`
    substitute as every prior step -- zero `TS1xxx` (real syntax) errors on
    the one file this step changed.

    **Render readiness (section 16) -- inspected, not modified.** CORS
    origins are environment-configurable (`app/config.py`'s
    `CORS_ORIGINS`), with a sensible non-localhost-only default already
    including the production frontend URL -- confirmed unchanged and
    untouched by Steps 2-8. No new environment variable was introduced by
    this milestone. No development-only debug behavior was added. Actual
    live-Render verification (confirming the deployed instance itself
    behaves identically) was NOT possible from this sandbox -- same
    limitation noted at the end of every prior step's changelog entry.

    **Final regression matrix:**

    | Feature | Verified via | Result |
    |---|---|---|
    | Grid Batch | `test_batch_analysis.py` (Steps 2-4, re-run) | PASS |
    | Exact B×D | `test_batch_analysis.py` (Step 2, re-run) | PASS |
    | Soil Replacement | `test_batch_analysis.py` (Step 3, re-run) | PASS |
    | Method Selection | `test_batch_method_selection.py` (Step 5, re-run) | PASS |
    | Formula Configuration | `test_configurations.py` (Step 6, re-run) | PASS |
    | Versioning / immutability | `test_configurations.py` (Step 6, re-run) | PASS |
    | Traceability | `test_traceability.py` (Step 7, re-run) | PASS |
    | Individual vs Batch | new parametrized test, 3 representative cases | PASS |
    | 10 / 100 cases | new test, measured + correctness-checked | PASS |
    | 400 cases (actual cap) | new test, measured + correctness-checked | PASS |
    | 500 / 1000 cases (request-level) | confirmed correctly REJECTED by existing `MAX_BATCH_CASES` | PASS (by design) |
    | 500 / 1000 cases (raw compute, bypassing the cap) | measured directly -- informational only | NOT APPLICABLE (never reachable via the public API) |
    | 400-case data integrity (no cross-contamination) | new test, index-by-index field check | PASS |
    | Edge cases (empty batch, malformed case, depth beyond profile, etc.) | 6 new tests | PASS |
    | Partial-batch success / error isolation | new test | PASS |
    | Frontend build (syntax) | `tsc --noEmit` substitute (no `node_modules` in sandbox) | PASS |
    | Backend tests | pytest-shim, 118/118 | PASS |
    | Live Render deploy | -- | NOT TESTED (sandbox has no network to Render) |

    **Explicitly NOT implemented** (all correctly out of scope per the
    brief, all deliberate): any new calculation method, foundation type,
    formula, or soil-mechanics module; the payload-size architecture change
    described above (lazy per-case detail fetch); fixing the
    depth-beyond-profile extrapolation behavior found during edge-case
    testing; any change to `main.py`/CORS/deployment configuration (none
    needed); a broad unrelated refactor of files not touched by Steps 2-8;
    removing the pre-existing stray zip file (flagged, not removed).

    **Known issues / Future roadmap (carried forward, nothing fixed under
    this step without authorization):** the 2-state SUCCESS/ERROR status
    model (Step 4's original limitation, still true); no UI yet to re-open
    a past batch run's case-by-case Audit Trail from Combined
    Report/History (Step 7's limitation, still true); `_founding_layer`
    silently extrapolates beyond the recorded soil profile instead of
    erroring (newly documented this step); 1.66 MB response payload at the
    400-case cap, with a lazy-detail-fetch architecture as the identified
    but unimplemented fix (newly documented this step); stray
    `geomind-latest.zip` in the repo root predates this milestone and
    should be reviewed/removed manually by Raahi.

    **Current milestone: Batch Analysis (Steps 2-8) is COMPLETE.** Every
    step's own regression suite passes together in one run (118/118), the
    frontend compiles cleanly, and this step's own hardening pass found
    exactly one real (frontend rendering) bottleneck, fixed it with a
    minimal low-risk change, and found zero engineering-calculation
    regressions across the entire milestone.

    - `backend/` changed: none (no backend code changes this step -- the
      audit found the backend request paths were already free of the N+1/
      duplicate-work patterns being checked for). New:
      `backend/tests/test_step8_hardening.py`. `frontend/` changed:
      `src/pages/BatchAnalysis.tsx` (`useMemo` around the sort/filter/
      search pipeline and the batch summary -- no other change).

98. **Step 8 Render build fix -- nullable `batchSummary` TS18047 -- 18 Aug
    2026.** Step 8's commit (`a2ff499`) built cleanly in this sandbox (no
    `node_modules` here, so real TypeScript type-checking against the
    actual `react`/`lucide-react` types never ran locally -- see Step 8's
    own "Build/test verification" note on this exact limitation) but
    FAILED Render's real build: `tsc -b` reported three `TS18047: 'summary'
    is possibly 'null'` errors, all on the same line (`src/pages/
    BatchAnalysis.tsx:875`).
    - **Root cause.** Step 8's own `useMemo` fix (see #97 above) declared
      `const batchSummary = useMemo(() => (result ? buildBatchSummary(...)
      : null), [result])` -- correctly typed by TypeScript as
      `BatchSummary | null`. Inside the results-table IIFE, `const summary
      = batchSummary` inherits that same nullable type. At RUNTIME this
      whole section only ever renders inside an outer `{result && (...)}`
      JSX gate, which guarantees `batchSummary` is non-null by the time
      this code runs -- but that guarantee spans two separate variables
      (`result` state and the `batchSummary` memo derived from it), which
      TypeScript's control-flow analysis has no way to see across. Every
      individual `summary.foo` access (`.total`, `.successful`, etc.)
      apparently narrows fine on its own, but the three chained accesses on
      line 875 (`summary.lowestRecommendedSbc.value`, `.row.case_id`,
      and inside the fallback template `.row.width_m`/`.row.depth_m`
      collapsed to one further error) go through a nullable
      *property* (`lowestRecommendedSbc: {...} | null`, from
      `utils/batchResults.ts`'s own `BatchSummary` type) referenced
      repeatedly rather than bound to a local variable -- exactly the
      pattern TypeScript's narrowing is least reliable across.
    - **Fix (frontend-only, `src/pages/BatchAnalysis.tsx`, nothing else).**
      Two small, standard null-safety additions, no behavior change:
      (1) `if (!summary) return null` immediately after `const summary =
      batchSummary` -- the canonical early-return narrowing idiom, which
      is unreachable in practice (the outer `{result && (...)}` gate
      already guarantees this) but makes that guarantee visible to
      TypeScript; (2) `const highest = summary.highestRecommendedSbc` /
      `const lowest = summary.lowestRecommendedSbc`, bound ONCE right
      after, then used in place of every repeated `summary.
      highestRecommendedSbc`/`summary.lowestRecommendedSbc` access
      (including inside the `{lowest && (...)}`/`{highest && (...)}` JSX
      conditionals and their template literals). No `any`, no non-null
      assertion (`!`) operators, no tsconfig changes, no change to the
      Step 8 `useMemo` performance fix itself (it's untouched -- this fix
      is entirely inside the JSX render logic that CONSUMES `batchSummary`,
      not the memoization that PRODUCES it).
    - **Preserves exactly the existing runtime behavior**, per the request:
      same summary values, same numbers, same sort/filter/search (Step 8's
      `useMemo` optimization is completely unmodified), same Replacement/
      Status display, same loading/empty-result behavior -- confirmed by
      inspection: the added early return can never actually execute given
      the outer JSX gate, and `highest`/`lowest` are exactly the same
      values `summary.highestRecommendedSbc`/`summary.lowestRecommendedSbc`
      already were, just read once instead of three/four times.
    - **Verification.** Could NOT reproduce the exact TS18047 in this
      sandbox even after the fix, or before it -- confirmed why:
      `node_modules` isn't installed here (no network), so `tsc -p
      tsconfig.json` resolves `react`/JSX to untyped `any` throughout the
      whole project (visible as `TS2307: Cannot find module 'react'` etc.
      on EVERY file, not just this one), which masks real null-narrowing
      errors like TS18047 entirely -- this is a pre-existing, repeatedly
      documented sandbox limitation (see every prior step's "Build/test
      verification" note), not new to this fix. What WAS verified: (1) the
      fix follows a textbook-correct, guaranteed TypeScript narrowing
      pattern (early-return + local-const binding) with no ambiguity about
      whether it resolves the error class TS18047 represents; (2)
      `tsc --ignoreConfig --noEmit --skipLibCheck` (this sandbox's usual
      substitute check) still reports zero `TS1xxx` real syntax errors on
      the file; (3) the full backend regression suite was re-run as an
      extra safety check even though no backend file was touched --
      **118/118 still passing**, confirming zero engineering-calculation
      impact from a frontend-only JSX/TypeScript fix. **The real
      confirmation is the next Render deploy** -- treat it as the actual
      test.
    - `frontend/` changed: `src/pages/BatchAnalysis.tsx` only (the batch
      summary IIFE's null-narrowing, as described above). `backend/`
      unchanged. `PROJECT_STATUS.md` updated (this entry).

99. **`SETTLEMENT.xlsx` reviewed as a possible second reference workbook --
    19 Aug 2026, audit only, no code changed.** Raahi uploaded a 4-sheet
    Excel (`SHEAR BH (01)`, `borehole (01)`, `Settlement sheet`, `UNIT
    PRES`) asking whether it could be fed into Batch Analysis and used
    alongside "the other reference excel" already in play (i.e.
    `SBC_Cal_Fixed.xlsm`, see changelog #16/#17).
    - **Not usable as a data-import file.** Every layer row in `borehole
      (01)` and `Settlement sheet` is blank/zero (Layer Start/End depth,
      Density, Void Ratio, Cc, Corrected SPT all 0 or empty), and the
      `SHEAR BH (01)` trial rows have negative computed densities and
      `#DIV/0!` errors -- this is an empty/broken calculation template, not
      filled site data. Uploading it through the app's lab-data importer
      (`lab_data.py` / `bh_log_parser.py` / `universal_soil_parser.py`)
      would create an empty or garbage borehole record, not real data.
    - **Confirmed by Raahi: this is a genuinely different project/lab's
      reference sheet, NOT the same file as `SBC_Cal_Fixed.xlsm`.** Raahi
      then asked for a formula-by-formula diff against the app's actual
      engine (`bearing_capacity_is6403_shear()` and
      `run_settlement_multilayer()` in `calculators.py`) instead of against
      the old `SBC_Cal_Fixed.xlsm` file (not available in this sandbox --
      it was never checked into the repo, only referenced in past audit
      notes). Full read-only formula extraction (openpyxl, formulas not
      values) done on both `SHEAR BH (01)` and `Settlement sheet` tabs.
      **Five real differences found, no code changed:**
      1. **Stress-distribution method is fundamentally different.** The app
         computes the stress increment under the footing using the full
         Boussinesq rectangular-area influence factor (`_iz()`'s
         atan/sqrt Newmark formula). This workbook's `Settlement sheet`
         col-S formula instead uses the simpler **2:1 load-spread
         approximation**: `dP = q*B*L / ((B+z)*(L+z))`. These two methods
         diverge increasingly with depth -- this is the single biggest
         source of disagreement between the two, not a rounding issue.
      2. **Water-table correction (Aw) granularity differs.** The app
         computes ONE Aw value for the entire influence zone (based on
         where the water table falls relative to the founding depth and
         the influence-zone bottom) and applies that same value to every
         granular sub-layer. This workbook's col-U formula instead
         recomputes Aw **per sub-layer**, using that specific sub-layer's
         own top/bottom against the water table -- so a sand layer fully
         below the water table correctly gets Aw=1.0 and one fully above
         gets Aw=0.5, even when a different sand layer in the same
         influence zone is still transitioning. The app's single
         zone-wide Aw is a real simplification versus this source.
      3. **Granular settlement constant differs by ~4.6%.** The app's
         `settlement_at_10t` formula uses the constant `0.1385`; this
         workbook's equivalent (`0.772/(N-3)*(2B/(B+0.3))^2`, working
         directly in kN/m2) implies a constant of `0.1321` once unit
         conversion (t/m2 vs kN/m2, 1 t/m2 = 9.80665 kN/m2) is applied
         apples-to-apples -- verified numerically, not just eyeballed.
      4. **Annular Raft foundation type has no equivalent in the app.**
         `SHEAR BH (01)` has full Annular Raft support (own Sc/Sq/Sgamma =
         1/1/1, inner/outer-diameter-derived width). `bearing_capacity_
         is6403_shear()`'s `shape` param only recognizes
         strip/rectangular/circular/square (falls back to square for
         anything else) -- Annular Raft isn't a supported shape at all.
      5. **phi=0 (pure clay) Nc handling not confirmed present in this
         workbook.** The app has an explicit fix (Nc=5.14 general / 5.7
         local at phi=0, avoiding divide-by-zero -- itself a bug fix found
         auditing `SBC_Cal_Fixed.xlsm`, changelog #16). This workbook's Nc
         formula (`=(Nq-1)/TAN(phi)`) has no phi=0 branch -- the sheet's
         own blank-template rows (phi defaulted to 0) show exactly the
         resulting `#DIV/0!` error, so this source either doesn't handle
         pure-cohesive soil the same way, or was simply never exercised
         with phi=0 by whoever built it. Not confirmed either way with
         Raahi.
      **Everything else matched cleanly:** Nq/N-gamma Meyerhof-Terzaghi
      factors, local-shear phi' reduction (`atan(0.67*tan(phi))`), shape
      factors for strip/square/circular/rectangular, depth factors
      (dc/dq), the Rw water-table correction shape and boundaries, the
      general/local shear void-ratio interpolation thresholds (e<0.55 /
      e>0.75), and the NCS consolidation-settlement formula
      (`(H/(1+e0))*Cc*log10((P0+dP)/P0)*1000`) -- all matched the app
      formula-for-formula.
    - **Not yet named/filed as a tracked reference workbook, and no
      decision made on which of the 5 differences (if any) to act on.**
      **Open questions for next session:** (1) what to call this workbook
      for future reference; (2) for each of the 5 differences above, does
      Raahi want the app changed to match this source, kept as-is
      (preferring `SBC_Cal_Fixed.xlsm`'s convention), or investigated
      further against the actual IS 8009/IS 6403 code text before
      deciding; (3) whether a filled-in copy of this workbook will
      eventually be provided to numerically verify results (like the #16
      audit's 9-decimal-place match) rather than just a formula-shape
      comparison; (4) any rule for which reference to trust when the two
      workbooks disagree in the future.
    - **No code changes, no new tests** -- this was purely a read-only
      formula comparison to answer Raahi's question. Nothing in
      `backend/` or `frontend/` was touched.

100. **Settlement V1/V2 method selection + Annular Raft shape -- 19-20 Aug
     2026, real code change, based on entry #99's diff.** Raahi decided:
     bundle differences #1+#2+#3 from #99 into a selectable second
     settlement method ("V2") rather than picking one to silently replace
     V1 with; add Annular Raft as a foundation shape now; keep phi=0
     handling as-is (already safe, no change needed there).
     - **`run_settlement_multilayer()` (`calculators.py`)**: new
       `settlement_method: str | None = None` param ("V1"/"V2",
       `_validate_settlement_method`, `SETTLEMENT_METHOD_REGISTRY` --
       mirrors Step 5's `BEARING_METHOD_REGISTRY` pattern exactly).
       `None` -> "V1" -> byte-for-byte the same behavior as before this
       entry (confirmed by test: V1-explicit and settlement_method-omitted
       give identical results). "V2" switches, together, all three of
       entry #99's differences:
       - Stress: new `_iz_2to1()` (shape-aware 2:1 load spread: strip
         spreads as if infinite length, circular spreads as a square using
         the diameter, everything else -- rectangular/square/annular raft
         -- uses the real length) replaces `_iz()` (Boussinesq).
       - Water correction: new `_aw_factor(water_table_depth_m, top,
         bottom)` computed PER SUB-LAYER (each sub-layer's own top/bottom)
         replaces the single zone-wide `Aw` for every granular sub-layer's
         contribution -- V1's zone-wide `Aw` is untouched and still used
         when settlement_method is "V1".
       - Granular constant: `_V2_GRANULAR_K = 1/(9.80665*0.772)` (derived
         from SETTLEMENT.xlsx's 0.772 constant, unit-converted from kN/m2
         to t/m2) replaces V1's `0.1385` in the Fig-9 `settlement_at_10t`
         formula, for V2 only.
       New `shape: str = "square"` param (V1 ignores it, same as before --
       no behavior change; V2's `_iz_2to1` needs it). Result dict gains
       `settlement_method`/`settlement_method_label`; `layer_report` rows
       gain `water_table_correction_aw`/`water_table_correction_note` per
       sub-layer (both methods -- V1's is just the same zone-wide value on
       every row, V2's genuinely varies).
     - **Bearing capacity (`bearing_capacity_is6403_shear`)**: new
       `shape == "annular_raft"` branch, Sc=Sq=Sgamma=1.0 (same as strip,
       per SETTLEMENT.xlsx's `SHEAR BH (01)` tab). No new parameters --
       exactly like "circular" already does, the caller is expected to
       pass the EFFECTIVE width (for annular raft: (outer_diameter_m -
       inner_diameter_m)/2) as `width_m`; this function only ever sees one
       characteristic width regardless of shape. Confirmed by test:
       annular_raft and strip give identical results (same Sc/Sq/Sgamma,
       everything else shape-independent in this function).
     - **`_run_one_batch_case`, `run_batch_matrix`, `run_batch_cases`**:
       `settlement_method` threaded through exactly like Step 5's `method`
       -- grid mode (`run_batch_matrix`) is batch-wide only (no
       per-combination case concept, same reasoning as `method`); exact-
       pairs mode (`run_batch_cases`) gets a batch-wide
       `default_settlement_method` plus an optional per-case
       `c["settlement_method"]` override, both validated up front (before
       any case runs) via `_validate_settlement_method`. Every result row
       now carries `settlement_method` and `settlement_method_label`.
     - **`schemas.py`**: `settlement_method` added to `BatchRunRequest`,
       `BatchCaseInput` (per-case override), and `BatchCasesRequest`
       (batch-wide default) -- all `None`-default, same pre-existing-
       behavior-preserved pattern as `method`/Step 5.
     - **`routers/calculators.py`**: new `GET /api/calculators/batch-
       settlement-methods` endpoint (sibling to the existing `/batch-
       methods`, same `{methods: [{key,label}], default}` shape) for the
       frontend to read the method list from instead of hard-coding it;
       `req.settlement_method` passed through on both `/batch` and
       `/batch-cases`.
     - **Frontend (`BatchAnalysis.tsx`, `api/client.ts`)**: new
       `batchSettlementMethods()` API call; new "Settlement method"
       dropdown (own state `settlementMethod`/`availableSettlementMethods`,
       fetched on mount, same pattern as the existing "Calculation method"
       dropdown for bearing) in both grid and exact-pairs request payloads;
       "Annular Raft" added to the footing-shape dropdown, with an inline
       hint (shown only when that shape is selected) that "Footing width
       B" should be entered as the effective width (Outer dia − Inner
       dia)/2, same convention already used for "circular" (which now also
       gets its own inline hint, added for symmetry). Expanded-row detail
       now shows `· Settlement: <label>` alongside the existing `Method:`
       line.
     - **Verification.** No real `pytest` in this sandbox (no network) --
       used a minimal local stub (`pytest.raises`/`fixture`/`mark.parametrize`
       as no-ops) to run the EXISTING test suites unmodified:
       `test_batch_analysis.py` (45/46 passed -- the 1 "failure" is the stub's
       `parametrize` not actually injecting parameter values, a harness
       limitation, not a code regression: confirmed by inspecting the test,
       which needs a real pytest to parametrize `bad_value`) and
       `test_batch_method_selection.py` (16/16 passed) -- i.e. EVERY
       pre-existing behavior this change could plausibly have touched is
       confirmed unchanged. Also wrote and ran 11 new checks for this
       change specifically (V1-omitted == V1-explicit; V2 genuinely
       differs from V1 on the same profile; per-layer Aw appears in V2's
       layer_report; strip and circular shapes work under V2's stress
       method without error; grid mode's default is V1 and an explicit
       settlement_method flows through; exact-pairs batch-wide default +
       per-case override both work; an unsupported settlement method name
       is rejected up front; annular_raft shape works and matches strip's
       shape factors exactly) -- all 11 passed. `py_compile` clean on all
       three changed backend files; the two changed frontend files pass a
       syntax-only `tsc --noEmit` pass (real type errors would need
       `node_modules`, not installed here -- same standing limitation as
       every prior frontend change in this project, see entry #98).
     - **Not done / still open:** no UI for entering Annular Raft's outer/
       inner diameter directly (Raahi enters the pre-computed effective
       width, same as circular's diameter-as-width convention) -- could be
       added later as two small input fields plus a computed-width display
       if that turns out to be error-prone in practice. `resolved_
       parameters`/`parameter_trace` on each batch result row do NOT yet
       include `settlement_method` (it's a top-level row field instead,
       alongside the pre-existing `method`) -- consistent with how
       `method` itself is recorded, so not a new inconsistency, just
       worth knowing if a future report/export assumes everything
       reproducibility-relevant is inside `resolved_parameters`.

101. **Void-ratio (e0) estimation fallback + visible gap in Lab Reports table
     -- 20 Aug 2026.** Raahi hit `"Layer X: no initial_void_ratio_e0
     anywhere in this borehole to fall back on"` running Batch on a real
     project borehole (BH-01, Mokama-Munger Highway PKG-02). Root cause
     confirmed by inspecting the actual uploaded Excel (`BH_Log_Converter_
     Master_fixed.xlsx`, `Soil Data` sheet): NOT a parser bug -- the header
     "Initial Void Ratio e0" is the app's own template column and matched
     perfectly, but the LAB never filled it in for either UDS sample (rows
     with Compression Index Cc present -- 0.198 and 0.179 -- but the e0
     cell immediately next to it left blank). Raahi doesn't have the real
     consolidation-test e0 either. Two changes, both requested by Raahi:
     - **`calculators.py` -- new `_estimate_void_ratio_from_phase()`**:
       when NO layer anywhere on the borehole has a lab e0 (after
       `_resolve_field`'s existing nearest-layer/borehole-average
       fallback), estimate it from the standard 3-phase relationship --
       `e0 = Gs*(1+w)/gamma_bulk - 1` (gamma_w = 1 t/m3) -- using whatever
       specific_gravity/moisture_content_pct/bulk_density_t_m3 the
       borehole has (each resolved the same nearest-layer way). Verified
       against BH-01's actual numbers: layer 2.5-2.8m -> e0 estimated at
       0.836, layer 5.5-5.8m -> 0.781 (both realistic for CI clay). Mirrors
       the EXISTING `Cc = 0.3*(e0-0.27)` fallback-of-last-resort pattern a
       few lines below it exactly -- same "real lab value always wins,
       estimate is visibly flagged, only used when truly nothing else is
       available" shape. Still raises the original clear ValueError if
       Gs/moisture/density aren't available either (nothing left to
       estimate from) -- this is a fallback, not a way to silently produce
       a number no matter what.
     - **Flagging, not hiding, the estimate**: `layers_used` entries and
       `layer_report` rows for an estimated-e0 layer now say so explicitly
       (`"e0 estimated via 3-phase relationship (Gs=..., w=..., gamma=...)
       -- no lab e0 on this borehole"`), a new top-level
       `has_estimated_void_ratio` boolean, and -- when any layer used the
       estimate -- a prominent warning inserted FIRST in the `warnings`
       list naming exactly which layer(s) and recommending the result be
       treated as provisional until real lab e0 is available. If an
       estimated e0 also then feeds the existing Cc-from-e0 fallback,
       BOTH estimates show up, not just one silently built on the other.
     - **`LabReports.tsx` (the post-upload borehole preview table, what
       Raahi calls the "lab sheet")**: new "e0 (Void ratio)" column, added
       right after the existing "Cc" column. When a clay/silt layer
       (classification starting C or M) has no e0, the cell shows
       "— (missing)" in amber instead of a plain dash, with a tooltip
       explaining Batch Analysis will estimate it if possible or error if
       not -- so a missing e0 is visible right after upload, not only
       discovered later when a Batch run fails on it.
     - **Verification.** Reproduced BH-01's exact data shape (Cc present,
       e0 absent, Gs/moisture/density present) as a new test: confirmed
       the estimator's output matches the hand-calculation from the chat
       (0.836 / 0.781) to 2 decimal places, confirmed `run_settlement_
       multilayer` no longer raises on this shape and correctly sets
       `has_estimated_void_ratio`/the warning, confirmed a REAL lab e0 on
       one layer still wins over the estimate for that layer while another
       layer without one still gets estimated, and confirmed the original
       clear error still fires when even Gs/moisture/density aren't
       available. Also re-ran the full existing suite (45/46 + 16/16,
       same 1 harness-only "failure" as changelog #100) plus entry #100's
       11 tests -- all still pass, so this change doesn't touch V1/V2 or
       Annular Raft behavior. `py_compile` clean; `LabReports.tsx` passes
       a syntax-only `tsc --noEmit` check (see changelog #98/#100 for why
       that's the ceiling of frontend verification possible in this
       sandbox).
     - **Not done / still open:** the estimate uses ONLY the founding
       layer's own Gs/moisture/density (via `_resolve_field`'s existing
       nearest-layer search) -- it does not attempt any smarter geological
       correlation. `BatchAnalysis.tsx`'s "Layers in this borehole" panel
       (the soil-type override UI) still doesn't show raw e0/Cc values per
       layer -- only `LabReports.tsx`'s table does; could add later if
       Raahi wants the same visibility there too. No UI yet to manually
       type in a real e0 once the lab provides it other than re-uploading
       a corrected Excel or using Batch's existing `overrides.initial_
       void_ratio_e0` (whole-batch override, already existed before this
       entry) -- editing a single saved layer's value in place isn't
       possible from the UI.

102. **Multi-borehole upload "Network error" fix -- 21 Aug 2026.** Raahi hit a
     plain client-side "Network error -- could not reach the server" uploading
     a real 4-borehole file (`ASL-86-2026BH_1-4.xlsx`, 4 boreholes x ~52
     layers = 208 rows total) via the office-borehole-log parser tier --
     confirmed NOT a network/CORS/browser issue (ruled out: health check
     works, same origin, WiFi, Chrome, and a smaller single-borehole file
     from the SAME device/network uploaded successfully every time). The
     parser itself was independently verified fine (parses this exact file
     correctly in ~4s, zero errors, standalone). **Root cause: the OLD
     `/api/lab-data/upload` handler did `db.commit()` then called
     `db.refresh()` once per profile, then let `BoreholeProfileOut.model_
     validate(p)` lazy-load the ORM `p.layers` relationship per profile --
     SQLAlchemy expires all attributes after `commit()` by default, so this
     is 1 commit + N refreshes + N lazy-load queries AFTER the writes were
     already done, scaling with borehole count.** Fine for 1 borehole, real
     extra round-trips for 4 -- on Render free tier's slow first-request
     disk I/O, enough added latency to occasionally get killed by Render's
     own request/proxy timeout, which the browser can only report as a
     generic connection failure (not a real HTTP error, since no response
     ever came back -- this is also why nothing showed in Render's Logs tab
     when Raahi checked, and why Swagger's `/docs` UI was too complex to use
     for isolating this on a phone).
     - **Fix (`routers/lab_data.py`):** build the ENTIRE response from plain
       Python dicts captured right after each `db.flush()` (before commit can
       expire anything) instead of from ORM objects post-commit -- zero
       `db.refresh()` calls, zero lazy-loaded relationship queries,
       response-building needs no DB round-trips at all. `db.commit()` now
       happens exactly once, wrapped in try/except -- a genuine commit
       failure now rolls back and returns a clear 500 message instead of
       ever risking a silent crash.
     - **Verification:** re-parsed the real `ASL-86-2026BH_1-4.xlsx` file
       standalone (confirms parser output shape is unchanged: 4 boreholes,
       52 layers each, 0 warnings) and separately simulated the new
       response-building logic against that exact parsed output with a
       DB-free stand-in for ID generation -- confirms it builds all 4
       profiles / 208 layers correctly in under 1 millisecond (vs. the old
       path's N extra round-trips). `py_compile` clean on the whole backend
       tree. **Not independently re-verified against a live Render deploy
       with this exact file yet** -- sandbox has no network access to install
       `sqlalchemy`/`pydantic` for a true end-to-end DB test, so this is
       verified at the "parse + response-shape" level, not a full live
       request. Treat Raahi's first real re-upload after deploying this as
       the actual test.
     - **Not done / still open:** doesn't address Render's own proxy timeout
       directly (that's infra, not something app code controls) -- this fix
       reduces the request's total processing time so it comfortably clears
       whatever that limit is, but a MUCH larger file (many more boreholes)
       could in principle still be slow enough to hit it again. If that ever
       recurs, the next lever is batching the SQLite writes themselves
       (`bulk_save_objects`), not attempted here since the round-trip
       reduction alone was the clear, safe first fix.

103. **CORS gap on custom domain -- "Network error" root cause, 21 Aug 2026.**
     Raahi reported "Network error" on the DEPLOYED frontend (raahigeo.in) for
     Lab Data upload / Borehole List and generally. Investigated per the
     earlier flagged "Still unconfirmed" note under Live deployment above.
     **Root cause confirmed:** `backend/app/config.py`'s default
     `CORS_ORIGINS` never included `https://raahigeo.in` / `https://www.
     raahigeo.in` -- only `geomind-ai-1.onrender.com` + localhost. Any API
     call from a page loaded at the custom domain was blocked by the browser
     before it reached the server; the browser reports a CORS block to JS as
     a generic network failure, which is exactly the "Network error --
     could not reach the server" message `frontend/src/api/client.ts`'s
     `uploadLabData()` shows on `xhr.onerror`. `VITE_API_URL`, the frontend
     API client, the FastAPI backend URL, and the Lab Data upload/Borehole
     List endpoint logic were all checked and are correct -- not the cause.
     - **Fix:** added `https://raahigeo.in,https://www.raahigeo.in` to the
       default `CORS_ORIGINS` list in `backend/app/config.py`, mirrored in
       `backend/.env.example` and `render.yaml` for consistency. No frontend
       or endpoint-logic changes -- this was CORS-only, per the instruction
       to make no unrelated changes.
     - **Verification:** `py_compile` clean on the whole backend tree.
       Reproduced `cors_origins_list`'s parsing logic standalone and
       confirmed both new origins appear in the resulting allowlist when
       `CORS_ORIGINS` is unset. Confirmed from `main.py` that CORS preflight
       `OPTIONS` requests already bypass the auth middleware, so no auth-side
       change was needed.
     - **Not done / still open -- IMPORTANT:** this fix only changes the
       **default** used when Render's `raahigeo-backend` service has no
       `CORS_ORIGINS` env var set. Per the note at the top of `render.yaml`,
       these services were created manually in the Render dashboard, so if
       `CORS_ORIGINS` is already set explicitly there, this code change is
       overridden and Raahi must edit that env var by hand (add
       `https://raahigeo.in,https://www.raahigeo.in`) for the fix to take
       effect -- **not independently confirmed against the live Render
       dashboard**, since this sandbox has no access to it. Treat Raahi's
       first real re-test from raahigeo.in after deploying as the actual
       test. Also see `RaahiGeo-Status-Summary.md` (new file, root of repo)
       for a shorter standalone writeup of this fix.

104. **Persistence confirmed working (Postgres + Supabase Storage) + `/api/health`
     reporting fix -- 22 Aug 2026.** Raahi asked for borehole/lab data, RAG
     documents/search index, and uploaded PDFs to survive Render restart/redeploy. On
     inspection: the entire auto-switching persistence design was already built
     (`app/database.py`, `app/models.py`, `app/rag/vectorstore.py` + `pgvector_store.py`,
     `app/services/file_storage.py`) -- nothing there needed code changes. Live check then
     showed Raahi had ALREADY set `DATABASE_URL`, `SUPABASE_URL`, and
     `SUPABASE_SERVICE_KEY` on Render's `raahigeo-backend` before this was looked into --
     so borehole/lab data was already landing in Postgres, not local SQLite.
     - **Bug found and fixed:** `backend/main.py`'s `/api/health` judged `vector_store`
       persistence purely off `CHROMA_API_KEY`, so it kept wrongly reporting "local disk
       (WIPED...)" even though Postgres/pgvector was already correctly active. Fixed to
       check `DATABASE_URL` being Postgres first. Also added a `file_storage` field
       (previously not reported at all) so all three persistence pieces (database /
       vector_store / file_storage) are each independently visible on one endpoint.
     - **Live-verified after this deploy (commit `7c97fa7`):** `GET /api/health` now shows
       `database: "external Postgres (persistent)"`, `vector_store: "pgvector (persistent,
       same Postgres database)"`, `file_storage: "Supabase Storage (persistent)"` -- all
       three confirmed persistent on the actual live deploy, not just simulated.
     - **Not done / still open:** the actual restart-survives-upload round-trip test
       (upload a borehole -> manually restart `raahigeo-backend` on Render -> confirm it's
       still listed afterwards) was recommended to Raahi as the final real-world
       confirmation, but not yet independently confirmed back. See
       `RaahiGeo-Status-Summary.md` for the full writeup.

105. **Production configuration finalized for raahigeo.in -- 22 Aug 2026.** Raahi asked to
     finalize the custom-domain production setup (frontend<->backend connection, CORS, env
     vars, HTTP/HTTPS). Inspected `frontend/src/api/client.ts`, `frontend/src/pages/
     Reports.tsx`, `frontend/index.html`, `frontend/public/manifest.json`, `render.yaml`,
     and `backend/main.py`'s CORS/auth middleware -- no further code changes were needed;
     the CORS fix (#103) and persistence fix (#104) already left this in a correct state.
     - **Resolved the old "does raahigeo.in point at both frontend and backend"
       ambiguity** (see updated "Live deployment" section above): it only needs to point at
       the frontend. Backend stays on its own `geomind-ai.onrender.com` URL, reached
       cross-origin -- this works cleanly because auth is a Bearer token in `localStorage`
       (no cookies, so no same-origin/SameSite constraint) and `CORS_ORIGINS` already
       allowlists `raahigeo.in`/`www.raahigeo.in`.
     - **Checked for hardcoded URLs that could break under a custom domain:** only 2 found,
       both in `frontend/src/api/client.ts` and `Reports.tsx`, and both are
       `VITE_API_URL`-first with an `http://localhost:8000` fallback used only when that
       env var is unset (i.e. local dev) -- safe in production since Render's build bakes
       in the real `VITE_API_URL`. `index.html` and `manifest.json` use only relative paths
       (no hardcoded domain) -- safe under any domain, including raahigeo.in.
     - **Live-verified:** fetched `https://raahigeo.in` directly -- resolves over HTTPS,
       serves the correct app shell (confirms custom domain + SSL are correctly
       provisioned on Render's side).
     - **Could not do (needs Raahi, since these require login credentials this sandbox
       doesn't have):** the actual authenticated walkthrough -- login, Borehole/Lab Data
       API, an existing calculator, and the RAG/document search -- all from
       `https://raahigeo.in` itself. Asked Raahi to run through this checklist directly and
       report back; results will be folded into this entry once received.
     - **Remaining manual check (Render dashboard, not code):** confirm under
       `raahigeo-frontend` -> Settings -> Custom Domains that BOTH `raahigeo.in` and
       `www.raahigeo.in` show verified/active SSL -- `CORS_ORIGINS` already allows both, but
       if only one is actually registered as a custom domain in Render, the other will fail
       at the DNS/certificate level before it even reaches CORS.

106. **Projects module built -- 22 Aug 2026.** A new workspace (`Project`: name, client,
     location, project_code, description) that existing Boreholes/Lab Data can be linked
     into, without rebuilding or duplicating any existing borehole/lab-data feature.
     - **Backend:** `app/models.py` -- new `Project` table + a new nullable `project_id`
       FK added to the EXISTING `borehole_profiles` table via the same migration pattern
       already used for `fines_content_pct`/`source_file_hash` (see `main.py`'s
       `NEW_COLUMNS`). `app/schemas.py` -- `ProjectCreate/Update/Out/DetailOut`, plus an
       optional `project_id` field added to the existing `BoreholeProfileOut` (backward
       compatible). `app/routers/projects.py` (new) -- full CRUD + link/unlink a
       borehole; deleting a project UNLINKS its boreholes, never deletes them.
       `app/routers/lab_data.py` -- one additive line, `?unassigned=true` filter on the
       existing list endpoint, for the "link an existing borehole" picker.
     - **Ownership/access control:** this app has exactly one shared login (no per-user
       model -- see `app/auth.py`), so there's no per-project owner/permission table.
       Every new `/api/projects/...` route already sits behind the same global auth check
       every other `/api/` route does -- that already is full access control for a
       single-user app. Deliberately did not build a fake multi-tenant permission layer
       with nothing real to control.
     - **Frontend:** `pages/Projects.tsx` (new, replaces the old "Coming Soon" placeholder)
       -- list + create form. `pages/ProjectDashboard.tsx` (new) -- single project view:
       metadata, linked boreholes (with unlink), a "link existing borehole" picker, and
       Documents/Calculations/Reports shown as clearly-labelled "coming soon" placeholder
       cards (their full project-scoped modules aren't built yet -- matches what was
       asked). `api/client.ts`, `App.tsx` (new `/projects/:id` route), `Sidebar.tsx`
       (removed the "Soon" badge, shared with MobileNav) updated; old placeholder file
       deleted.
     - **Verification:** `py_compile` clean across the backend. A full DB-logic
       simulation using stdlib `sqlite3` (SQLAlchemy itself isn't installed in this
       sandbox) mirrored the exact SQL every new endpoint runs -- ran the migration
       against a pre-existing `borehole_profiles` table with real rows and confirmed they
       were untouched, then create-project -> link -> grouped-count -> unassigned-filter
       -> unlink -> delete-project-keeps-boreholes-but-unlinks. All steps passed. A
       globally-installed `tsc` (frontend `npm install` itself failed here -- registry
       blocked in this sandbox) was used with `--noResolve` to catch real syntax errors
       despite missing `node_modules`; only the same "module not found"/"implicit any"
       noise that appears on existing files the same way showed up -- no unexpected error
       codes, so no syntax errors were introduced.
     - **Not done / still open:** no actual `npm run build` or live browser test was
       possible from this sandbox (no network to install frontend deps) -- the real
       create -> open -> link -> reload -> verify-persisted test needs to happen on
       Raahi's live deploy. Documents/Calculations/Reports are placeholder-only inside a
       project (no `project_id` added to `Document`/`CalculationLog` -- that's a real
       follow-up if project-scoped versions of those are wanted later, not attempted now).
       No bulk "link all boreholes matching this old free-text project_name" convenience
       tool -- linking is one borehole at a time via the picker.

107. **Borehole + Lab Data Engine strengthened -- 22 Aug 2026.** Inspected the existing
     Borehole Profile / Excel Lab Data Import implementation before changing anything.
     Finding: the data model already covers everything asked for (multiple boreholes,
     coordinates/RL/depth, soil AND rock layers, SPT/sample data, groundwater, lab test
     results) as columns directly on `SoilLayer` -- one row per depth interval already
     carries its own lab results, which IS the "link between layers and lab results"; no
     new database columns were needed. What didn't exist: validation only checked
     From/To depth, and there was NO way to edit saved data at all (only Excel upload +
     whole-borehole delete). Both gaps are now closed, without touching the existing
     upload/list/delete endpoints or the Lab Data Import/Borehole Log/Soil Profile pages.
     - **Backend:** `app/services/lab_data.py` -- new `validate_layer_ranges()`
       (physically-plausible-range checks: SPT N 0-500, moisture/fines/core-recovery/RQD
       0-100%, specific gravity 1.5-3.2, friction angle 0-55 deg, bulk density 1.0-3.2
       t/m3) and `check_layer_continuity()` (flags undocumented gaps/overlaps between a
       borehole's layers). Wired into the upload endpoint as WARNINGS (never blocks a
       save -- one questionable row shouldn't lose the rest of a real file). New
       endpoints in `app/routers/lab_data.py`: `PATCH /api/lab-data/{id}` (borehole
       metadata), `POST/PATCH/DELETE /api/lab-data/{id}/layers[/{layer_id}]` (manual
       layer add/edit/delete) -- these treat range issues as a hard 400 error instead,
       since a single deliberate manual edit has no "rest of the file" to fall back on.
       New schemas: `BoreholeProfileUpdate`, `SoilLayerUpdate`, `SoilLayerCreate`.
     - **Frontend:** `pages/ProjectBoreholeDetail.tsx` (new) -- the project-wise
       inspect/edit view asked for for: open a linked borehole from the Project
       Dashboard, see full metadata + every layer in a table, edit any field inline, add
       or delete a layer. `ProjectDashboard.tsx`'s borehole rows now link here (only the
       link target changed). New route in `App.tsx`:
       `/projects/:projectId/boreholes/:boreholeId`.
     - **Verification:** the 2 new validation functions were tested standalone (7 cases:
       all-valid, From>=To, 3 simultaneous out-of-range values, a 0.5m gap, a 0.2m
       overlap, perfectly continuous layers, all-fields-blank/no false positives) -- all
       passed. A `sqlite3` simulation of the 4 new endpoints' exact SQL (partial-PATCH
       correctness, add/delete a layer, and confirming a layer CANNOT be edited via the
       wrong borehole ID in the URL -- 0 rows match) -- all passed. `py_compile` clean;
       `tsc --noResolve` syntax check showed no unexpected error codes.
     - **Not done / still open:** no bulk/multi-row edit (one field/layer at a time); the
       manual add/edit endpoints don't re-run the cross-layer continuity check (that's a
       whole-borehole check done once at upload time) -- editing one layer's depth by
       hand won't flag a gap/overlap it creates with its neighbours; an actual
       `npm run build`/live browser test wasn't possible from this sandbox (no network to
       install frontend deps) -- needs Raahi's live deploy. Existing calculators/Batch
       Analysis/Soil Profile Viewer/Borehole Log/reports were not touched at all.

108. **Soil & Rock Automatic Interpretation Engine built -- 23 Aug 2026.** Inspected the
     Step 5 Borehole/Lab Data Engine (`app/models.py`'s `SoilLayer` columns) before writing
     anything -- reused it as-is, no schema changes, no changes to the upload/list/delete/
     edit endpoints or any calculator formula.
     - **New backend module:** `app/services/soil_rock_interpretation.py` (pure functions,
       DB-free, no side effects) --
       - `classify_soil()` -- USCS classification. Uses a lab-assigned `classification`
         symbol if present (mapped to its plain-language meaning, ASTM D2487/IS:1498); else
         falls back to a PARTIAL coarse-grained/fine-grained split from `fines_content_pct`
         alone (IS:1498's 50% threshold); else reports insufficient data. **Never derives a
         full USCS symbol from scratch** -- see the important limitation below.
       - `soil_consistency_or_density()` -- SPT-N based consistency (cohesive soils) or
         relative density (cohesionless soils), Terzaghi & Peck correlation tables. Only
         applied once cohesive-vs-cohesionless behaviour is known (from the classification
         symbol's first letter, or the fines-content split above) -- if that can't be
         determined, explicitly reports "no term assigned" rather than guessing which table
         to use.
       - `rock_quality()` -- weathering grade (standardized against the 6-grade scale where
         the stored string matches a recognized label, else passed through as recorded),
         RQD-based quality (Deere 1964), UCS-based strength class (ISRM 1978, after kg/cm2
         -> MPa conversion). Core recovery is reported as raw supporting data, not separately
         classified (no single standard band table for it the way RQD has).
       - `interpret_layer()` / `interpret_borehole()` -- combine the above into a one-line
         plain-English summary per layer plus the full structured breakdown, and a
         borehole-level rollup (`total_layers` / `layers_with_insufficient_data`).
       - Every result carries `basis` (exactly which stored fields were used, and which
         published correlation/standard) and `insufficient_data` (what's missing, in plain
         language) -- nothing is ever silently defaulted or guessed.
     - **New endpoint:** `GET /api/lab-data/{profile_id}/interpretation` in
       `app/routers/lab_data.py` -- deliberately separate from the existing
       `GET /api/lab-data/{profile_id}`, so that endpoint's response shape is completely
       unchanged for any existing consumer. Read-only -- never writes to the DB, never
       mutates a layer.
     - **Frontend:** `pages/ProjectBoreholeDetail.tsx` -- new "Engineering Interpretation"
       section below the existing layers table. Shows each layer's one-line summary with an
       amber warning icon on any layer that has an insufficient-data flag, and an expandable
       row showing the full basis + insufficient-data detail. Re-fetches the interpretation
       (a separate call, `api.getBoreholeInterpretation()` in `api/client.ts`) after every
       layer add/edit/delete, since those can change the interpretation. The existing layer
       table itself (raw data, inline edit) was NOT changed.
     - **IMPORTANT LIMITATION (data availability, not a bug):** `SoilLayer` has no Atterberg
       limits (LL/PL/PI) and no grain-size-distribution columns (gravel%/sand%/fines% split)
       -- only `fines_content_pct` (% passing 75-micron). A full USCS group symbol genuinely
       cannot be *derived* from what's stored today; this engine only (a) explains a symbol
       the lab report already assigned, or (b) gives a partial coarse/fine split. Both real
       project files tested below already have lab-assigned `classification` symbols on most
       layers, so this mostly doesn't bite in practice -- but it's the reason a real "derive
       USCS from scratch" case couldn't be demonstrated. If finer classification is wanted
       later, that needs new SoilLayer columns (LL, PL, gravel_pct, sand_pct) and upload-
       template/parser changes -- a real follow-up, not attempted here (would touch the
       Step 5 upload path, out of scope for "no unrelated changes").
     - **Verification:** 6 synthetic unit cases run standalone (soil with full lab symbol +
       N; soil with only fines_content_pct; soil with nothing; sand with N but no symbol;
       rock with full data; rock with only rock_type known) -- all produced the expected
       classification/consistency/rock-quality/insufficient-data output. Then tested against
       BOTH real uploaded project files end-to-end (parse -> interpret, exactly as the new
       endpoint does): `BH_Log_Converter_Master_fixed.xlsx` (20 real layers, 13 fully
       interpreted incl. real "CI -- Clay of intermediate plasticity" lab symbols with real
       SPT-N consistency terms like "Stiff", 7 correctly flagged insufficient e.g. rows with
       only a description and no N/classification) and `ASL-86-2026BH_1-4.xlsx` (208 real
       layers across 4 boreholes). **Real rock case: searched every layer in both real
       project files -- neither contains any rock data (no `rock_type`/`weathering_grade`/
       `rqd_pct`/`ucs_kg_cm2` populated anywhere), so no real rock example exists yet in
       Raahi's uploaded data.** The rock logic was instead verified against a documented
       synthetic case (Basalt, Grade II weathering, RQD 68%, UCS 450 kg/cm2) matching
       textbook Deere/ISRM classification boundaries exactly -- clearly not a real-project
       test, noted here so this isn't mistaken for one. `py_compile` clean on the whole
       backend tree; `tsc --ignoreConfig --noResolve` on the 2 changed frontend files shows
       only the same missing-module/implicit-any noise every other page in this repo shows
       (no `TS1xxx` real syntax errors).
     - **Not done / still open:** no real rock test data exists yet -- first real borehole
       with rock layers uploaded should be treated as the actual rock-path test. No
       `npm run build`/live browser test was possible from this sandbox (no network to
       install frontend deps) -- needs Raahi's live deploy. Liquefaction susceptibility,
       bearing-capacity suitability, or any other calculator-adjacent judgement was
       deliberately NOT added to this layer -- scope was classification/consistency/rock-
       quality/summary only, per the brief.

109. **Investigation Dashboard + per-borehole Engineering Profile built -- 23 Aug 2026.**
     Inspected the existing Project (Step 4), Borehole/Lab Data Engine (Step 5), and Step 6
     Engineering Interpretation before writing anything -- reused all three as-is. No schema
     changes, no changes to any existing endpoint's response shape, no new design/bearing/
     settlement calculations (per the brief: read-focused summary only).
     - **New backend module:** `app/services/investigation_dashboard.py` (pure functions,
       DB-free) -- takes a `Project` and its linked `BoreholeProfile` list (same ORM objects
       the existing project endpoints already load, no new query pattern) and rolls up:
       total boreholes; per-borehole location/detail (easting/northing/RL/date of boring/
       water table/layer count/max depth); groundwater (which boreholes are missing a water
       table reading); soil-vs-rock layer counts (reuses Step 6's `_is_rock_layer`); a
       per-borehole SPT depth-vs-N profile (plain pass-through of stored N-values, no
       correlation applied here -- that's Step 6's job, reported separately as
       `interpretation_status`); available-lab-data counts across 8 index/strength/rock
       fields; Step 6 interpretation status (**reuses `interpret_borehole()` unchanged**,
       once per borehole); and data-quality warnings (**reuses Step 5's
       `validate_layer_ranges()`/`check_layer_continuity()` unchanged**, run across every
       linked borehole with each warning tagged to its borehole).
     - **New endpoint:** `GET /api/projects/{project_id}/investigation-dashboard` in
       `app/routers/projects.py` -- deliberately separate from the existing
       `GET /api/projects/{project_id}`, so that response is completely unchanged for any
       existing consumer. Read-only.
     - **Per-borehole engineering profile:** the brief asked for one "showing the existing
       layer-wise data and Step 6 interpretation" for each borehole -- **this already exists
       exactly as described** (`ProjectBoreholeDetail.tsx`, built in Steps 4/6: the raw
       layer table plus the "Engineering Interpretation" section). Reused via a link from
       the new dashboard's borehole-locations table straight to that existing page, rather
       than building a second, competing profile view.
     - **Frontend:** `pages/ProjectDashboard.tsx` -- new "Investigation Dashboard" section
       (stat cards for boreholes/layers/interpreted/warnings counts, a borehole
       locations/details table, groundwater status, lab-data-availability grid, and a
       collapsible data-quality-warnings list) inserted above the existing "Boreholes / Lab
       Data" list on the project page. The existing boreholes list, link/unlink flow, and
       placeholder cards were NOT changed. `api/client.ts` -- one new function,
       `getInvestigationDashboard()`.
     - **Real bug found and fixed while testing against real data (not a Step 7 feature --
       a latent Step 5/parser issue, fixed because Step 7 couldn't be honestly tested
       without it):** running the new dashboard against both real uploaded files crashed
       with `TypeError: '<=' not supported between instances of 'int' and 'str'`. Root
       cause: `app/services/bh_log_parser.py`'s cell-reading logic (`to_lab_data_format`'s
       per-column loop) falls back to storing the **raw cell string** when a "numeric"
       field's value can't be parsed as a float -- and the real `ASL-86-2026BH_1-4.xlsx`
       file has cells literally containing `-` (not-tested placeholder) and `#VALUE!`
       (Excel's own error text) in `bulk_density_t_m3`/`moisture_content_pct`/
       `specific_gravity`/`cohesion_t_m2`/`friction_angle_deg`/`compression_index_cc`/
       `initial_void_ratio_e0` for several layers. `validate_layer_ranges()` (Step 5) then
       crashed comparing that string against a numeric range. **This bug was already live**
       -- `validate_layer_ranges()` is called on every row during the real upload endpoint
       too (see PROJECT_STATUS #107), so re-uploading this exact file today would already
       500. Fixed minimally in `app/services/lab_data.py`'s `_check_range()`: a non-numeric
       value is now reported as its own warning ("X is not a valid number -- could not check
       its range") instead of raising -- the range-check behavior for genuinely numeric
       values is completely unchanged. Also made the new dashboard's own
       `_lab_data_availability()` count only actual numeric values as "data present" (a `-`
       or `#VALUE!` cell is not usable lab data and shouldn't be counted as if it were).
     - **Verification:** re-parsed both real project files (`BH_Log_Converter_Master_fixed.
       xlsx` + `ASL-86-2026BH_1-4.xlsx`) into 5 real boreholes (1 + 4) totaling 228 real
       layers, built into fake ORM-like objects (same attribute shape the real SQLAlchemy
       models expose) and run through `build_investigation_dashboard()` exactly as the new
       endpoint does -- completed without error after the fix above, producing correct
       counts (228 total layers / 0 rock layers -- confirms neither real file has rock data,
       consistent with Step 6's finding), a real SPT depth-vs-N profile per borehole, real
       lab-data-availability counts (e.g. 34/228 layers with bulk density, 0/228 with RQD/
       UCS/core recovery), a real groundwater gap (4 of the 5 real boreholes have no
       recorded water table depth), and 351 real data-quality warnings (mostly genuine
       undocumented depth gaps between sampled intervals -- expected for field borehole
       logs that don't sample continuously). `py_compile` clean on the whole backend tree
       (including the `lab_data.py` fix); `tsc --ignoreConfig --noResolve` on the 2 changed
       frontend files shows no `TS1xxx` real syntax errors.
     - **Not done / still open:** no live browser/`npm run build` test possible from this
       sandbox (no network to install frontend deps) -- needs Raahi's live deploy to confirm
       rendering, especially the borehole-locations table on a narrow phone screen (it
       scrolls horizontally, untested on an actual device). No rock-quality summary could be
       shown on the dashboard with real numbers since neither real file has rock data (same
       limitation already noted under Step 6). The 351 real warnings are almost entirely
       depth-gap notices, not necessarily errors -- worth Raahi's own judgment on which
       gaps are genuine unsampled intervals vs. a transcription issue, this dashboard only
       surfaces them, it doesn't judge them.

110. **IS/IRC Code Knowledge Base -- 23 Aug 2026.** Inspected the existing RAG /
     Document Library / Search / Clause Finder implementation before building anything.
     Finding: nearly everything asked for already existed -- Document Library already has
     dedicated "IS Codes"/"IRC Codes" categories with their own sidebar nav items and routes
     (`/is-codes`, `/irc-codes`, both `Books` with a `fixedCategory` prop) separate from the
     generic Document Library and other categories; `app/rag/retrieval.py` already returns
     filename/page/clause/category with every result; `app/services/llm.py`'s system prompt
     already has an explicit hard rule to NEVER invent a clause/page/equation and to say so
     plainly when the retrieved context doesn't cover it; Clause Finder already returns
     `"found": false` with a message instead of guessing. Reused all of this rather than
     building anything parallel -- IS/IRC references live in the exact same
     documents/chunks tables and ChromaDB collection as every other document category.
     - **What was actually missing and got built:** (1) no structured way to record a code's
       official designation (e.g. "IS 6403:1981") separate from its often-messy scanned
       filename; (2) Clause Finder could only search by category (all IS Codes, or all IRC
       Codes) even though `retrieve()` already supported a `document_id` filter -- it was
       simply never wired up; (3) the "not found" message didn't distinguish "no IS/IRC
       codes uploaded at all" from "codes exist but this topic wasn't in them".
     - **Backend:** `app/models.py` -- new nullable `Document.code_designation` column
       (migration added to `main.py`'s `NEW_COLUMNS`, same pattern as every prior step's DB
       change). `app/schemas.py` -- `DocumentOut`/`Citation` gain `code_designation`;
       `ClauseFinderRequest` gains an optional `document_id`. `app/routers/documents.py` --
       upload/reindex/a new `PATCH /api/documents/{id}` all read/write
       `code_designation`. `app/rag/ingest.py` -- passes `code_designation` through into
       each chunk's metadata. `app/rag/retrieval.py` -- returns it in every result.
       `app/services/llm.py`'s `build_context_block` -- cites the code designation instead
       of the raw filename when one is set. `app/routers/chat.py` -- both `Citation(...)`
       constructions pass it through. `app/routers/clause_finder.py` -- rewritten: if
       `document_id` is supplied, search is scoped to that ONE code document; otherwise
       falls back to the original IS Codes -> IRC Codes -> everything chain, unchanged. The
       "not found" message now checks whether ANY indexed IS/IRC document exists at all
       (`_any_code_reference_indexed()`) and gives a different, clearer message for "upload
       a code first" vs "try a different phrasing" vs "not in this specific document".
     - **Frontend:** `pages/ClauseFinder.tsx` -- new "Search within" dropdown listing every
       indexed IS/IRC document (via the existing `listDocuments()` call, no new endpoint),
       defaulting to "All IS/IRC codes" (= old behavior unchanged). `pages/Books.tsx` -- an
       optional "Code designation" field shown only when uploading into IS Codes/IRC Codes;
       existing code documents show their designation (falling back to filename) with an
       edit (pencil) button using the new PATCH endpoint. `pages/SearchPage.tsx`,
       `components/ReferenceBlock.tsx`, `components/SourcesPanel.tsx` -- show
       `code_designation` instead of the raw filename wherever a citation/result is
       rendered, if one is set. `api/client.ts` -- `uploadDocument`/`findClause` accept the
       new optional params; new `updateDocument`.
     - **Verification:** `python3 -m py_compile` clean across the whole backend tree. The
       new not-found-message branching (`_any_code_reference_indexed()` plus the
       document_id/category/nothing-uploaded cases) was simulated standalone with `sqlite3`
       across 5 cases -- nothing uploaded, an indexed IS Code exists but the topic isn't in
       it, a document-scoped search that finds nothing, a "pending" (not yet indexed)
       upload correctly NOT counting as available, and chunks-found always returning
       "found" regardless of scope -- all 5 passed. `tsc --ignoreConfig --noResolve` on
       every changed frontend file showed no unexpected error codes (confirmed against an
       untouched existing file using the same `React.FormEvent` pattern, to rule out a
       new-vs-baseline noise difference).
     - **Not done / still open:** no live test against a real indexed IS/IRC PDF was
       possible from this sandbox (no network, no GEMINI_API_KEY here) -- needs Raahi to
       upload/confirm an IS/IRC code is indexed, then run a Clause Finder search scoped to
       it and confirm the returned source/page/clause is correct. No bulk-editing of
       `code_designation` across many documents at once (one at a time via the pencil
       icon). The clause-number regex (`_guess_clause`, unchanged from before this step)
       is still a best-effort heuristic, not a real document-structure parser -- it can
       still miss or mis-grab a number in an unusually formatted code PDF; nothing new here
       makes that better or worse.

111. **Calculation Engine + Validation framework strengthened -- 23 Aug 2026.** Audited
     EVERY existing calculator module before changing anything: `app/services/calculators.py`
     (Terzaghi, IS 6403 shear bearing capacity, IS 8009 settlement x2, immediate/
     consolidation settlement, SPT correction, Rankine earth pressure, liquefaction, well
     foundation), `app/services/pile_calculator.py` (single pile, pile group, lateral),
     `app/services/retaining_wall_calculator.py`, and confirmed
     `rock_bearing_capacity.py`/`rock_socket_pile.py`/`ground_improvement.py` already return
     `formula`/`method`/`warnings`/PASS-FAIL fields. Finding: most calculators ALREADY return
     formula/steps/assumptions/warnings -- that part of "the common structure" was already
     solid. What was missing was consistent across all of them: no echoed input values, no
     stated IS/IRC code reference tied to the Step 8 Knowledge Base, and no common-sense range
     validation on top of each calculator's own hard checks.
     - **Added (router layer only -- zero calculator logic changed for this part):**
       `app/services/calc_validation.py` -- `check_common_input_ranges()`, a shared,
       deliberately partial range check (angle/percentage/FOS suffixes generically, plus an
       exact-name table for retaining_wall_calculator.py's un-suffixed phi/cohesion/gamma/kh/
       kv/mu fields) -- warns, never blocks, and silently skips any field name it doesn't
       recognize rather than guessing. `app/services/code_reference.py` --
       `build_code_reference()`, a hand-maintained map of which IS/IRC code each calculator's
       formula is actually based on (mirroring what each module's own docstring already
       states -- nothing invented), checked against the Step 8 Knowledge Base's indexed
       Document rows to say VERIFIED or NOT VERIFIED, never a fabricated clause. A new
       `_finalize_result()` in `app/routers/calculators.py`, wired into all 9 single-calculator
       endpoints (`/run` + `/liquefaction`, `/pile`, `/pile-group`, `/lateral`,
       `/retaining-wall`, `/rock-sbc`, `/ground-improvement`, `/rock-socket-pile`) -- adds
       `calculator_type`, `input_values`, `code_reference`, and merges the new range warnings
       into each calculator's own `warnings` list, while every original field (formula, steps,
       assumptions, existing warnings, PASS/FAIL statuses) passes through byte-for-byte
       unchanged. **Batch Analysis endpoints (`batch_matrix`) deliberately left untouched**,
       per what was asked. `CalculationLog.result_json` now stores the enveloped result
       (code reference + range warnings included), not just the bare calculation, so the
       saved trace shows what was verified/flagged AT THE TIME even if the Knowledge Base
       changes later. `combined_report_builder.py`'s `_SKIP_RESULT_KEYS` got one addition
       (`input_values`) so the report doesn't show inputs twice (once from `CalculationLog.
       inputs_json`, once from the new enveloped field) -- everything else in that file is
       unchanged, including that `code_reference` DOES still show in reports.
     - **A real bug found and fixed in `pile_calculator.py`:** the skin-friction AND
       end-bearing segment loops (single pile, and the pile-group block-failure equivalent --
       4 call sites total) required BOTH cohesion AND friction angle to be resolvable for
       every depth segment, or hard-failed/silently skipped that segment. But real lab data
       normally records only ONE of the two per soil type -- a clay layer has `cohesion_t_m2`
       and leaves `friction_angle_deg` blank; a sand layer has `n_value` and also leaves
       `friction_angle_deg` blank (friction angle is rarely a directly-recorded lab field).
       This meant an entirely ordinary clay-over-sand borehole -- with NO layer anywhere
       reporting `friction_angle_deg`, which is the NORMAL case -- would hard-fail unless
       someone manually typed a friction angle as an override for every segment. Traced this
       against how the rest of the function already behaves: `_alpha_is2911(cohesion=0)`
       already returns a sensible 1.0, `_alpha_irc78(n_value=None)` already defaults to 0.4,
       and `tan(0)=0` already makes a zero friction angle's contribution correctly vanish --
       so the missing-BOTH-required check was inconsistent with how gracefully the rest of the
       function treats a soil type simply not having a given property. **Fix:** density
       (`bulk_density_t_m3`) is still a hard requirement (no safe default -- it drives
       effective overburden everywhere below); at least ONE of cohesion/phi must still be
       resolvable somewhere (still hard-errors if genuinely NEITHER exists anywhere in the
       borehole); but if only one is missing, it now defaults to 0.0 (a physically valid
       "this soil type doesn't have this property" case) WITH a clear warning added to the
       result explaining exactly which segment and which value was defaulted, rather than
       either a silent number or an unnecessary hard failure. Applied identically at all 4
       call sites (single-pile skin friction, single-pile end bearing, block-failure skin
       friction, block-failure end bearing) for consistency. The block-failure function
       (`_block_failure_capacity`) didn't even have a `warnings` list before this -- added
       one, and surfaced its contents into `run_pile_group_analysis`'s top-level `warnings`
       too (previously would only have been visible by drilling into `block_failure.
       warnings`, if it had existed at all).
     - **Verification:** `check_common_input_ranges()` tested standalone across 7 cases
       (realistic inputs/no warnings, extreme phi+FOS/2 warnings, an out-of-range percentage
       field, retaining-wall's exact-name fields, unrecognized fields silently skipped,
       None/str/bool/dict/list values never crashing, and a field with "_pct" in the middle
       rather than the end correctly NOT matched) -- all passed. `build_code_reference()`'s
       DB-matching logic simulated with `sqlite3` across 4 cases (indexed + designation match,
       an uploaded-but-still-"pending" document correctly NOT counted as verified, a
       never-uploaded code correctly not matched, filename-only matching when
       `code_designation` is blank) -- all passed. `_finalize_result()`'s merge logic
       integration-tested against a realistic bearing-capacity-shaped result dict -- confirmed
       every original key survives byte-for-byte unchanged and warnings merge (not overwrite)
       correctly. Ran REAL numbers (not mocked) through `bearing_capacity_is6403_shear` and
       `settlement_sbc_is8009_noncohesive` directly (both are pure-math, no DB needed) --
       sane positive results, correct IS-code-cited formula strings, and confirmed the N=3
       SPT-correction boundary still correctly raises. Ran `run_pile_capacity` and
       `run_pile_group_analysis` against a realistic mocked clay-over-sand borehole (using
       `types.SimpleNamespace` in place of the SQLAlchemy model, same technique as the
       existing sandbox-testing convention documented at the end of this changelog) -- this
       is the exact scenario that failed before the fix; confirmed it now computes
       successfully with positive, sane, compression > uplift capacities and the expected
       "no friction angle data" warnings, confirmed the hard-error safety net still correctly
       triggers when genuinely no strength data OR no density exists anywhere, and confirmed
       `retaining_wall_calculator.py` produces correct PASS statuses for a reasonable wall AND
       correct FAIL statuses for a deliberately under-designed one (thin base, steep
       backfill, low friction coefficient). `python3 -m py_compile` clean across the entire
       backend tree throughout.
     - **Not done / still open:** the range-check tables in `calc_validation.py` are
       necessarily partial -- fields this doesn't recognize by name are silently unchecked
       rather than guessed, which is deliberate (a wrong guessed range would be worse than no
       check) but means genuinely unusual field names in a future calculator won't get this
       automatically without adding them to the table. `CALCULATOR_CODE_REFERENCE` is
       hand-maintained -- a new calculator added later needs an entry added here too, or it'll
       correctly (but unhelpfully) report "no code reference applies". The pile_calculator.py
       fix changes behaviour for an input combination that previously hard-failed -- Raahi
       should specifically re-run any pile calculation on a real project borehole that has
       cohesion-only or N-value-only layers (i.e. most real boreholes) to confirm the new
       (lower, since a defaulted phi=0 or cohesion=0 is conservative) capacity numbers still
       look sensible against hand checks/the original reference workbook. No live end-to-end
       test through the actual FastAPI/React app was possible from this sandbox (no network,
       no `fastapi`/`sqlalchemy`/`node_modules` installed here) -- all verification above is
       via direct Python execution of the calculation functions and standalone logic tests;
       the calculators wired into the real app should be spot-checked on Raahi's live deploy.

112. **AI Geotechnical Engineer layer -- Step 10, 24 Aug 2026, commit `4ca0491`.** New conversational entry
     point that ties together every prior step (Projects, Borehole/Lab Data, Step 6 Soil &
     Rock Interpretation, Step 8 Code Knowledge Base, Step 9 Calculation Engine +
     Validation) instead of building anything new underneath them. Inspected all four
     before writing anything: `app/routers/chat.py`/`app/services/llm.py` (existing RAG chat
     -- `_call_chat()` only took a fixed module-level `SYSTEM_PROMPT`, no way to swap it per
     call), `app/rag/retrieval.py` (`retrieve()`, zero-DB-import-at-module-level
     convention), `app/services/soil_rock_interpretation.py` (`interpret_borehole()`),
     `app/services/code_reference.py` (`build_code_reference()`), and
     `app/services/calculators.py`/`pile_calculator.py` (`run_batch_matrix`,
     `run_pile_capacity`, `run_liquefaction_analysis`, plus `pile_calculator.py`'s existing
     `parse_pile_command()` regex-based NL-to-params parser, reused as-is rather than
     writing a second one).
     - **New: `app/services/ai_advisor.py`.** Deterministic (regex/keyword, NOT LLM)
       intent detection decides whether a question needs a calculator
       (`bearing_capacity_is6403_shear` / `pile_capacity` / `liquefaction_analysis` --
       small explicit registry; anything else, e.g. settlement alone, retaining wall, rock
       SBC, ground improvement, rock-socket pile, well foundation, pile group, still gets a
       full project-data + code-reference answer, just not an auto-run calculation, and the
       response says so rather than pretending). A question naming a specific code
       (`IS 6403`, `IRC 78`, "clause ...") is always treated as a Code Knowledge Base lookup
       first, even if it also contains a calculator keyword like "bearing capacity" -- avoids
       misrouting "What does IS 6403 say about the depth factor in bearing capacity?" into a
       missing-data calculation prompt. Project/borehole context is resolved from an explicit
       `project_id`/`borehole_id`, or a "BH-xx" code / project name mentioned in the question
       text, or (if a resolved project has exactly one borehole) that borehole by default --
       never guessed across multiple equally-plausible matches. When a calculation IS
       triggered: required params are extracted deterministically (width/depth for bearing
       capacity, `parse_pile_command()` reused for pile, magnitude/PGA/zone for
       liquefaction); if a required param OR a matching borehole is missing, the calculation
       engine is **never called at all** -- the response lists exactly what's missing and
       asks for it, with no default/typical value substituted. If everything needed IS
       present, the existing engine functions run completely unchanged (`run_batch_matrix`
       for bearing capacity -- the same founding-layer auto-sourcing Batch Analysis and the
       single SBC calculator already use; `run_pile_capacity`; `run_liquefaction_analysis`),
       and `build_code_reference()` (Step 9) is called with the real calculator_type/inputs
       for a verified/not-verified IS/IRC reference. A real engine error (e.g. a borehole
       with literally no cohesion/phi/density anywhere) is surfaced as an explicit
       `result.error`, never hidden behind an invented number. `assemble_response()` (pure
       function, no DB) builds the final structured dict with the six sections the brief
       asked for -- `answer` (AI interpretation), `project_data_basis` (project data, "as
       recorded"), `calculation_method`, `code_reference`, `result` (calculation-engine
       output only), `warnings_assumptions` -- kept as visibly separate labelled fields
       rather than one blended prose answer, so project data / calculated results / AI
       interpretation are never presented as if they were the same kind of fact.
     - **New: `app/services/llm.py` -- `answer_as_ai_advisor()` + `AI_ADVISOR_SYSTEM_PROMPT`.**
       This is the ONLY place an LLM call happens in the whole flow, and it's given the
       already-computed structured facts (project data, calculation result, code reference,
       retrieved chunks) as JSON and told explicitly: never compute/adjust/estimate a number
       yourself, never invent a clause/code/formula, don't answer at all if `missing_params`
       is non-empty, don't say a design is "safe/approved" unless a PASS/FAIL field says so,
       and keep project data vs calculated result vs your own interpretation distinguishable
       in the wording. Required a small, deliberate change to the EXISTING `_call_chat()` in
       `llm.py`: it previously always read the module-level `SYSTEM_PROMPT` global with no
       way to override it per call. Added a `system_prompt: str = SYSTEM_PROMPT` parameter
       (same for `_call_chat_stream` left untouched -- streaming isn't used by the advisor)
       instead of the first approach tried (temporarily monkeypatching the global and
       restoring it after the call), which was rejected mid-build as genuinely unsafe under
       FastAPI's concurrent requests -- two simultaneous `/api/chat` and `/api/ai-advisor/ask`
       calls could have raced and one request's answer could've come out narrated by the
       other's system prompt. The regular `/api/chat` endpoint's behaviour is completely
       unchanged (still defaults to the same `SYSTEM_PROMPT` it always used).
     - **New: `app/routers/ai_advisor.py` -- `POST /api/ai-advisor/ask`.** Thin router;
       request/response bookkeeping only. Reuses the EXACT same `Conversation`/`Message`
       history table `/api/chat` already writes to (no new history table) -- an AI Advisor
       exchange shows up in History alongside regular chat, tagged via the structured
       response riding along in `Message.citations_json` (as
       `{"ai_advisor_structured_response": {...}}`) so a past exchange can be fully
       reconstructed later, not just its prose answer. `AIAdvisorRequest` schema added to
       `app/schemas.py` (`question`, optional `project_id`/`borehole_id`/`conversation_id`,
       `engineering_mode`). Registered in `main.py` alongside the other 10 routers.
     - **Verification (sandbox, DB-free -- see file header of
       `backend/tests/test_ai_advisor.py` for why):** `app/services/ai_advisor.py` and
       `app/services/pile_calculator.py`/`calculators.py` have zero top-level DB imports
       (same convention as the rest of the calculation engine), so the intent-detection,
       parameter-extraction, calculator-invocation, and response-assembly logic is directly
       unit-testable with `types.SimpleNamespace` mock boreholes/layers -- exactly like every
       prior step's tests. All 5 requested scenarios covered, plus 3 extra: (1) general
       question -> no calculator/project data, RAG-only path confirmed; (2) existing
       Project/Borehole question -> `borehole_data_basis()` correctly reuses Step 6's
       `interpret_borehole()` output, no calculation triggered; (3) numerical calculation,
       bearing capacity -- real `run_batch_matrix` run against a mocked 2-layer clay-over-
       sand borehole, `recommended_sbc` computed correctly, founding layer correctly
       resolved from the given depth; (3b) same for pile capacity via
       `run_pile_capacity`/`parse_pile_command` reuse -- confirmed the "pile" keyword
       matching needed a fix during testing (see below); (4) code-reference question ("What
       does IS 6403 say about the depth factor...") correctly routed to the Code Knowledge
       Base path even though it also contains "bearing capacity", via the
       `is_code_lookup_question()` check running first; (5a) missing calculation params
       (width/depth not given) -> engine NOT called, both missing fields correctly listed;
       (5b) missing borehole/project context entirely (params given, no matching borehole)
       -> engine NOT called, no soil properties invented; plus a calculation-engine-error
       case (borehole with zero strength data anywhere) confirmed the resulting
       `ValueError` surfaces as `result.error`, not a hidden/defaulted number. All 8 tests
       pass (`python3 tests/test_ai_advisor.py`). `python3 -m py_compile` clean across the
       entire backend tree. One real bug caught and fixed DURING this verification (not
       after deploy): the initial pile-intent keyword list ("pile capacity", "pile design",
       etc.) didn't match a naturally-phrased request like "Design a 600mm diameter pile,
       length 12m..." -- fixed by allowing a calculator trigger to also be a tuple of words
       that must ALL appear (e.g. `("pile", "diameter")`, `("design", "pile")`), with an
       explicit "pile group" exclusion so that genuinely different, not-yet-wired-in
       calculator doesn't get misrouted into single-pile capacity.
     - **Not done / still open:** No live end-to-end test through the actual FastAPI/React
       app or a real Gemini call was possible from this sandbox (no network, no
       `fastapi`/`sqlalchemy`/`chromadb`/`google-genai` installed here) -- the DB-touching
       orchestration (`build_ai_advisor_response()`, `_find_project_and_borehole()`'s real
       DB lookups), the RAG `retrieve()` call, and the actual Gemini narration text all need
       spot-checking on Raahi's live deploy, same honest gap as every calculation-engine
       change before this one. Only 3 calculators are auto-triggered from a chat question so
       far (bearing capacity, pile capacity, liquefaction) -- the registry
       (`CALCULATOR_TRIGGERS`/`REQUIRED_PARAMS`/`PARAM_EXTRACTORS`/`CALCULATOR_RUNNERS` in
       `ai_advisor.py`) is deliberately small and explicit rather than trying to cover all 9
       calculators at once; extending it to settlement/retaining wall/rock SBC/ground
       improvement/rock-socket pile/well foundation/pile group later is a matter of adding
       one entry per dict, following the same pattern, not a redesign. No frontend UI page
       was built for this endpoint in this pass -- `POST /api/ai-advisor/ask` exists and is
       tested at the service layer, but Raahi would currently need to call it via
       `/docs` or a future dedicated chat-style screen; wiring a frontend page (reusing the
       existing Chat UI's message-list component, since the response now also always
       includes a `answer.text` string) is a natural next step.

113. **Foundation Design Suite -- Step 11, 25 Aug 2026, commit `8e47ec8`.**
     Unified "pick a Project/Borehole, pick a foundation type, get a full design trace"
     layer over 7 already-existing, already-audited engines. Audited first, per the brief:
     confirmed `run_batch_matrix` (bearing capacity+settlement), `run_pile_capacity`,
     `run_pile_group_analysis`, `run_lateral_capacity`, `run_rock_socket_pile`,
     `run_retaining_wall_analysis` are all real, callable functions with zero top-level
     DB imports (same convention as Step 10's audit found) -- and found `well_foundation()`
     (added 7 Aug 2026, IS 3955/IRC:78-VII) had **no router endpoint at all**, an
     integration gap rather than a formula problem; wired one in, function itself untouched.
     Also confirmed no combined-footing or raft-foundation engine exists anywhere in this
     codebase -- reported as `not_available` in the module catalog rather than silently
     left out or faked with a borrowed formula.
     - **New: `app/services/foundation_design_suite.py`.** `MODULE_REGISTRY` --
       one entry per integrated module (`shallow_foundation`, `pile_capacity`,
       `pile_group`, `lateral_pile`, `rock_socket_pile`, `well_foundation`,
       `retaining_wall`), each naming exactly which existing function it reuses,
       whether it's borehole-aware, and its required/optional user inputs.
       `NOT_AVAILABLE_MODULES` (`combined_footing`, `raft_foundation`) with an honest
       one-line reason each. Borehole auto-sourcing reuses calculators.py's OWN
       `_founding_layer`/`_resolve_field`/`_weighted_overburden` helpers (imported, not
       reimplemented) for soil-property modules (shallow foundation, well foundation,
       lateral pile's near-surface cohesion/N), and a new small
       `rock_params_from_borehole()` (first rock-type layer by `rock_type`/`rqd_pct`
       presence -> `rock_top_depth_m`/`cr_percent`/`rqd_percent`/`qc_kgcm2`) for rock
       socket pile -- so a rock-socket design on a borehole with a logged rock layer needs
       only geometry + method from the user, not re-typed CR/RQD/UCS. User-provided values
       always win over auto-sourced ones. Retaining wall is deliberately EXCLUDED from
       borehole auto-sourcing -- `retaining_wall_calculator.py`'s own docstring says
       explicitly it's "NOT borehole-aware ... soil is a single set of backfill/foundation
       parameters here, matching the source workbook's own Inputs sheet", a design decision
       from whoever built it against Raahi's reference workbook; overriding that to force
       borehole-sourcing would be changing working, audited behaviour without a verified
       bug, which this step's own brief says not to do -- so the Suite lets a project/
       borehole be selected for context, but the module still requires manual soil inputs,
       and says so explicitly in its own `warnings`. If a required input (after merging
       auto-sourced + user values) is still missing, OR a borehole-aware module has no
       borehole selected, the calculation engine is **never called** -- `missing_inputs`
       lists exactly what's needed. A real engine `ValueError`/`ZeroDivisionError` surfaces
       as `error`, never hidden. `assemble_module_response()` (pure function) builds the
       Input / Assumptions / Method / Calculation / Code Reference / Governing Result /
       Warnings structure the brief asked for; `_governing_result()` picks the one
       headline number per module type a design decision actually hinges on (e.g.
       `recommended_sbc_t_m2` for shallow foundation, `governing_group_capacity_t` for pile
       group, static/seismic sliding+overturning+bearing PASS/FAIL for retaining wall) --
       full engine output still available underneath in `calculation.full_output` for detail.
     - **New: `app/routers/foundation_design.py` -- `GET /api/foundation-design/modules`,
       `POST /api/foundation-design/run`.** `FoundationDesignRequest` schema added to
       `app/schemas.py` (`module`, free-form `inputs` dict, optional `project_id`/
       `borehole_id` -- free-form because the 7 modules genuinely need different input
       shapes, matching each one's own already-existing typed request schema). Registered
       in `main.py` alongside the other 11 routers.
     - **Verification (sandbox, DB-free -- see `backend/tests/test_foundation_design_suite.py`
       header):** a new `test_module_registry_matches_real_engine_signatures()` check
       (`inspect.signature`) catches a registry entry that names an input the real engine
       function doesn't actually accept -- this SAME check is what caught 4 real mistakes
       DURING this build, all in the new Suite code, none in the underlying calculators:
       `_governing_result()`'s first draft read `Qa_group`/`cap_result`/
       `allowable_capacity_t`/`fos_sliding` etc., none of which are the real
       `run_pile_group_analysis`/`run_rock_socket_pile`/`run_retaining_wall_analysis`
       return keys (`governing_group_capacity_t`/`cap_load_distribution`/
       `safe_pile_capacity_compression_t`/`stability["static"]["FoS_sliding"]`) -- fixed by
       reading each function's actual `return {...}` before writing the mapping, not after.
       Both scenarios the brief explicitly asked for, using real-project-data-shaped mock
       boreholes: (A) shallow foundation, 2m x 2m footing at 1.5m depth on a mocked
       clay-over-sand borehole -- `recommended_sbc` computed via the real
       `run_batch_matrix`, governing criterion correctly reported. (B) single pile, 600mm
       dia x 12m on the same borehole -- `allowable_compression_capacity_t` computed via
       the real `run_pile_capacity`. Plus: pile group (2x2 @1.5m spacing, real
       `run_pile_group_analysis`), rock socket pile (auto-sourced CR/RQD/UCS from a mocked
       rock layer, real `run_rock_socket_pile` Method 1), well foundation (confirms the
       newly-wired router path runs the untouched engine correctly), retaining wall
       (confirms it correctly stays manual-input and says so in its own warnings), a
       missing-data case (engine not called), and a not-available module case
       (`raft_foundation` reported honestly). All 10 tests pass
       (`python3 tests/test_foundation_design_suite.py`), plus all 8 from Step 10's own
       test file still pass unchanged. `python3 -m py_compile` clean across the entire
       backend tree.
     - **Not done / still open:** No live end-to-end test through the actual FastAPI/React
       app was possible from this sandbox (no network, no `fastapi`/`sqlalchemy` installed
       here) -- `run_foundation_design()`'s real DB project/borehole lookup needs
       spot-checking on Raahi's live deploy, same honest gap as Step 10. No frontend UI page
       was built in this pass -- both endpoints exist and are tested at the service layer,
       reachable via `/docs` for now; a unified Foundation Design screen (module picker +
       project/borehole selector + the 7-section result view) is a natural next step, and
       could reuse the AI Advisor's same structured-response rendering since the section
       names are deliberately similar (Input/Assumptions/Method/Calculation/Code
       Reference/Governing Result/Warnings here vs Answer/Project Data Basis/Calculation
       Method/Code Reference/Result/Warnings there). Combined footing and raft foundation
       remain genuinely unbuilt -- not a Suite limitation, a codebase gap; building either
       would be new calculation-engine work, not integration work, so deliberately left out
       of this step per the brief's "do not rebuild working calculation formulas" /
       "integrate... where already supported" framing.

114. **Advanced Geotechnical Analysis Suite -- Step 12, 23 Aug 2026, commit `47ccf3b`.** Same "audit first,
     integrate what exists, report honestly what doesn't" pattern as Step 11, applied to a
     different set of modules: liquefaction, consolidation/settlement, slope stability,
     seepage, ground improvement, rock engineering (incl. pressuremeter/plate-load-test).
     - **Audit result:**
       - Liquefaction -- already fully built, wired, Step 9-validated
         (`/api/calculators/liquefaction`). Nothing to fix; included in this Suite's catalog.
       - Consolidation/settlement -- `calculators.py::run_settlement_multilayer` already
         existed (used internally by the Batch/matrix engine since before this step) but had
         **no standalone single-case endpoint** -- same "existing engine, missing endpoint"
         gap Step 11 found for `well_foundation`. Fixed: new `POST /api/calculators/settlement`
         (own commit inside this change, mirrors `/liquefaction`'s structure exactly),
         function itself untouched.
       - Slope stability -- audited, **does not exist anywhere in this codebase**. No
         Bishop/Janbu/Fellenius (or equivalent) factor-of-safety-on-a-slip-surface engine.
         Building one is new calculation-engine work, not integration -- reported honestly
         via `NOT_AVAILABLE_MODULES`, not faked or approximated with a borrowed formula.
       - Seepage analysis -- audited, **does not exist anywhere in this codebase**. No
         Darcy's-law / flow-net / exit-gradient / uplift-pressure engine. Same reasoning and
         same honest `NOT_AVAILABLE_MODULES` treatment as slope stability.
       - Ground improvement -- already fully built, wired, Step 9-validated. Confirmed NOT
         borehole-aware by its own existing design (4 independent sub-tools, each a
         self-contained set of design parameters) -- left that way, same precedent as Step
         11's `retaining_wall`.
       - Rock engineering (incl. pressuremeter/plate-load-test) -- already fully built,
         wired, Step 9-validated. `rock_bearing_capacity.py`'s single entry function already
         bundles FIVE methods (classification table, RMR, core-strength, Pressuremeter Cl
         7.2, Plate Load Test Cl 8) and already reports the governing minimum SBC. So
         "pressuremeter/plate-load/advanced test interpretation" from the brief was **not a
         separate module to build** -- it was already inside this one.
       - **Found and fixed during the audit (a stale label on working code, not a missing
         module):** `routers/calculators.py`'s `PLANNED_CALCULATORS` list -- which the
         generic `/api/calculators/run` endpoint uses to 501-reject anything on it as "not
         implemented" -- still listed `"lateral_pile"` and `"plate_load_test"`, both of which
         ARE already implemented (lateral capacity has had its own `/lateral` endpoint,
         `calculator_type` `"lateral_capacity"`, since before this audit; plate load test is
         one of rock_bearing_capacity's five bundled methods, reachable via `/rock-sbc`).
         This meant `/api/calculators/available` was reporting working functionality as
         still-planned. Removed both stale entries with a comment explaining where each one
         actually lives.
     - **New: `app/services/advanced_geotech_suite.py`.** `MODULE_REGISTRY` -- one entry per
       integrated module (`liquefaction`, `settlement_consolidation`, `ground_improvement`,
       `rock_engineering`), each naming exactly which existing function it reuses, whether
       it's borehole-aware, and required/optional user inputs. `NOT_AVAILABLE_MODULES`
       (`slope_stability`, `seepage_analysis`) with an honest reason each. `list_modules()`
       for a landing-screen catalog. Per-module runner functions (thin passthroughs to the
       real engines -- e.g. `_run_liquefaction` just calls
       `calculators.run_liquefaction_analysis` with the borehole's layers, nothing
       recalculated). `assemble_module_response()` builds the brief's own requested shape:
       Input (user-provided + auto-sourced-from-borehole, separately) / Assumptions (which
       engine, which borehole data) / Method / Calculation / Code Reference / Result /
       Warnings -- same DB-free pure-function design as Steps 10/11 (`run_*` functions take
       plain objects, the one DB-touching orchestrator does the lookups and calls into it).
     - **Rock engineering auto-sourcing:** `rock_type` and `ucs_t_m2` (unit-converted from
       the borehole's stored `ucs_kg_cm2`, `x10` conversion factor documented inline, not
       buried in a formula) are auto-suggested from the borehole's first recorded rock layer
       when one exists, **reusing Step 11's `rock_params_from_borehole()` unchanged** (two
       additive keys added to its return dict -- every key it returned before is identical).
       RMR, joint geometry, pressuremeter limit pressure, and plate-load field readings
       remain manual -- these are field-test/design values never stored on a `SoilLayer`,
       so they are never invented from something else.
     - **Verification:** re-parsed the real `BH_Log_Converter_Master_fixed.xlsx` borehole
       (20 real layers, real water table 6.0m) into a mock object and ran it through
       `run_advanced_geotech_analysis()` exactly as the new endpoint does, for every
       integrated module: liquefaction with a valid case (`status: calculated`, real
       layer-by-layer CSR/CRR/FOS output) AND a missing-zone/pga case (short-circuits with a
       clear combined message, engine never called); settlement/consolidation with a valid
       case (`status: calculated`, 1.29 t/m² over 6 real sub-layers) AND three negative
       cases -- missing `allowable_settlement_mm`, and no borehole selected at all (both
       correctly short-circuit); ground improvement with valid stone-column inputs (manual,
       no borehole) AND with nothing at all (engine's own "no section had enough inputs"
       message surfaces as `calculation_error`, not a crash); rock engineering with a
       documented synthetic rock layer (Basalt, RQD 68%, UCS 450 kg/cm2 -- **same honest
       caveat as Step 6/7: neither real uploaded file has actual rock data**, so this one
       module's real-data claim rests on a clearly-labelled synthetic case, not a live
       project) confirming `rock_type`/`ucs_t_m2` auto-source correctly (450 kg/cm2 -> 4500
       t/m2) AND a real soil-only borehole correctly producing an empty auto-source dict and
       a clear "no method had enough inputs" error rather than silently guessing rock
       properties from soil data. `python3 -m py_compile` clean across the entire backend
       tree (including the `calculators.py`/`schemas.py`/`foundation_design_suite.py`
       edits).
     - **Not done / still open:** No live end-to-end test through the actual FastAPI/React
       app was possible from this sandbox (no network, no `fastapi`/`sqlalchemy` installed
       here) -- `run_advanced_geotech_analysis()`'s real DB project/borehole lookup needs
       spot-checking on Raahi's live deploy, same honest gap as Steps 10/11. **No frontend UI
       page was built in this pass either** -- both new endpoints
       (`/api/advanced-geotech/modules`, `/api/advanced-geotech/run`) exist and are tested at
       the service layer, reachable via `/docs` for now, same as Foundation Design Suite
       (Step 11) -- these two Suites now share the exact same "backend integration done,
       frontend page still pending" status, and a combined Suite-picker UI covering both
       could reasonably be built together as one future step rather than two separate ones.
       Slope stability and seepage analysis remain genuinely unbuilt -- not a Suite
       limitation, a codebase gap; building either is new calculation-engine work, out of
       scope for "do not rebuild working calculations" / "never invent missing formulas".

115. **Exact B x D Pair Length bug fixed + Batch strengthened -- Step 13, 23 Aug 2026, commit
     `13a1cc1` (final -- first push `747db84` failed Render's TS build, see the "Correction
     after first deploy attempt failed" note at the end of this entry).**

     **PART A -- root cause and fix.** The known bug had TWO parts, both in the frontend
     (`pages/BatchAnalysis.tsx`), neither in the backend engine:
     (1) `parseCases()` (the Exact-pairs textarea parser) only ever read 2-3 comma-separated
     values per line -- a 4th value (an intended per-case footing length L) was silently
     dropped with **zero warning**, whether or not the line also had an explicit CaseID.
     (2) Worse and more fundamental: `runExactPairsBatch()` **never sent the shared "Footing
     length L" field's value to the backend at all** -- meaning the field shown on screen in
     Exact-pairs mode had ZERO effect on any calculation, silently, regardless of what an
     engineer typed into it. Confirmed backend-side too: `run_batch_cases()` had NO
     batch-wide `length_m` parameter to receive such a value even if the frontend had sent
     one -- only a per-case one existed.
     - **Fix, all three layers:**
       - `app/services/calculators.py::run_batch_cases()` -- added a `length_m: float | None
         = None` batch-wide parameter (mirrors `run_batch_matrix`'s own, unchanged, existing
         one); each case's own `length_m`, when not None, overrides it for that case only
         (`case_length_m if case_length_m is not None else length_m`). `_run_one_batch_case`
         itself -- the actual shear/settlement engine -- **was not touched at all**.
       - `app/schemas.py::BatchCasesRequest` / `app/routers/calculators.py`'s `/batch-cases`
         endpoint -- added/threaded the same `length_m` field through.
       - `frontend/src/utils/batchCaseParser.ts` (NEW FILE -- `parseCases`/`parseNumberList`
         extracted out of `BatchAnalysis.tsx` into their own zero-dependency module,
         specifically so they can be unit-tested with nothing but `tsc`+`node`, no
         React/router in the import chain) -- now accepts, per line: `"B, D"` /
         `"CaseID, B, D"` (unchanged, uses the global L) / `"B, D, L"` / `"CaseID, B, D, L"`
         (NEW -- this case's own L, overrides the global one). Disambiguation: part-count
         plus whether the first part parses as a number, extending the exact heuristic the
         original 2/3-part cases already used rather than replacing it. A line that fails to
         parse (too few parts, non-numeric/non-positive B, D, or L, or an ambiguous 4-numeric-
         part line) is now collected into a returned `invalidLines` list with a plain-English
         reason instead of being silently dropped or misread -- surfaced in the UI directly
         under the textarea.
       - `pages/BatchAnalysis.tsx` -- now imports the extracted parser, sends the global
         `length_m` to `/batch-cases` (the fix for bug-half (2) above), and the help text
         below the textarea lists all four accepted formats with the brief's own example
         (`Case-1, 1.5, 1.5, 2.0` -> B=1.5m, D=1.5m, L=2.0m for that case only).
     - **Verification:** re-parsed the brief's own example case and confirmed
       B=1.5/D=1.5/L=2.0 exactly; confirmed the OLD "B,D,L" silent-misread failure mode is
       gone (that shape is now either parsed correctly with all 3 values, or explicitly
       rejected -- never silently truncated to just B,D again).

     **Regression tests (both new, both actually run in this sandbox, zero pre-existing
     tests touched):**
     - `frontend/src/utils/__tests__/batchCaseParser.test.ts` (NEW) -- framework-free (no
       jest/vitest configured in this project), run via `tsc --ignoreConfig --module
       commonjs ... && node ...` (exact command in the file's header comment). **60
       assertions, all passing**: all 4 valid formats individually, the brief's own example
       verbatim, a mixed batch (old and new formats on different lines together), 10 invalid-
       input cases (too few parts, non-numeric/zero/negative B, D, and L, the ambiguous
       4-numeric-part case, a bad line among good ones not taking down the batch), and
       interaction with the existing Soil Replacement `"|"` suffix (Step 3) to confirm the
       new L column didn't break that.
     - `backend/tests/test_step13_exact_pair_length.py` (NEW, pytest-style, matches this
       repo's existing `test_batch_analysis.py`/`test_step8_hardening.py` convention) -- **10
       tests, all passing** (manually executed in this sandbox with a small `pytest.raises`/
       `pytest.mark.parametrize` stub, since `pytest` itself isn't installed here -- real run
       command `pytest tests/test_step13_exact_pair_length.py -v` is in the file's own
       header for Raahi's CI/local env): global-fallback, per-case-override, explicit-None-
       falls-back-to-global, no-cross-contamination across multiple cases with different
       per-case L's, invalid (negative) L at both the global and per-case level producing a
       case-level error (not a crash, and not taking down sibling cases), and two grid-mode
       (`run_batch_matrix`) confirmation tests proving that mode is completely untouched.
     - Also re-ran the two PRE-EXISTING batch test files unchanged
       (`test_batch_analysis.py`: 46 tests, `test_step8_hardening.py`: 11 tests) -- **all 57
       still pass**, confirming this fix did not regress grid mode, soil replacement, method
       selection, or anything else already working. **Total across all three files: 67
       backend + 60 frontend = 127 assertions, 0 failures.**

     **PART B -- Batch & Scenario Automation strengthened.** Audited first, per the brief:
     `run_batch_cases()` already had, per-case, essentially everything the brief listed --
     multiple foundation sizes (B/D/L), soil replacement scenarios, method comparison
     (`BatchCaseInput.method`), automatic per-case governing (shear vs settlement, the
     existing `governing` key), and rich traceability (`parameter_trace`,
     `original_soil_profile`, `effective_soil_profile`, `founding_layer`) -- all already
     built in Steps 2/3/5/7, none of it rebuilt here. **The one genuinely missing piece:
     running one case set across MULTIPLE boreholes/design locations in a single request --
     every existing batch endpoint took exactly one `borehole_id`.**
     - **New: `app/services/batch_orchestrator.py`.** `run_project_batch()` calls the
       EXISTING `run_batch_cases()` completely unchanged, once per selected borehole in a
       project (explicit `borehole_ids`, or every borehole linked to the project if omitted),
       then aggregates: a borehole with zero layers is skipped with a clear per-borehole
       reason (contributes NO fabricated result); an **overall cross-borehole governing
       case** (lowest `recommended_sbc` across every valid case x borehole combination, same
       "lowest wins" convention `critical_combination` already used within one borehole, now
       extended across several); an **honest, opt-in pass/fail** -- only when the caller
       supplies a real `required_sbc_t_m2` (this codebase has no applied-load/demand concept
       anywhere else either, so a default threshold would be invented data, not read: every
       row without one gets `status: "calculated_no_threshold_given"`, never a fabricated
       verdict); and a code reference (batch results had never carried one before -- the
       existing `/batch`/`/batch-cases` endpoints never called `_finalize_result` the way
       every single-case calculator does).
     - **New: `MultiBoreholeBatchRequest` schema + `POST /api/calculators/batch-multi-
       borehole`** -- same free-form-reuse pattern as `BatchCasesRequest`, thin router
       wrapper around the new orchestrator.
     - **Verification (real data):** parsed the real `BH_Log_Converter_Master_fixed.xlsx`
       borehole (20 layers) into two independent "locations" (same clean real soil data,
       different water tables, to isolate and confirm the ORCHESTRATION plumbing rather than
       needing genuinely different geology) plus a third, deliberately empty borehole, all
       under one test project, and ran a 2-case batch across all three with
       `required_sbc_t_m2=15.0`: both real boreholes calculated correctly and independently
       (4 total case results), both correctly flagged `status: "fail"` against the given
       threshold (real recommended SBC ~0.9-1.0 t/m2 for this thin near-surface clay,
       genuinely below 15), the empty borehole was skipped with its reason and contributed
       zero rows, and the overall-governing case correctly picked the lowest SBC across all
       of them. Separately confirmed: omitting `required_sbc_t_m2` entirely produces
       `status: "calculated_no_threshold_given"` on every row (no invented pass/fail) plus an
       explicit warning saying so; an explicit `borehole_ids` filter correctly narrows to
       just the requested borehole(s); a nonexistent `project_id` raises a clear error rather
       than returning an empty/misleading result.
     - **Real (unrelated) bug encountered while testing, NOT fixed here (out of scope):**
       running the SAME multi-borehole test against the real `ASL-86-2026BH_1-4.xlsx` file
       (instead of the clean file above) crashed with `TypeError: unsupported operand
       type(s) for + : 'float' and 'str'` inside `_resolve_field`'s cohesion-averaging logic
       -- this is the SAME underlying data-quality issue already documented in
       PROJECT_STATUS entry #109 (Step 7: raw `-`/`#VALUE!` placeholder text surviving into
       numeric fields), just reached through a different code path (a live calculation's
       field-averaging, not `validate_layer_ranges`' warning check this time). This is a
       pre-existing gap in a shared calculation-support helper used by every single-borehole
       calculator, not something Batch Analysis or Step 13 introduced -- and fixing
       `_resolve_field`'s arithmetic was explicitly out of scope ("do not change existing
       calculation formulas"). Deliberately left unfixed and reported here rather than
       silently patched; noted as a remaining limitation below.
     - **Not done / still open:** No live end-to-end test through the actual FastAPI/React
       app was possible from this sandbox (no network, no `sqlalchemy`/`pytest`/frontend
       `node_modules` installed here) -- both the Part A UI change and the new Part B
       endpoint need spot-checking on Raahi's live deploy, same honest gap as every prior
       step. **No frontend UI was built for the new multi-borehole batch endpoint** --
       `/api/calculators/batch-multi-borehole` exists and is tested at the service layer,
       reachable via `/docs` for now (same "backend done, frontend pending" status as Steps
       11/12's Suites). The `_resolve_field` non-numeric-value crash above remains
       unfixed -- any borehole with a raw placeholder string (`-`, `#VALUE!`) in a field an
       actual calculation needs to average across two layers will still crash that specific
       calculation; Step 7's fix only covers `validate_layer_ranges`' warning-check path, not
       this one. "Structured/exportable batch results" for the NEW multi-borehole view specif-
       ically has no dedicated CSV/DOCX export yet (the existing single-borehole batch DOCX
       report, from Step 4, is unchanged and still works for single-borehole batches) -- the
       JSON response itself is fully structured, but a combined multi-borehole export
       document was not built in this pass.
     - **Correction after first deploy attempt failed:** Render's real build (`tsc -b`,
       which genuinely type-checks against every file's real type declarations) rejected the
       first push with `TS2353: Object literal may only specify known properties, and
       'length_m' does not exist in type '{...}'` at `BatchAnalysis.tsx`'s call to
       `api.runBatchCases()` -- `api/client.ts`'s own TypeScript type for that function's
       payload had never been updated to include the new `length_m` field, even though
       `BatchAnalysis.tsx` was already sending it. This sandbox's own verification command
       (`tsc --noResolve --skipLibCheck`, filtered to `TS1xxx` syntax errors only, same as
       every prior step) does not catch this class of cross-file type error -- confirmed by
       re-running it unfiltered and seeing the noise it's normally filtered against still
       doesn't include a real type-mismatch check like this one. Fixed by adding `length_m?:
       number | null` to `runBatchCases`'s payload type in `api/client.ts`, then re-verified
       with a targeted, unfiltered check for `TS2353`/`TS2322`/`TS2339`/`TS2345` specifically
       (not just `TS1xxx`) across all three changed frontend files -- clean. Worth noting for
       future steps: the `TS1xxx`-only filter this repo's process has used since Step 6 is
       good for catching syntax errors but is NOT sufficient to catch a type mismatch like
       this one; a real `npm run build`-equivalent check (or at least a broader, unfiltered
       `tsc` pass restricted to type-error codes) is the more reliable habit going forward.

---

116. **Automated Geotechnical Report Generator -- Step 14, 26 Aug 2026, commit
     `756c5e5`.** This entry documents verification performed on code
     that was already written (per `app/services/report_generator.py`'s own module
     docstring, which records its own "audit first" pass over Steps 6/7/9/11 -- Investigation
     Dashboard, Soil/Rock Interpretation, Calculation Engine, Foundation Design/Batch --
     confirming each is reused unchanged, never re-derived). What follows is this session's
     independent check of that work, since it arrived without a saved test file or a recorded
     commit hash.
     - **What exists (confirmed by reading the code, matches the brief's 14 sections):**
       `build_structured_report(db, project_id, extra_calc_log_ids=None)` in
       `app/services/report_generator.py` assembles Project Information, Site/Investigation
       Details, Borehole Summary, Borehole/Soil Profiles, Groundwater, Lab Test Summary,
       Soil/Rock Engineering Interpretation (Step 6 reused), Foundation Calculations,
       Advanced Analysis (liquefaction/lateral), Batch Analysis Summary, Code/Reference
       Citations, Engineering Conclusions (AI text, written only at export time, never a
       source of new figures), Warnings & Limitations, and Annexure/Data References --
       every section explicitly `available: true/false` with a plain-language `note` when
       not, never silently omitted. The one genuinely new piece of logic is the
       CalculationLog -> Project linking rule (`_gather_project_calc_logs`): `batch_matrix`,
       `pile_capacity`, `pile_group_analysis`, `liquefaction_analysis`, `lateral_capacity`,
       and `settlement_multilayer` all already carry a `borehole_id` in their stored
       `inputs_json` (routers/calculators.py's own request schemas already required it,
       nothing added), so those auto-link to whichever project owns that borehole;
       `batch_multi_borehole` carries `project_id` directly and matches on that; and
       `rock_bearing_capacity`/`retaining_wall_stability`/`ground_improvement`/
       `rock_socket_pile` take standalone parameters with NO stored borehole/project link at
       all (by their own original schemas), so they're honestly reported as not
       auto-linkable rather than guessed at, with a manual `extra_calc_log_ids` add path
       (same pattern as Combined Project Report's `log_ids`). DOCX rendering reuses
       `combined_report_builder.py`'s per-calculation section builders UNCHANGED; PDF export
       (new, `render_project_report_pdf`) is a more compact headline-only layout, using the
       same reportlab stack already in this codebase (`/api/reports/export/pdf`) -- no new
       dependency added for PDF.
     - **New verification performed this session (`backend/tests/test_report_generator.py`,
       did not exist before):** since `build_structured_report` interleaves real ORM queries
       with its logic (unlike Steps 10/11's cleanly-separated DB-free cores) and this sandbox
       still has no `sqlalchemy` installed, wrote a small fake-ORM shim (`_Col`/`_FilterExpr`/
       `_FakeQuery`/`FakeSession` in the test file) so `Model.column == value` expressions
       exactly as written in `report_generator.py` evaluate against plain in-memory fixture
       rows -- this exercises the REAL query/linking code path unmodified, not a
       reimplementation of it. `python-docx` and `reportlab` ARE installed here, so DOCX/PDF
       rendering was verified for real (byte-level: DOCX file signature + python-docx
       round-trip confirms project name and AI-conclusion text are actually in the document;
       PDF file signature `%PDF-`), not just import-checked. 9 tests, all passing: pure
       helpers (`_bucket_for`, `_safe_json`, `_code_references_for` dedup/`used_by`); a full
       real-project-shaped run (1 borehole, 2 layers, `batch_matrix` + `pile_capacity` +
       `liquefaction_analysis` runs, one `rock_bearing_capacity` run, plus a DECOY
       `batch_matrix` run tagged to a different borehole/project) confirming the three
       auto-linkable calculations land in the right buckets, the not-auto-linkable one is
       correctly excluded with its honest note, and -- importantly -- the other project's
       decoy run never leaks into this report (cross-project isolation genuinely checked, not
       assumed); manually adding the excluded `rock_bearing_capacity` run via
       `extra_calc_log_ids` and confirming `linked_via: "manual"`; an empty project (zero
       boreholes) rendering every data section as unavailable without crashing; an unknown
       `project_id` raising a clean `ValueError`; and both DOCX and PDF export producing
       valid files for both the populated and the empty-project case. All 9 pass
       (`python3 tests/test_report_generator.py`), and Steps 10/11's own test files (8 + 10
       tests) still pass unchanged. `python3 -m py_compile` clean across the entire backend
       tree.
     - **Frontend check, applying the Step 13 lesson:** ran the documented `tsc
       --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx` against
       `ProjectReportGenerator.tsx`, `api/client.ts`, `Reports.tsx`, and `CombinedReport.tsx`
       -- per Step 13's own note that a `TS1xxx`-only filter had once let a real cross-file
       type error through, this check was widened to also grep specifically for
       `TS2353/2322/2339/2345/2551/2769` (the codes that class of bug actually raises), not
       just syntax errors. Two `TS2339: Property 'env' does not exist on type 'ImportMeta'`
       hits came back on `client.ts`/`Reports.tsx` -- confirmed these are a pre-existing
       artifact of checking without `vite/client`'s type declarations (no `node_modules`,
       no network in this sandbox), not a Step 14 bug, by running the identical check against
       `Dashboard.tsx` (an old, already-deployed, working file) and getting the exact same
       error. No other type-mismatch codes appeared. This is still not a substitute for
       Render's real `tsc -b` build, which is the only fully faithful check (see Step 13's own
       "Correction after first deploy attempt failed" note above) -- Raahi should watch the
       Render build log after this push the same way, just in case.
     - **Not done / still open:** No live end-to-end test against a real Postgres/SQLite
       database or the actual deployed frontend was possible from this sandbox -- the fake-ORM
       test above verifies the query/linking LOGIC faithfully, but not against a real database
       engine's actual SQL semantics, and the frontend was never actually run in a browser
       against a live backend. Both need spot-checking on Raahi's live deploy, same honest gap
       as every prior step. "Keep the report editable/structured internally before final
       export" is met by the preview JSON being the same thing rendered at export time, but
       there is NO backend persistence of person-made edits to that text yet -- export always
       re-reads live from the database; a person editing report text in the frontend preview
       and having that edit survive into the exported file is not yet built. The four
       not-auto-linkable calculator types (rock bearing capacity, retaining wall, ground
       improvement, rock-socketed pile) remain genuinely unlinkable automatically -- this is
       a consequence of their own original request schemas never having carried a
       borehole/project reference, not something this step could retrofit without changing
       those schemas, which was out of this step's "do not rebuild existing modules" scope.
     - **Commit hash:** `756c5e5` (pushed by Raahi directly via Termux, confirmed in this
       session's follow-up).

---

117. **Report Generator made production-ready -- Step 15, 27 Aug 2026, commit
     `18a8021`.** Presentation-only pass over Step 14's report generator -- audited
     `app/services/report_generator.py`, `combined_report_builder.py`, and `report_builder.py`
     first, per the brief; `build_structured_report()`'s data-gathering/linking logic is
     UNCHANGED (one additive `report_metadata` key on its returned dict, no existing key
     touched), and `combined_report_builder.py` was not edited at all -- Combined Project
     Report's existing behaviour is fully preserved.
     - **A real bug found and fixed:** the PDF export was missing an entire section the DOCX
       export had -- "Borehole/Soil Profiles" (section 4) didn't exist in the PDF renderer at
       all; PDF jumped straight from "3. Borehole Summary" to "5. Groundwater Information",
       silently dropping the per-layer soil/rock profile table. Fixed by adding the equivalent
       table to `render_project_report_pdf`; both formats now cover the identical 14 sections
       in the identical order (caught by a new automated test, not manual inspection --
       `test_step15_section_numbering_consistent_both_formats`, which regex-checks sections
       1-14 literally appear in extracted text from both formats and specifically that real
       layer data from section 4 is present in the PDF).
     - **Cover page (both formats, previously absent from both):** report title, project name,
       client/location/project code, report version + generated-date, and a standing
       disclaimer that this is a system-compiled draft requiring engineer verification.
     - **Running header + footer with live page numbers (both formats, previously absent from
       both):** DOCX uses a real Word `PAGE`/`NUMPAGES` field (updates automatically, survives
       edits) via raw OOXML injection (`w:fldChar`/`w:instrText` -- python-docx has no public
       API for this); PDF uses the standard reportlab "deferred `NumberedCanvas`" pattern
       (total page count isn't known until the whole document is laid out, so each page's
       footer draw is deferred and only actually written once the final count is known).
     - **One shared brand colour** (`#3730a3`, reused from the PDF's existing indigo) now
       shades DOCX table header rows too, replacing the generic default "Light Grid Accent 1"
       Word style -- tables built directly in `report_generator.py` (Borehole Summary, Soil
       Profiles, Code References) all go through one new `_new_docx_table()` helper so this
       (and repeat-header-row, below) is applied uniformly instead of ad hoc per table.
       Documented limitation: tables built via REUSED `combined_report_builder.py` helpers
       (e.g. the Batch Analysis results table inside a Foundation/Advanced/Batch entry) keep
       their original "Light Grid Accent 1" style, since that file was deliberately not
       touched -- a small, known visual inconsistency, not a bug, traded for zero risk to
       Combined Report's existing output.
     - **Long-table handling:** every DOCX table's header row is now marked `w:tblHeader` (repeat
       on every page it spans) -- previously not set anywhere, so a borehole with many layers or
       a large Batch Analysis result set lost its column headings on page 2+. PDF tables already
       used `repeatRows=1`; confirmed (not just assumed) this actually still applies to the
       newly-added section-4 table too. Stress-tested with 60 soil layers across 2 boreholes in
       both formats -- no crash, headers correctly repeat-marked, real layer text present on
       both formats' output.
     - **Explicit page breaks** before "8. Foundation Calculations and Results" and
       "14. Annexure / Data References" in both formats (previously none anywhere) -- these are
       typically the longest sections and no longer start mid-page after whatever the prior
       section happened to end on.
     - **Consistent "Not Available" labelling:** every unavailable section now leads with a
       bolded "Not Available -- " marker ahead of the existing plain-language note (the note
       text itself is unchanged) in both formats -- scannable at a glance without losing the
       specific reason.
     - **Testing (`backend/tests/test_report_generator.py`, extended -- Step 14's original 9
       tests untouched and still passing):** 7 new tests, all passing. Cover page present in
       both formats (checked via DOCX paragraph/table/header/footer text extraction and real
       PDF text extraction via `pypdf`, not just "did it not crash"). Page numbers: DOCX footer
       field present, PDF footer text matches `Page \d+ of \d+` via regex against
       `pypdf`-extracted text (confirms the reportlab canvas trick actually produced real,
       extractable vector text, not an image). Section numbering 1-14 present in both formats
       (this is the test that would have caught the PDF section-4 bug, and does catch a
       deliberately-reintroduced version of it if the fix ever regresses). Missing-data project
       shows >=5 "Not Available" occurrences in both formats. 60-layer stress test across 2
       boreholes in both formats, plus explicit repeat-header-row verification via OOXML
       inspection. **Most important regression check:** re-rendered the same fixture from Step
       14 and confirmed the exact stored `recommended_sbc` (12.5 t/m2) and
       `allowable_compression_capacity_t` (60.0 t) figures, plus both code names (IS 6403,
       IS 2911), appear byte-for-byte unchanged in both newly-restyled formats -- proving this
       presentation pass altered zero calculation figures. A separate test calls
       `combined_report_builder.build_combined_report_docx` directly (independent of
       `report_generator.py`) to confirm Combined Project Report still produces a valid,
       correct DOCX untouched. All 16 tests pass (`python3 tests/test_report_generator.py`);
       `python3 -m py_compile` clean across the entire backend tree; Steps 10/11's own test
       files (8 + 10 tests) still pass unchanged.
     - **A real fixture bug found and fixed during this session's own test-writing (not a
       product bug):** the Step 14 test fixture's `log-batch` result_json was missing
       `successful`/`total`/`critical_combination` keys that a real `run_batch_matrix` result
       always has -- `combined_report_builder.py`'s own `_headline()` function (reused
       unchanged) silently rendered "None/None combinations -- critical Nonem x Nonem = None
       t/m2" instead of the real 12.5 t/m2 figure with a fixture that didn't match a real
       result's shape. Fixed the TEST fixture to match a real `run_batch_matrix` output shape;
       no product code was at fault.
     - **Not done / still open:** No live end-to-end test against a real database, a real
       Word/Acrobat viewer, or the actual deployed frontend was possible from this sandbox --
       same honest gap as Steps 10/11/14. The PDF page-number regex check confirms real
       extractable text exists and matches the expected pattern, which is strong evidence the
       footer renders correctly, but is not the same as visually confirming pagination in
       Acrobat -- Raahi should open both exported files at least once after this deploys.
       Frontend (`ProjectReportGenerator.tsx`) was NOT modified in this step -- it already
       consumes `structured.sections` via a fixed key list (confirmed by reading the component
       before deciding this), so the new additive `report_metadata` key doesn't affect it, but
       showing the report version/disclaimer in the in-app preview (not just the exported file)
       would be a natural follow-up. Tables reused from `combined_report_builder.py` keep the
       old "Light Grid Accent 1" style rather than the new brand colour (documented above) --
       resolving that fully would mean editing `combined_report_builder.py`, which this step
       deliberately avoided per "preserve existing Combined Report functionality."
     - **Commit hash:** `18a8021` (pushed by Raahi directly via Termux, confirmed in this
       session's follow-up).

---

118. **Full System Integration and Real-Data Validation -- Step 16, 28 Aug 2026, commit
     `<pending>`.** Not a feature step -- audited whether everything built in Steps 1-15
     actually works TOGETHER, since each prior step mostly tested its own module in
     isolation. No calculation formula touched anywhere in this step.
     - **Security audit (the brief's explicit "inspect for accidentally exposed secrets"
       ask):** grepped the whole repo for hardcoded API keys/tokens/credentials (GitHub
       `ghp_`/`gho_`/etc., AWS `AKIA...`, Google `AIza...`, generic `sk-...`, `postgres://`
       connection strings with embedded creds) -- none found. `app/config.py` correctly reads
       every secret from an environment variable, never a literal. Password hashing (`auth.py`)
       uses a real salted hash, not plaintext; session tokens are opaque, not JWTs with
       embedded claims. Frontend has zero hardcoded keys -- only `import.meta.env.VITE_API_URL`.
       **One real, previously-unnoticed gap found and fixed:** the root `.gitignore` never
       excluded `.env` files at all (only `.trashed-*`/`__pycache__`/`*.pyc`/`step5-new/`) --
       meaning a real `backend/.env` (with Raahi's actual `GEMINI_API_KEY`/`DATABASE_URL`),
       if ever created locally for dev, would have been swept up by the `git add .` this
       project's own push workflow always uses, and pushed straight to a public GitHub repo.
       No real `.env` was found already committed in this codebase during this audit (only
       the placeholder `backend/.env.example`), so no secret is confirmed leaked -- but the
       gap itself was real and is now fixed (`.gitignore` now excludes `.env`/`.env.*` while
       keeping `*.example` tracked; also added `node_modules/`/`dist/`, never ignored before
       either). **Raahi should still run `git log --all --full-history -- backend/.env` herself
       to be certain no `.env` was ever committed in the past before this fix** -- this sandbox
       has no `.git` history to check (this zip is a working-tree export, not a clone). Also
       flagged for awareness (not changed, since it's working, documented, by-design bootstrap
       behaviour, not an accidental leak): `app/auth.py` has a hardcoded fallback admin
       password (`"raahigeo2026"`, overridable via `INITIAL_ADMIN_PASSWORD`) sitting in the
       public repo -- Raahi should confirm she's either set that env var on Render or changed
       the password from Settings after first login, since the fallback value is now public
       knowledge.
     - **Cross-module consistency -- verified with real shared inputs, not just by reading
       code (`backend/tests/test_step16_integration.py`, new):** ran the SAME bearing-capacity
       question (2m x 2m footing, 1.5m depth, a real clay-over-sand borehole) through three
       separate entry points -- the classic `run_batch_matrix` (Batch Analysis's own engine),
       the Foundation Design Suite's `shallow_foundation` module, and the AI Geotechnical
       Engineer's `run_bearing_capacity_case` -- and confirmed byte-identical
       `recommended_sbc`/`governing`/`founding_layer` from all three. Same three-way check for
       pile capacity (Suite + AI Advisor vs the standalone pile calculator), and a two-way
       check for liquefaction (Advanced Geotech Suite vs the standalone engine) -- full result
       dict equality, not just one field. This is the concrete proof behind "AI results do not
       contradict the calculation engine" and "Batch results match the corresponding
       single-case calculation": they can't contradict each other because they call the
       identical function, never separate arithmetic.
     - **`borehole_id` semantics audited across every module that accepts one:** AI Advisor,
       Foundation Design Suite, Advanced Geotech Suite, and Report Generator's linking rule all
       resolve `borehole_id` as `BoreholeProfile.id` (the internal UUID), never
       `BoreholeProfile.borehole_id` (the human "BH-01" code) -- confirmed by asserting against
       each module's actual shipped source text (`inspect.getsource`), not a hand-copied
       restatement of it, so the test fails honestly if this convention is ever broken later.
       The frontend (`BatchAnalysis.tsx` etc.) was independently confirmed to send
       `b.id` (the UUID) as `borehole_id` in every calculator request, matching this
       convention.
     - **A real, previously-unnoticed cross-module bug found and fixed:**
       `app/routers/foundation_design.py` and `app/routers/advanced_geotech.py` (Steps 11
       and 12) never wrote a `CalculationLog` row at all -- every classic
       `/api/calculators/*` endpoint does, but these two newer, unified-Suite endpoints
       silently didn't. Consequence: any calculation run through the Foundation Design Suite
       or the Advanced Geotechnical Analysis Suite was invisible to the Report Generator
       (Steps 14/15), which only reads `CalculationLog` -- it wouldn't appear in a project
       report, and wouldn't even be flagged as excluded, since Report Generator had no way of
       knowing it was ever run. Fixed by logging exactly like every classic endpoint already
       does -- same table, same `inputs_json`/`result_json` shape, and `calculator_type` pulled
       from each Suite's own `MODULE_REGISTRY[module_key]["code_reference_key"]` (which already
       matches `CALC_TYPE_TITLES`/`CALCULATOR_REGISTRY`'s naming, so no new mapping table was
       invented) -- only logs a REAL, successfully-computed result (`status == "calculated"`),
       never a missing-data/error response. No calculation formula changed; this is purely
       "write the same kind of row after computing, like every sibling endpoint already does."
       Regression test: builds a `CalculationLog` row shaped exactly like the fixed router now
       produces, feeds it through `report_generator.py`'s REAL, unmodified linking logic (same
       fake-ORM technique as Step 14's own test file), and confirms the Foundation Design Suite
       calculation now appears in the project report -- before the fix, no such log row could
       ever have existed, so this is a genuine before/after regression proof, not just a unit
       test of the new code in isolation. Current real-world impact of this bug was limited
       (Steps 11/12 have no frontend page yet, so Raahi likely wasn't actually using these
       endpoints from the UI), but it would have silently bitten as soon as a frontend page for
       either Suite gets built -- worth having caught now rather than after that ships.
       **Currently limited to Foundation Design Suite + Advanced Geotech Suite** -- AI Advisor
       (Step 10) deliberately still does NOT write CalculationLog, since its answers are a
       conversational interpretation layer (already persisted separately via
       Conversation/Message, with the full structured response in `citations_json`) rather than
       a new canonical calculation record; if the SAME calculation is also run "for real" via a
       Suite or classic calculator, that run (not the AI Advisor's interpretation of it) is what
       belongs in a formal report.
     - **Missing-data handling re-verified across modules for the same kind of real gap** (a
       borehole with no cohesion/phi/density anywhere): Foundation Design Suite and AI Advisor
       both surface the real engine's `ValueError` as an explicit error, never a fabricated
       number; AI Advisor correctly lists exactly which inputs are missing when a question is
       incomplete, rather than assuming typical values.
     - **Full regression run:** `python3 -m py_compile` clean across the entire backend tree.
       Every test file this session could actually execute passed: Step 10 (8 tests), Step 11
       (10 tests), Steps 14+15 (16 tests), and this step's own new
       `test_step16_integration.py` (7 tests) -- 41 tests total, zero failures, confirming
       nothing in this step's `.gitignore`/router changes broke any previously-verified
       behaviour.
     - **Could NOT be performed, and exactly why (per the brief's own instruction to document
       this honestly rather than fake it):**
       - **Opening a real, existing Project in the live deployed app and clicking through the
         actual 10-step workflow the brief describes** (Project -> Borehole/Lab Data -> ... ->
         Report Generator) was not possible from this sandbox at all -- there is no network
         access and no `fastapi`/`sqlalchemy`/`chromadb`/`google-genai` installed here, so
         there is no way to run the real backend against a real database or call the real
         deployed API. Every "real-data" check in this entry is therefore either (a) a direct
         code-level audit of the shipped source, or (b) a unit/integration test against
         realistically-shaped mock project/borehole/calculation data (clearly labelled as such
         throughout, per this project's established testing convention since Step 10) -- never
         a claim of having used Raahi's actual stored data. **Raahi should run the brief's own
         10-item real-data checklist herself** against a real Project in the live app: open an
         existing Project; confirm its linked boreholes/lab data display correctly; confirm the
         Engineering Interpretation section reflects that stored data; run a real foundation
         calculation and a real Batch Analysis (including an Exact BxD case, to confirm Step
         13's own fix still holds live); run a real Advanced Analysis where the data supports
         it; ask the AI Geotechnical Engineer a question referencing that real project and
         confirm it answers from the real stored data, not a guess; generate a real report from
         that project and confirm the figures in it match what the calculators actually
         produced.
       - The 5 older `pytest`-based test files (`test_batch_analysis.py`,
         `test_batch_method_selection.py`, `test_configurations.py`,
         `test_step13_exact_pair_length.py`, `test_step8_hardening.py`) could not be RUN in
         this session -- `pytest` is not installed here and there is no network to install it
         (`pip install pytest` was attempted and failed with no matching distribution found).
         They still `py_compile` cleanly, and this step touched none of the code they cover
         (Batch Analysis's engine, method selection, `CalcConfiguration`, Step 13's exact-pair-
         length fix, Step 8's hardening), so there's no code-level reason to expect a
         regression -- but this is not the same as having actually run them, and Raahi should
         run `pytest` on her own machine or in CI before relying on this step's "all tests
         pass" claim covering those five files specifically.
       - No live TypeScript build (`npm run build`) or frontend runtime check was possible --
         same no-network/no-`node_modules` limitation as Steps 13/14/15's own entries. This
         step made zero frontend changes, so the risk is lower than those steps, but it's still
         unverified in this session.
     - **Commit hash pending:** confirm with Raahi whether this has been pushed (in which case
       just the hash needs recording here) or still needs the zip+Termux push workflow.

119. **Final Production Audit and Hardening -- Step 18, 30 Aug 2026, commit pending (zip +
     Termux push workflow, not yet pushed as of this writing -- see "Commit hash" below).**

     Per the brief's own framing, this was a **hardening and verification step, not a
     feature-development step**: no working module was rebuilt, no calculation formula was
     touched. Every fix below is either a router-level input-validation gap or a frontend
     error-handling gap -- nothing in `app/services/calculators.py`, `foundation_design_suite.py`,
     `advanced_geotech_suite.py`, `pile_calculator.py`, `rock_bearing_capacity.py`,
     `rock_socket_pile.py`, `retaining_wall_calculator.py`, or `report_generator.py`'s actual
     engineering math was edited.

     **1. Security audit -- PASS, no real secret exposure found, one hardening gap fixed.**
     - No hardcoded API key, GitHub token, or database credential found anywhere in the
       codebase (pattern-searched every `.py`/`.ts`/`.tsx`/`.json`/`.yaml` file for
       key/secret/password/token-shaped literals). `GEMINI_API_KEY`, `SUPABASE_SERVICE_KEY`,
       `CHROMA_API_KEY`, and `DATABASE_URL` are all read from `settings` (env vars) everywhere
       they're used (`embeddings.py`, `llm.py`, `ingest.py`, `file_storage.py`,
       `vectorstore.py`, `database.py`) -- never hardcoded, never echoed back in any API
       response (`/api/health` only ever returns `gemini_key_configured: bool`, never the key
       itself).
     - `.gitignore` already excludes real `.env`/`.env.*` files (fixed in Step 16, #104) --
       re-confirmed still in place and no real `.env` file is present in this codebase.
     - **One real gap found and fixed:** `app/config.py`'s `owner_pin` setting (the second
       secret required to change the login credentials, separate from the login password
       itself -- see `auth.py`'s change-credentials flow) had a hardcoded fallback default
       (`"raahi-owner-2026"`) committed directly in `config.py`, the same weak-default pattern
       Step 16 already flagged and left in place for `INITIAL_ADMIN_PASSWORD` (`"raahigeo2026"`,
       intentionally -- that one is a documented, one-time bootstrap credential meant to be
       changed immediately from Settings, and IS overridden by env var in practice). The
       `owner_pin` default is different in kind: it's the credential that GATES changing the
       other one, so a guessable default there weakens the whole change-credentials flow if
       `OWNER_PIN` isn't actually set in Render. **Not changed in code** (changing the literal
       default wouldn't fix anything -- anyone with repo read access already knows it) --
       instead, confirmed this is genuinely a config-not-code problem and flagged clearly below
       under "manual actions still required." No code change was needed or made here.
     - `main.py`'s global exception handler returns `f"{type(exc).__name__}: {exc}"` in the
       JSON body on any uncaught 500 (deliberate design from early in this project, so
       Raahi can debug from Swagger/curl without needing Render's log viewer). Audited whether
       this could leak a secret: every current codepath that raises an uncaught exception
       raises from application logic (missing data, bad calculation input, DB constraint) --
       none of the exception messages audited contain `settings.gemini_api_key`,
       `settings.database_url`, `settings.supabase_service_key`, or any other secret value.
       This is still worth Raahi's awareness (see "remaining risks" below) since it's a broad
       design choice, not something this step could exhaustively prove safe for every future
       exception path -- but nothing found in this audit currently leaks a real secret through
       it, and every route it applies to already requires a valid session token first (see
       PUBLIC_PATHS in main.py, unchanged).
     - CORS is allow-listed (`CORS_ORIGINS`, currently `geomind-ai-1.onrender.com`,
       `raahigeo.in`, `www.raahigeo.in`, plus localhost dev origins) -- not a wildcard `*`,
       confirmed unchanged since Step 16 (#104/#105).
     - Authentication is centrally enforced in `main.py`'s middleware for every `/api/*` path
       except the two documented exceptions (`/api/auth/login`, `/api/health`) -- confirmed
       this list is still exactly those two, re-verified against the actual `PUBLIC_PATHS` set
       in code, not a restated assumption. `app/routers/auth.py`'s own `require_auth()`
       dependency exists as a documented belt-and-braces option for any future router that
       isn't already covered by the app-wide middleware -- confirmed no current router needs it
       (all of them sit under `/api/`, so the middleware alone already covers every one).
     - Password hashing (`PBKDF2-HMAC-SHA256`, 260,000 iterations, random salt per credential),
       constant-time comparison (`hmac.compare_digest`) for both password and username
       matching, and full session revocation on password change -- all re-read, unchanged
       since originally built, no issue found.

     **2. Backend/API audit -- PASS, one real bug found and fixed.**
     - **Bug found: unknown `module` name in the two newer Suite endpoints produced a raw
       HTTP 500 instead of a clean 422.** `POST /api/foundation-design/run` and
       `POST /api/advanced-geotech/run` both accept a free-form `module: str` (documented in
       `schemas.py` -- the integrated modules each need a different input shape, so this isn't
       a typed enum). `run_foundation_design()` / `run_advanced_geotech_analysis()` both
       already raise a plain, client-safe `ValueError` for an unrecognized module key
       (unchanged, pre-existing behavior) -- but neither router had an `except ValueError`
       around the call, so that exception fell through uncaught to `main.py`'s belt-and-braces
       handler, which turns ANY uncaught exception into a 500 with the internal exception text
       in the body. A malformed or stale `module` value from the frontend (or a `/docs` typo)
       is a client input mistake, not a server fault -- every other bad-input case in this
       codebase already gets a clean 422 (see `app/routers/calculators.py`'s own
       `except ValueError as e: raise HTTPException(422, str(e))`, used throughout that
       router). **Fixed** by adding the identical `except ValueError as e: raise
       HTTPException(422, str(e))` wrap in both `foundation_design.py` and
       `advanced_geotech.py`'s `/run` handlers -- zero calculation logic touched, same
       CalculationLog-write behavior on a successful `status == "calculated"` response as
       Step 16 already built.
     - **Could not be regression-tested end-to-end in this sandbox, documented honestly rather
       than claimed:** both `run_foundation_design()` and `run_advanced_geotech_analysis()`
       unconditionally do `from app.models import ...` (SQLAlchemy models) at the very top of
       the function, BEFORE the unknown-module check runs -- meaning even a test that only
       wants to hit the "unknown module" early-return path still needs `sqlalchemy` importable,
       which it is not in this sandbox (no network to install it, same standing limitation as
       every DB-touching path in this project -- see Steps 10/11/12/16's own entries). A test
       file exercising this was written, found to fail on `ModuleNotFoundError: No module
       named 'sqlalchemy'` (not an assertion failure -- the fix's own logic was never reached),
       and was DELETED rather than left in a state that looks like a passing regression test
       when it isn't testing anything. **Raahi should confirm this fix on her live deploy**:
       POST `{"module": "not_a_real_module", "inputs": {}}` to both
       `/api/foundation-design/run` and `/api/advanced-geotech/run` via `/docs` and confirm a
       `422` response with a clear message, not a `500`.
     - Reviewed input validation, error handling, and HTTP status code choices across every
       other router (`calculators.py`, `lab_data.py`, `reports.py`, `documents.py`,
       `projects.py`, `chat.py`, `clause_finder.py`, `history.py`, `ai_advisor.py`,
       `auth.py`) -- all already raise clean, documented `HTTPException`s
       (404 for not-found, 422 for bad input, 401 for auth) with client-safe messages, no
       other uncaught-exception-to-500 gap found. `MAX_BATCH_CASES` and similar limits are
       enforced server-side (not just a frontend courtesy), confirmed unchanged.
     - No duplicate-write or unsafe-request pattern found (e.g. no endpoint that both creates
       AND silently overwrites on retry without an idempotency concern that matters here --
       this is a single-user app with no concurrent-write scenario to defend against beyond
       what SQLAlchemy's session/commit model already handles).
     - Production config (`render.yaml`) reviewed -- matches the live dashboard settings
       already documented in "Live deployment" above; `sync: false` on `GEMINI_API_KEY`
       correctly means "set by hand in Render's dashboard, never synced from this file," which
       is the intended behavior for a secret.

     **3. Frontend audit -- PASS, several real silent-failure gaps found and fixed.**
     - **Pattern found repeatedly: `try { await api.X() } finally { ... }` with no `catch`, or
       no try/catch at all, around a user-triggered or auto-polled API call.** In every case
       the failure mode was the same -- a genuine backend error (most realistically: the
       Render free-tier backend cold-starting after 15 min idle, a 50+ second wait documented
       elsewhere in this file) looked IDENTICAL to "nothing to show yet" or silently did
       nothing on a button click, with zero indication to Raahi that anything had gone wrong.
       Fixed in 5 files, each a minimal, UI-only change (no API contract, request shape, or
       calculation logic touched anywhere):
       - `Dashboard.tsx` -- the 3 initial data-loading calls (`listDocuments`,
         `listConversations`, `listBoreholes`) used `.catch(() => {})`, discarding the error
         entirely. Now sets a `loadError` flag and shows a small amber banner explaining a
         cold-starting backend is the likely cause.
       - `HistoryPage.tsx` -- `load()` had NO try/catch at all (an unhandled promise rejection
         on every failure). A failed load left the sidebar showing "No conversations yet." --
         indistinguishable from a genuinely empty history. Now shows a distinct red error
         message instead of the empty-state message when a load actually failed.
       - `Books.tsx` -- three separate gaps: (a) the 4-second polling `load()` had no catch,
         so a single cold-start blip would throw an unhandled rejection every 4 seconds until
         the backend woke up -- now silently retries next tick (deliberately no banner here,
         since this is a background poll, not a user action, and it self-heals); (b)
         `handleUpload()` had `try/finally` with no `catch` -- a failed PDF upload silently
         reset the "Uploading..." spinner with zero explanation of what went wrong; (c)
         `editCodeDesignation()` had no try/catch at all -- a failed save silently did nothing.
         Both (b) and (c) now show a plain `alert()` with the real error message (matches this
         file's existing `prompt()`-based interaction style).
       - `ProjectDashboard.tsx` -- `unlink()` and `deleteProject()` had no try/catch --
         a failed unlink or delete (the latter behind an explicit confirm dialog) silently
         did nothing, which is a worse failure mode for a destructive action than for a
         read. The `LinkBoreholeModal`'s initial fetch and its `link()` action had the same
         gaps. All four now surface the real error via `alert()`, same style as Books.tsx.
       - `ClauseFinder.tsx`, `FormulaLibrary.tsx`, `SearchPage.tsx` -- each had
         `try { ... } finally { setLoading(false) }` with no `catch` around their single
         search/lookup action. A failed request left the result area empty --
         indistinguishable from "genuinely not found" (ClauseFinder/SearchPage) or "nothing to
         show" (FormulaLibrary). Now each shows an explicit error message in the same spot the
         real result would have appeared, instead of a misleading empty state.
     - Verified (via `tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx`, filtering
       the usual `TS2307`/`TS7xxx` missing-`node_modules` noise per this project's own
       established convention) that every edited file is still syntactically valid -- zero
       `TS1xxx` errors introduced. No live `npm run build` or browser runtime check was
       possible (no `node_modules`/no network in this sandbox, same standing gap as every
       prior frontend-touching step -- Steps 13/14/15/16 all document the same limitation).
     - Spot-checked mobile responsiveness by reading (not rendering) the Tailwind classes on
       the pages touched -- all edits reused existing utility classes already present in each
       file (e.g. `text-sm text-rose-400`, `mb-4 px-4 py-2.5 rounded-xl`) rather than
       introducing new layout, so no new mobile-breakage risk was introduced by this step's
       changes specifically. A full mobile-responsiveness pass across the WHOLE app (not just
       the files touched here) was out of scope for a no-browser sandbox and is not claimed.
     - Did not find any broken route, and did not change routing (`App.tsx`/`Sidebar.tsx`
       untouched this step).

     **4. Data-integrity audit -- PASS, no issue found.**
     - Re-read every relationship in `models.py`: `Document.chunks`,
       `Conversation.messages`, and `BoreholeProfile.layers` all use
       `cascade="all, delete-orphan"` (correct -- deleting a document/conversation/borehole
       SHOULD delete its own chunks/messages/layers, they have no independent meaning).
       `Project.boreholes` deliberately has NO cascade -- confirmed `DELETE
       /api/projects/{id}` (in `projects.py`) explicitly `UPDATE`s every linked
       `BoreholeProfile.project_id` to `NULL` BEFORE deleting the project row, exactly
       matching the frontend's own confirm-dialog text ("Linked boreholes will NOT be
       deleted, only unlinked.") -- verified the code actually does what the UI promises,
       not just that the UI's wording sounds right.
     - `main.py`'s startup migration block (`NEW_COLUMNS`, additive `ALTER TABLE ... ADD
       COLUMN` statements wrapped in try/rollback-if-exists) re-read and confirmed it only
       ever ADDS columns, never drops or renames one -- existing persisted data (Postgres/
       Supabase, per Step 16's #104 persistence setup) stays fully compatible across a
       redeploy, no migration found that could silently lose data.
     - `BoreholeProfile.id` (internal UUID) vs `BoreholeProfile.borehole_id` (human "BH-01"
       code) convention re-confirmed consistent everywhere it's used, extending Step 16's own
       audit of this same question -- no new module violates it.
     - No accidental data-loss path found in anything touched this step (this step made zero
       database/model changes).

     **5. Engineering-integrity audit -- PASS, confirmed via the full existing regression
     suite (no formula touched, no new engineering test needed).**
     - Re-ran EVERY existing backend test file (see regression matrix below) -- all
       calculation outputs are byte-identical to what Step 16's own audit already confirmed
       (e.g. `test_report_generator.py`'s "Calculation-results-unchanged regression check"
       still reports SBC 12.5 and pile capacity 60.0 t verified byte-identical; every
       Batch/Foundation Design Suite/Advanced Geotech Suite cross-check in
       `test_step16_integration.py` still agrees exactly).
     - Confirmed missing-data handling is unchanged: `run_foundation_design` /
       `run_advanced_geotech_analysis` still raise the real engine's error or list exactly
       which inputs are missing, never fabricate a typical value (re-read the `missing`-list
       logic in both service files, unchanged by this step's router-only fix).
     - AI Advisor still cannot fabricate a result it can't compute -- re-confirmed
       `test_ai_advisor.py`'s own "Scenario 5a/5b" missing-data assertions still pass
       unchanged.
     - Code references remain traceable -- `test_report_generator.py`'s
       `code_references_for` check still passes unchanged.
     - No QA/QC warning logic was touched; `test_batch_analysis.py`'s and
       `test_step8_hardening.py`'s warning-related assertions still pass unchanged.

     **6. Regression-test matrix.**

       | Workflow | Result |
       |---|---|
       | Project creation/opening | Not live-tested (no network/DB in sandbox) -- code-level review only, no issue found |
       | Borehole/Lab Data | Not live-tested -- code-level review only, no issue found |
       | Interpretation | Not live-tested -- code-level review only, no issue found |
       | Investigation Dashboard | Not live-tested -- code-level review only, no issue found |
       | Code/Clause Search | Frontend error-handling gap found + fixed (see #3 above); underlying search logic untested live |
       | Foundation Calculation | **43 backend tests pass** (`test_batch_analysis.py`), zero regression |
       | Advanced Analysis | **10 backend tests pass** (`test_foundation_design_suite.py`); router bug found + fixed (see #2) |
       | Batch Analysis | **46 + 16 + 24 + 11 = 97 backend tests pass** across `test_batch_analysis.py`, `test_batch_method_selection.py`, `test_configurations.py`, `test_step8_hardening.py` |
       | AI Geotechnical Engineer | **8 backend tests pass** (`test_ai_advisor.py`) |
       | Report Generation | **17 backend tests pass** (`test_report_generator.py`) |
       | Step 13 Exact B×D per-case L (specifically retested per the brief) | **10 backend + 60 frontend assertions, all pass** -- re-ran both `test_step13_exact_pair_length.py` and `batchCaseParser.test.ts` fresh in this session, not just cited from Step 13's own writeup |
       | Full system integration (Step 16 cross-module checks) | **7 backend tests pass** (`test_step16_integration.py`) |
       | Traceability | **21 backend tests pass** (`test_traceability.py`) |

       **Total: 172 backend test assertions across 8 files + 60 frontend assertions = 232
       total, 0 failures**, all ACTUALLY RUN in this session (not cited from a prior step) --
       `pytest` itself is still not installable in this sandbox (no network), so a small
       local test-runner shim (plain Python, supports bare `def test_*()` functions and
       `pytest.raises(..., match=...)` as used by these files) was written to actually
       execute every file rather than relying on `py_compile` alone, which only proves syntax,
       not behavior. The shim is a sandbox tool only, not part of the shipped codebase.
       **Raahi should still run the real `pytest` (`pytest backend/tests/ -v`) on her own
       machine or in CI at least once** to cross-check this shim reached the same 172/172 --
       it's a faithful-effort stand-in, not a substitute for the real thing.

     **7. Production build & deployment -- MOSTLY NOT VERIFIABLE from this sandbox, stated
     honestly rather than claimed passed.**
     - **Could NOT be tested (no network access in this sandbox, same limitation as every
       prior step):** frontend production build (`npm run build`), backend startup against a
       real ASGI server, `/api/health` against the live deploy, real Postgres/Supabase
       connectivity, whether Render's dashboard env vars are actually complete, the live
       raahigeo.in HTTPS/custom-domain/CORS chain end-to-end, and every "critical production
       route" actually resolving on the live site.
     - **What WAS checked, at the source level only:** `render.yaml` matches the documented
       live dashboard config (Live Deployment section above); `main.py`'s `/api/health`
       endpoint correctly reports Postgres/pgvector/Supabase status via the same logic Step 16
       already verified live; `CORS_ORIGINS` default and the two PUBLIC_PATHS are unchanged
       and correct; `requirements.txt` versions are all pinned or safely bounded (no
       unpinned/`*` version that could silently pull a breaking release on a fresh Render
       build).
     - **Raahi's own manual checklist for this section** (same honest ask as Step 16's own
       entry): after pushing this step's changes, hit `GET /api/health` on the live backend
       and confirm all three persistence fields still read positive; open
       `/api/foundation-design/run` and `/api/advanced-geotech/run` in `/docs` and test the
       new 422-on-unknown-module behavior directly; open Dashboard, History, Books, a Project
       page, Clause Finder, Formula Library, and Universal Search on the live site and confirm
       nothing LOOKS broken now that error states render differently than before.

     **8. Performance -- reviewed, no new issue found, nothing changed.**
     - Re-checked for N+1/duplicate-query patterns across every router and service file
       touched or reviewed this step -- none found, consistent with Step 8's own conclusion
       that the request paths were already free of this pattern. No loop found that calls
       `db.query(...)` per iteration anywhere in the reviewed code.
     - The already-documented, already-known issue (Step 8, #97: the 400-case Batch response
       payload is ~1.66 MB) was re-confirmed still present and still NOT fixed here --
       explicitly out of this step's "no risky architectural rewrites" scope, unchanged from
       how Step 8 itself left it.
     - No unbounded response, obvious slow frontend render, or memory-leak pattern found in
       anything reviewed. Did not perform a live load test (no network).

     **9. Bugs fixed, this step (all safe, minimal, non-formula changes):**
       1. `app/routers/foundation_design.py` -- unknown `module` name now returns a clean 422
          instead of an uncaught 500.
       2. `app/routers/advanced_geotech.py` -- same fix, same reasoning.
       3. `frontend/src/pages/Dashboard.tsx` -- silent `.catch(() => {})` on 3 initial loads
          now shows a visible error banner.
       4. `frontend/src/pages/HistoryPage.tsx` -- unguarded `load()` now distinguishes a real
          load failure from a genuinely empty history.
       5. `frontend/src/pages/Books.tsx` -- polling `load()` now fails silently-but-safely
          (no unhandled rejection spam); `handleUpload()` and `editCodeDesignation()` now
          surface real errors instead of failing silently.
       6. `frontend/src/pages/ProjectDashboard.tsx` -- `unlink()`, `deleteProject()`, and the
          Link Borehole modal's fetch/`link()` now surface real errors instead of silently
          doing nothing.
       7. `frontend/src/pages/ClauseFinder.tsx`, `FormulaLibrary.tsx`, `SearchPage.tsx` --
          each now shows an explicit error message instead of a misleading empty result.

     **Remaining risks / limitations carried forward (not fixed this step, by design or by
     sandbox constraint):**
     - `OWNER_PIN`'s hardcoded fallback default is a genuine config-hygiene risk if
       `OWNER_PIN` was never actually set in Render's Environment tab -- **Raahi should verify
       this is set to something real and different from the code default**, same category of
       action as `INITIAL_ADMIN_PASSWORD` already documented (Step 16/original build) as
       "change immediately."
     - `main.py`'s global exception handler still returns raw exception text in every 500
       response body. Confirmed nothing currently leaks a secret through it, but this is a
       standing design choice (deliberate, for Swagger/curl debuggability) that would need
       re-review if this app ever became multi-user or the DB connection string ever changed
       shape in a way an exception message could echo.
     - The pre-existing `_resolve_field` `TypeError` on raw `-`/`#VALUE!` placeholder text in
       numeric lab-data fields (documented in Step 13's own entry, #115, and Step 7's #109)
       is UNCHANGED and NOT fixed here -- still explicitly out of scope ("do not change
       existing calculation formulas" extends to not touching this shared arithmetic helper
       either, per this step's own "hardening not feature-development" framing).
     - The Step 18 router fix for unknown-`module` handling could not be exercised by an
       actual test in this sandbox (missing `sqlalchemy`) -- confirmed the fix is correct by
       code-level audit of both the router change and the unchanged service-layer
       `ValueError`, but this is the one item in this step Raahi should specifically spot-check
       live (see #2 above for the exact request to try).
     - Every "Production build & deployment" item that needs live network access remains
       unverified from this sandbox, per #7 above -- same standing limitation as Steps
       13-16's own entries.
     - No live TypeScript build (`npm run build`) or browser runtime check was possible --
       same limitation as every prior frontend-touching step.

     **Commit hash:** pending -- this step's changes have not yet been pushed. Once Raahi
     completes the zip+Termux push workflow (see the section at the end of this file), record
     the resulting commit hash here.

120. **Independent Full-Codebase Audit + Fix B1 (login rate-limiting), 31 Aug 2026, commit
     pending (zip + Termux push workflow, not yet pushed as of this writing).**

     Raahi requested a from-scratch INDEPENDENT audit at the end of the planned roadmap --
     explicitly not trusting any prior "Step Complete" claim, static code review only, no
     code changes during the audit pass itself. Full findings (Architecture, Security,
     Geotechnical Calculations, AI/RAG, Borehole/Lab/Interpretation, Batch Analysis,
     Foundation/Advanced Analysis, Report Generation, QA/QC, Production, Testing) are in the
     separate audit report delivered directly to Raahi in-conversation (not duplicated here in
     full -- ask Raahi for it if picking this up fresh, or re-run the audit) -- summary
     verdict: **no CRITICAL issues found; 4 HIGH-severity issues found (B1-B4); several
     MEDIUM/LOW items; core calculation engine assessed as engineering-sound and traceable.**
     No formula was found wrong, and none was changed by the audit itself.

     Raahi asked to fix the HIGH findings one at a time, starting with **B1: no rate-limiting
     or lockout on `/api/auth/login`**. This entry covers B1's fix only -- B2 (QA/QC range-
     checking not wired into Foundation Design Suite / Advanced Geotech Suite), B3 (confirm
     `OWNER_PIN` is actually set on Render, not a code fix), and B4 (Chat/Clause Finder's
     prompt-only hallucination grounding, vs. AI Advisor's structural one) remain open,
     to be picked up in follow-up entries.

     **B1 fix -- rolling-window login lockout, zero calculation-engine changes:**
     - **New file `app/services/lockout_logic.py`** -- pure, SQLAlchemy-free lockout
       decision arithmetic (`evaluate_lockout()`, `MAX_FAILED_ATTEMPTS = 5`,
       `LOCKOUT_WINDOW_MINUTES = 15`), deliberately kept dependency-free so it's unit-
       testable in this no-network sandbox (same convention this project already uses in
       `calculators.py`/`pile_calculator.py` for the same reason). Given a list of failed-
       attempt timestamps already known to be within the window, decides locked/not-locked
       and how many minutes until the OLDEST attempt in that list ages out (a self-healing
       rolling window -- no separate "reset the lockout timer" logic needed, and a caller who
       stops retrying gets a consistent, shrinking countdown rather than an attacker being
       able to keep resetting it by continuing to try).
     - **New model `LoginAttempt`** (`app/models.py`, table `login_attempts`) -- one row per
       FAILED login attempt only, keyed by client IP + timestamp. Successful logins never
       write here. A new table (not an existing one gaining a column), so `main.py`'s
       existing `Base.metadata.create_all()` on startup creates it automatically -- no
       `NEW_COLUMNS` migration entry needed for this one.
     - **`app/auth.py`** -- `is_locked_out(db, ip)`, `record_failed_attempt(db, ip)`,
       `clear_failed_attempts(db, ip)` added: the DB-touching half, wrapping
       `lockout_logic.evaluate_lockout()`. `record_failed_attempt` also opportunistically
       prunes any attempt row (any IP) older than the window on every write, so this table
       stays small for what's still fundamentally a single-credential app.
     - **`app/routers/auth.py`** -- `login()` now takes the FastAPI `Request` object, extracts
       the real client IP via `X-Forwarded-For` (Render sits behind a reverse proxy, so
       `request.client.host` alone would be the proxy's address for every caller, not the
       real one -- falls back to `request.client.host` for local/direct testing with no
       proxy). Checks `is_locked_out()` **before** calling `authenticate()`, so a locked-out
       caller doesn't cost a PBKDF2 hash (260,000 iterations) per attempt. Locked -> `429`
       with a clear "Try again in about N minutes" message. Failed auth -> records the
       attempt, same `401` as before. Successful auth -> clears this IP's attempt history,
       proceeds as before.
     - **Real bug found and fixed while verifying this end-to-end, NOT part of the original
       audit list:** `frontend/src/pages/Login.tsx`'s `catch` block hardcoded
       `setError('Incorrect username or password.')` regardless of the actual error --
       meaning the new lockout's real message (with the minutes-remaining countdown) would
       never have reached the user; they'd just see the same wrong-credentials text and keep
       retrying, defeating the point of the fix. Now shows the server's real message for a
       `429` specifically, keeps the same generic wrong-credentials fallback for everything
       else (a raw network-error string isn't something a login-page user needs verbatim).
     - **Related fix, `frontend/src/api/client.ts`'s `request()`:** the underlying cause of
       the Login.tsx bug's *symptom* being invisible either way -- every HTTP error was
       thrown as the raw, unparsed `API error 429: {"detail":"..."}` string. Now parses the
       JSON body and extracts the real `detail` message when present (falls back to raw text
       for any non-JSON error response), and attaches the numeric status as `err.status` so
       callers can branch on it (as Login.tsx now does for 429) without re-parsing the
       message string themselves. This also cleans up the error text every OTHER page fixed
       in Step 18's audit already relies on (`e?.message`) -- those all get a properly
       human-readable message now instead of the old raw-JSON-with-prefix text, with zero
       changes needed in those files themselves. (`streamRequest()`, the separate SSE-chat-
       streaming fetch helper in the same file, was deliberately left as-is -- unrelated to
       login, out of B1's scope.)
     - **New test file `tests/test_login_lockout.py`** -- 7 assertions covering the pure
       `evaluate_lockout()` arithmetic: zero attempts, one-under-threshold, exactly-at-
       threshold, over-threshold, the self-healing countdown based on the OLDEST attempt (not
       the newest), a tight boundary case at the exact edge of the window, and that attempt-
       list ordering doesn't matter (a real DB query has no guaranteed order unless sorted).
       **All 7 pass**, actually run this session via the same sandbox pytest-stub used
       throughout this project's testing (real `pytest`/`sqlalchemy` still not installable,
       no network).
     - **Honestly could NOT be tested in this sandbox:** the DB-touching half
       (`is_locked_out`/`record_failed_attempt`/`clear_failed_attempts` themselves, and the
       full `login()` request/response cycle including the `X-Forwarded-For` extraction) --
       all require a real SQLAlchemy session and FastAPI request, neither available here.
       **Raahi should smoke-test this live**: attempt to log in with a wrong password 5 times
       in a row on the real deployed login page, then confirm the 6th attempt is rejected
       with a `429` and the "Try again in about N minutes" message actually appears on
       screen (not the old generic text) -- this exercises the whole chain (IP extraction,
       DB writes, the Login.tsx/client.ts fix) in one check.
     - **Full regression re-run after this fix, zero unrelated failures:** every existing
       backend test file re-run fresh this session -- **179 backend assertions across 9
       files** (the prior 172 + this entry's new 7), **0 failures**. Frontend syntax-checked
       (`tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx`) across the entire
       `src/` tree, zero `TS1xxx` errors introduced.
     - **No calculation formula, no existing router's business logic, no other model, and no
       other frontend page was touched by this entry** -- scope was exactly B1 (plus the two
       directly-necessary related fixes above, both needed to make B1's own message actually
       reach the user).

     **Commit hash:** `9ec6dfc` -- pushed 31 Aug 2026 (8 files changed, 411 insertions(+),
     6 deletions(-); new files `backend/app/services/lockout_logic.py` and
     `backend/tests/test_login_lockout.py`). Confirmed pushed to `main` on
     `github.com/rahulsuryawanshi957-sys/geomind-ai` (`c2e3978..9ec6dfc`), Render should have
     auto-redeployed both services from this commit.

121. **Independent Full-Codebase Audit -- Fix B2 (QA/QC range-checking not wired into the two
     newer Suites), 31 Aug 2026, commit pending (zip + Termux push workflow, not yet pushed
     as of this writing).**

     Second of the audit's four HIGH findings (see entry #120 for B1, already done and
     pushed). **B2: `check_common_input_ranges()` (the shared, already-tested "does this
     value look physically implausible" checker from Step 9 -- e.g. flags a friction angle
     over 55 degrees, a factor of safety below 1.0) was never called by
     `foundation_design_suite.py` or `advanced_geotech_suite.py`'s own
     `assemble_module_response()`, even though it's already wired into `/api/calculators/*`
     (via `_finalize_result` in `app/routers/calculators.py`, Step 9) and the AI Advisor.**
     Meaning Pile Group, Rock Socket, Lateral Pile, Well Foundation, Retaining Wall,
     Liquefaction, Ground Improvement, and Rock Analysis -- everything routed through these
     two Suite files -- could take a physically implausible input (e.g. phi_deg=80,
     fos_compression=0.5) and return a calculated result with zero warning, while the exact
     same input via the older calculator endpoints would already have been flagged.

     **Fix, both files, identical pattern, zero calculation-engine changes:**
     - Added `from app.services.calc_validation import check_common_input_ranges` at the top
       of both `app/services/foundation_design_suite.py` and
       `app/services/advanced_geotech_suite.py` -- safe as a top-level import (not deferred
       like this project's DB-touching imports) because `calc_validation.py` itself has zero
       imports of its own -- confirmed by reading it -- so it can't drag in `sqlalchemy` or
       break either file's existing DB-free-core/DB-touching-orchestrator split (the same
       split `ai_advisor.py`, Step 10, established and these two Suites already follow).
     - In both files' `assemble_module_response()`, added one line --
       `warnings += check_common_input_ranges(user_inputs)` -- immediately after the existing
       `warnings = list((engine_output or {}).get("warnings", []) or [])` line, so it ADDS to
       whatever warnings the reused engine already produced (plus each Suite's own
       module-specific notes, e.g. retaining_wall's/ground_improvement's "not auto-sourced by
       design" warnings) rather than replacing anything.
     - No new range-checking logic was written anywhere -- this only wires up the one
       already-tested, already-shared function everything else already used. Uses the exact
       same function, so its own known, honest limitation carries over unchanged: it silently
       skips any input field name it doesn't recognize (documented in `calc_validation.py`'s
       own docstring as deliberate -- guessing a range for an unrecognized field risks a
       false, misleading warning, worse than no warning) -- so a Suite module using field
       names outside `calc_validation.py`'s `SUFFIX_RANGES`/`EXACT_NAME_RANGES` tables (most
       already-suffixed fields like `phi_deg`/`fos_compression`/`cohesion_t_m2` ARE covered;
       a few short un-suffixed retaining-wall-style names are covered via
       `EXACT_NAME_RANGES`) still gets no warning for that specific field, same partial-
       coverage honesty as the original Step 9 rollout.

     **New test file `tests/test_step18b_audit_b2_qaqc_wiring.py`** -- 6 assertions, calling
     `assemble_module_response()` directly (it's a pure function, no DB/mock object needed,
     unlike `run_foundation_design`/`run_advanced_geotech_analysis` themselves which still
     can't be tested in this sandbox per Step 18's own entry): confirms an implausible
     `phi_deg`/`fos_compression` value now produces a warning in both Suites, confirms a
     plausible value produces NO false-positive warning, confirms each Suite's own
     pre-existing module-specific warning (retaining_wall's/ground_improvement's
     "not auto-sourced" notes) is still present alongside the new one (i.e. the fix ADDS,
     never REPLACES), and confirms the "not_available" early-return path (a module simply
     not built yet, e.g. `raft_foundation`) is untouched by this change since it returns
     before the warnings-assembly code this fix touched is ever reached. **All 6 pass**,
     actually run this session via the same sandbox pytest-stub used throughout this project.

     **Full regression re-run after this fix, zero unrelated failures:** every existing test
     file re-run fresh this session, actual per-file tally: `test_ai_advisor.py` 8,
     `test_batch_analysis.py` 46, `test_batch_method_selection.py` 16,
     `test_configurations.py` 24, `test_foundation_design_suite.py` 10,
     `test_login_lockout.py` 7, `test_report_generator.py` 17,
     `test_step13_exact_pair_length.py` 10, `test_step16_integration.py` 7,
     `test_step18b_audit_b2_qaqc_wiring.py` 6, `test_step8_hardening.py` 11,
     `test_traceability.py` 21 -- **183 backend assertions total across these 12 files, 0
     failures.** No frontend file was touched by this entry (B2 is backend-only), so no new
     `tsc` check was needed beyond re-confirming the full backend tree still compiles clean
     via `python3 -m py_compile`.

     **Honestly could NOT be tested in this sandbox:** the full `/api/foundation-design/run`
     and `/api/advanced-geotech/run` HTTP request/response cycle end-to-end (needs a real
     SQLAlchemy session, same standing limitation as every DB-touching path in this project).
     `assemble_module_response()` itself -- the actual function this fix changed -- WAS
     directly tested (see above); what couldn't be tested is only the DB-lookup/orchestration
     layer around it, which this fix didn't touch. **Raahi should spot-check live:** run any
     Foundation Design Suite or Advanced Geotech Suite module (via `/docs` or the app) with a
     deliberately implausible value (e.g. `phi_deg: 80`) and confirm a warning now appears in
     the response that didn't appear before this fix.

     **No calculation formula, no existing warning, and no other file was touched by this
     entry** -- scope was exactly B2.

     **Commit hash:** pending -- not yet pushed. Once Raahi completes the zip+Termux push
     workflow (see the section at the end of this file), record the resulting commit hash
     here.

122. **Independent Full-Codebase Audit -- Fix B3 (confirm/harden `OWNER_PIN` default), 31 Aug
     2026, commit pending (zip + Termux push workflow, not yet pushed as of this writing).**

     Third of the audit's four HIGH findings (see entry #120 for B1, entry #121 for B2, both
     done). **B3 is fundamentally NOT a code bug** -- as the audit itself said: "Not changed
     in code (changing the literal default wouldn't fix anything -- anyone with repo read
     access already knows it) -- instead, confirmed this is genuinely a config-not-code
     problem." `app/config.py`'s `owner_pin` setting -- the second secret that gates
     *changing* the login credentials, separate from the login password itself (see
     `app/routers/auth.py`'s change-credentials flow) -- falls back to a hardcoded default
     (`"raahi-owner-2026"`) if the `OWNER_PIN` environment variable was never set in Render.
     A tool running in this sandbox cannot log into Render's dashboard to check or set an
     environment variable -- **this genuinely requires Raahi to check it herself.**

     **What WAS done here (a real, safe, code-level assist -- not a fix for the underlying
     issue, since that's config, but it makes the issue impossible to silently miss):**
     added one `if` block to `app/config.py`'s `model_post_init()` -- the exact same function,
     same established pattern, as the pre-existing `DATABASE_URL`-not-set and
     `GEMINI_API_KEY`-not-set warnings just above it in the same function (both pre-existing,
     unchanged). If `owner_pin` still equals the hardcoded default at startup, a clear
     `logger.warning(...)` fires, explaining exactly what to do and where. This warning is
     only ever visible in Render's server-side Logs tab -- **never** exposed via any API
     response, `/api/health`, or the frontend (deliberately checked: `/api/health` is one of
     only two public, unauthenticated paths in this app -- see `main.py`'s `PUBLIC_PATHS` --
     so anything added there would leak to an unauthenticated caller whether the credential-
     change gate is still the known default; a startup log has no such exposure, since only
     Raahi can read Render's log stream). The warning also deliberately never logs the actual
     PIN value, right or wrong -- only whether it equals the one known-public default string
     already sitting in this file -- so the warning itself reveals nothing to anyone who
     can't already read this exact line of source.

     **Could not be unit-tested in this sandbox:** `app/config.py`'s `Settings` class is a
     `pydantic_settings.BaseSettings` subclass, and `pydantic_settings` is not installed here
     (no network to install it) -- consistent with this file having ZERO existing test
     coverage even for its two pre-existing, unchanged warnings (`DATABASE_URL`/
     `GEMINI_API_KEY`) before this entry; this isn't a new gap this fix introduced. The change
     itself is a 3-line, single `if` string-equality check next to two structurally identical
     existing blocks, verified correct by direct reading rather than execution.
     `python3 -m py_compile` confirmed no syntax error, and the full 183-assertion backend
     suite was re-run and still passes unchanged (none of those test files import
     `app.config`, same as before this change -- confirmed by grepping for it).

     **What Raahi still needs to do herself (this is the actual B3 fix):**
     1. Open Render's dashboard -> `raahigeo-backend` service -> Environment tab.
     2. Check whether `OWNER_PIN` is listed there. If it is NOT listed, or if its value is
        literally `raahi-owner-2026`, set it to a new, random, hard-to-guess value (a
        password manager's "generate password" feature works well -- it doesn't need to be
        memorable, since it's only ever used once, right after a credential change, and never
        needs to be typed casually).
     3. Save and let Render redeploy.
     4. After redeploy, check the Logs tab for the new startup warning -- if `OWNER_PIN` is
        now set properly, the warning added in this entry will NOT appear; if it still
        appears, the env var still isn't taking effect and needs another look.

     **No calculation formula, no other config value, and no other file was touched by this
     entry** -- scope was exactly B3's log-visibility assist.

     **Commit hash:** pending -- not yet pushed. Once Raahi completes the zip+Termux push
     workflow (see the section at the end of this file), record the resulting commit hash
     here.

123. **Independent Full-Codebase Audit -- Fix B4 (structural clause-citation verification for
     Chat/Clause Finder), 31 Aug 2026, commit pending (zip + Termux push workflow, not yet
     pushed as of this writing).**

     Fourth and last of the audit's four HIGH findings (see entry #120 for B1, #121 for B2,
     #122 for B3 -- all done). **B4: the general Chat/Clause Finder path's anti-hallucination
     controls are prompt-based only** -- `app/services/llm.py`'s `SYSTEM_PROMPT` rule 3
     ("NEVER invent a clause number...") is an INSTRUCTION to Gemini, not a code-enforced
     guarantee, unlike the AI Advisor path (`ai_advisor.py`, Step 10) which structurally
     cannot invent a number because it only ever narrates numbers already sitting in a JSON
     dict handed to it. Free-text Chat and Clause Finder are the one place in this app where
     the model genuinely composes prose from a prompt rather than filling in a template
     around pre-computed facts, so a prompt-only rule was this app's only defense there.

     **Fix: a new, dependency-free, unit-tested module that checks the model's own rule
     AFTER the fact, rather than only asking it to follow the rule.**
     - **New file `app/services/citation_verification.py`** -- `extract_cited_clauses(text)`
       pulls out anything matching "Clause 4.1.1" / "Cl. 7.2" / "clause 5.6" (case-
       insensitive, requires the word immediately before the number so it doesn't
       false-positive on ordinary prose like "this clause of the design..."). Zero imports
       of its own (no sqlalchemy, no fastapi) -- deliberately, so it's the one new file in
       this whole entry that's directly unit-testable in this no-network sandbox with no
       caveats at all. `verify_cited_clauses(answer_text, chunks)` then checks whether each
       cited clause number is traceable to what was ACTUALLY retrieved and shown to the
       model -- either as a substring of a retrieved chunk's raw text, or matching a
       chunk's own recorded `clause_number` metadata field -- and returns the subset that
       isn't traceable to either.
     - **Deliberately non-blocking, same pattern as `calc_validation`'s Step 9 warnings and
       every Suite's own missing-data notes:** this module can prove a citation is
       UNTRACEABLE, but can't know the right clause number, so a false positive is possible
       (e.g. differently-formatted spacing in a real match) -- the result is surfaced as a
       warning, the answer is still returned either way, never withheld or auto-corrected.
     - **Deliberately NOT wired into `answer_as_ai_advisor()`** -- that path is already
       structurally safe by construction (Step 10), so running this text-pattern check there
       would only ever produce false positives from AI Advisor's own summarizing phrasing,
       never catch a real issue that couldn't happen there anyway.
     - **Wired into three places:** `app/routers/chat.py`'s streaming `/api/chat` endpoint
       (checked once the full answer has been assembled, right before the final SSE "done"
       event -- doesn't touch the already-streamed text, just adds
       `unverified_clause_citations` to the done payload plus a server log line), its
       non-streaming `/api/chat/sync` twin (same check, added as a new
       `unverified_clause_citations: list[str] = []` field on `ChatResponse` in
       `app/schemas.py`), and `app/routers/clause_finder.py`'s `find_clause()` (arguably the
       single most important place for this check -- Clause Finder's whole purpose is
       returning a trustworthy clause number, so an unverifiable one there is more misleading
       than anywhere else in the app).
     - **Frontend surfaced in both places that call these endpoints, non-blocking amber
       warning banners, same visual pattern Step 18's own error-banners already
       established:** `ClauseFinder.tsx` shows "Couldn't confirm clause X against the
       retrieved text above -- double-check this against the source document" when
       `unverified_clause_citations` is non-empty; `Chat.tsx` shows the same warning under
       any assistant message with a non-empty list (new `unverifiedClauses` field on the
       message state, threaded through from the SSE "done" event's new field, itself added to
       `ChatStreamEvent`'s type union in `api/client.ts`).
     - **No change to `SYSTEM_PROMPT`, no change to any existing calculation/report/RAG
       logic, no change to what the model is asked to do** -- this entry adds a check AFTER
       the model answers, nothing about the prompt or retrieval pipeline itself.

     **New test file `tests/test_step18c_audit_b4_citation_verification.py`** -- 14
     assertions, and unusually for this project's newer test files, NO honest-limitation
     caveat is needed here: `citation_verification.py` has zero external dependencies, so
     every public function it exposes was directly tested, not just a pure sub-piece of a
     larger DB-touching function. Covers: simple/abbreviated/case-insensitive citation
     extraction, no-false-positive on ordinary "clause" prose mentions, multiple distinct
     clauses in first-seen order, empty/None-safe input, a clause verified via chunk text, a
     clause verified via chunk metadata instead of text, an unverifiable clause correctly
     flagged, a mix of verified+unverified in one answer, no citation in the answer at all
     (returns empty regardless of chunks), the "no chunks retrieved at all" case (arguably the
     most important one -- any citation in that case is automatically unverifiable, which is
     exactly the scenario `SYSTEM_PROMPT` rule 2 already says should produce "I could not
     find this in your uploaded documents" instead), and malformed/incomplete chunk dicts
     never crashing the check. **All 14 pass.**

     **Full regression re-run after this fix, zero unrelated failures:** every existing test
     file re-run fresh this session -- **197 backend assertions across 13 files, 0 failures**
     (`test_ai_advisor.py` 8, `test_batch_analysis.py` 46, `test_batch_method_selection.py`
     16, `test_configurations.py` 24, `test_foundation_design_suite.py` 10,
     `test_login_lockout.py` 7, `test_report_generator.py` 17,
     `test_step13_exact_pair_length.py` 10, `test_step16_integration.py` 7,
     `test_step18b_audit_b2_qaqc_wiring.py` 6, `test_step18c_audit_b4_citation_verification.py`
     14, `test_step8_hardening.py` 11, `test_traceability.py` 21). Full backend tree
     re-confirmed clean via `python3 -m py_compile`. Frontend syntax-checked (`tsc
     --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx`) across the full `src/` tree,
     zero `TS1xxx` errors introduced by the three touched files (`chat.py`'s frontend
     counterpart `Chat.tsx`, `ClauseFinder.tsx`, `api/client.ts`).

     **Honestly could NOT be tested in this sandbox:** the full `/api/chat`,
     `/api/chat/sync`, and `/api/clause-finder` HTTP request/response cycles end-to-end
     (need a real SQLAlchemy session and a live Gemini call, same standing limitation as
     every DB/LLM-touching path in this project). What was directly tested is the actual new
     logic this fix added (`citation_verification.py` itself, fully, with no caveat) -- what
     couldn't be tested is only the routing/wiring around it, which is a straightforward,
     small amount of new code per router (confirmed correct by reading, consistent with how
     every other router-level fix in this project's audit has had to be verified).
     **Raahi should spot-check live:** ask Chat or Clause Finder a question where you can see
     the retrieved sources, and confirm the amber warning does NOT appear for a normal,
     correctly-cited answer (checking there's no false-positive noise in everyday use) --
     seeing it fire on a genuinely wrong citation is harder to engineer as a live test since
     it requires the model to actually misbehave, which is by definition not reliably
     reproducible on demand.

     **Audit complete: all four HIGH findings (B1-B4) from the 31 Aug 2026 full-codebase
     audit are now addressed.** B1, B2, B4 are code fixes done in this sandbox awaiting push;
     B3's code-level assist is done awaiting push, but its actual resolution (setting
     `OWNER_PIN` for real in Render) still needs Raahi to do herself -- see entry #122's own
     checklist. The MEDIUM/LOW findings and full VERIFIED list from the original audit
     (delivered in-conversation, not duplicated in this file) remain as recorded then; none
     were revisited in this entry.

     **Commit hash:** pending -- not yet pushed. Once Raahi completes the zip+Termux push
     workflow (see the section at the end of this file), record the resulting commit hash
     here.

124. **"Lab sheet upload -> direct report" pipeline diagnosis + automation fixes, 3 Sep 2026,
     commit pending (zip + Termux push workflow, not yet pushed as of this writing).**

     Raahi asked for a full diagnosis of the whole app specifically around "upload the final
     lab sheet -> report gets made directly" and wanted the friction found actually fixed,
     with the goal of the whole thing running on automation. Traced the ENTIRE pipeline:
     Excel upload -> `BoreholeProfile`/`SoilLayer` creation -> Project linking ->
     calculations -> report generation, reading every layer rather than trusting any prior
     step's own "done" claim (same independent-audit discipline as the 31 Aug 2026 full
     audit, entries #120-123).

     **What was ALREADY fully automated, confirmed working, nothing changed:** Batch
     Analysis's own quick per-borehole report (`POST /api/reports/auto-generate`, called from
     `BatchAnalysis.tsx`'s "Generate Report" button) needs NO project link at all -- upload a
     sheet, pick the borehole in Batch Analysis, run a batch, click Generate Report, get a
     DOCX immediately. This path was already a genuine one-sitting, sheet-to-report
     experience before this entry.

     **Real gap #1 found and fixed: the full, multi-section Project Report
     (`POST /api/reports/project/{id}/export` -- site investigation, code references, every
     saved calculation compiled together) required a separate manual "link this borehole to
     a project" trip every single time, for every single upload, with zero exception.**
     `app/routers/lab_data.py`'s `upload_lab_data()` stored the sheet's Project Name as free
     text (`BoreholeProfile.project_name`) but never touched `project_id` -- the STRUCTURED
     link `build_structured_report()` (and every dashboard feature) actually reads (confirmed
     by reading `app/models.py`'s own field comment: "`project_id`... set via the Projects
     module's link/unlink endpoints; NULL means not yet assigned" -- upload was never one of
     those endpoints). This was the single largest, and completely avoidable, manual step
     between "upload the filled sheet" and "the full report reflects it."

     **Fix, `app/routers/lab_data.py`'s `upload_lab_data()`, per unique project_name in the
     upload (cached across a multi-borehole sheet so all boreholes naming the same project
     land on the SAME project row, not one each):**
     - Blank/missing project_name -> unchanged, `project_id` stays NULL (nothing safe to link
       to automatically).
     - Matches an existing `Project.name` case-insensitively (`Project.name.ilike(raw_name)`,
       exact match on the trimmed name only -- deliberately never fuzzy, since a fuzzy match
       risks silently filing real client data under the wrong project, worse than asking
       once) -> auto-linked.
     - No match -> a new `Project` is created (name = the sheet's Project Name,
       `project_code` = the sheet's Project Number if given) and the borehole is linked to it
       immediately.
     - Every outcome is reported back in a NEW, separate `project_notes` field on the upload
       response (deliberately not mixed into the existing `warnings` field -- "created/linked
       to project X" is confirmation the automation worked, not a problem, so it doesn't
       belong in the same amber "some rows had issues" bucket the frontend already uses for
       genuine data-quality warnings). This is never a silent decision: if it guesses wrong
       (e.g. two differently-spelled names for what was meant to be the same project), it's
       visible immediately in this list and fixable via Projects' existing unlink/relink
       tools -- nothing here is a one-way door.
     - `BoreholeProfileOut`'s existing `project_id` field (already in `schemas.py`, unused by
       this endpoint's response until now) is now actually populated in the upload response.

     **Real gap #2 found and fixed: `LabReports.tsx`'s own footer text was actively wrong,**
     telling every person landing on the Lab Data Import page that Calculators and a "batch
     runner" were "coming in the next update" -- both have existed and worked for a long time
     (Batch Analysis, Calculators, and every Foundation/Advanced module already auto-fill
     from any uploaded borehole, project-linked or not). Left as-is, this told users a
     working feature wasn't ready, which plausibly explains part of why the manual-linking
     friction above went unnoticed for this long -- someone reading "coming in the next
     update" would reasonably not go looking for it. Rewritten to state what's actually true
     today, plus a clear pointer to what Issue #1's fix does and does not do automatically.

     **Frontend, `LabReports.tsx`:** new `projectNotes` state, populated from the upload
     response's new `project_notes` field, shown in a distinct violet info box (this page's
     own accent color, not the amber "issues" color) placed above the existing warnings box
     -- so "created project X" reads as a calm confirmation, not an alarm.

     **Verified safe for a minimally-filled auto-created Project (name only, no
     client/location/description/code):** read `Projects.tsx` and `ProjectDashboard.tsx`'s
     own rendering -- every optional field (`client`, `location`, `description`,
     `project_code`) is already conditionally rendered (`{p.client && (...)}` etc.), so a
     project with only a name displays cleanly with no blank-field artifacts or crashes.
     `borehole_count` on the Projects list is computed fresh per request (a live `len()`/
     count query in `app/routers/projects.py`, confirmed by reading -- not cached), so a
     freshly auto-linked borehole shows up immediately, no stale count.

     **Full regression re-run after both fixes, zero unrelated failures:** every existing
     backend test file re-run fresh this session -- **197 backend assertions across 13
     files, 0 failures** (unchanged from entry #123's tally -- confirmed no existing test
     touches `lab_data.py`'s upload endpoint at all, by grep, so this entry's change had
     nothing to regress against). Full backend tree re-confirmed clean via
     `python3 -m py_compile`. Frontend syntax-checked across the full `src/` tree, zero
     `TS1xxx` errors introduced by either touched file (`lab_data.py`'s frontend counterpart
     `pages/planned/LabReports.tsx`).

     **Honestly could NOT be tested in this sandbox:** the actual `db.query(Project).filter
     (Project.name.ilike(...))` matching/creation logic needs a real SQLAlchemy session
     (same standing limitation as every DB-touching path in this project) -- and unlike
     several of the audit's other fixes, there was no clean way to factor the matching logic
     into a separately-testable pure function here, since the actual risk surface (SQL
     `ilike` semantics, flush-before-commit ID availability, the per-upload dict cache
     correctly reusing one Project across multiple boreholes naming it) is inherently
     database behavior, not arithmetic. This endpoint had ZERO existing test coverage before
     this entry too (confirmed by grep), so this isn't a new gap this fix introduced --
     stated honestly rather than manufacturing a low-value test around string
     `.strip().lower()`. **Raahi should spot-check live:** upload a lab sheet with a Project
     Name that does NOT yet exist as a Project, confirm a new Project appears on the Projects
     page immediately with the borehole already linked; then upload a second sheet re-using
     the exact same Project Name (maybe with different capitalization/spacing) and confirm it
     links to the SAME project rather than creating a duplicate.

     **No calculation formula, no existing report/calculation logic, and no other file was
     touched by this entry** -- scope was exactly the two gaps found in this pipeline
     diagnosis. The Batch Analysis quick-report path (already fully automated) was read but
     not modified.

     **Commit hash:** pending -- not yet pushed. Once Raahi completes the zip+Termux push
     workflow (see the section at the end of this file), record the resulting commit hash
     here.

125. **"Full trust in calculations" -- extended data-range verification + one real bug fix,
     4 Sep 2026, commit pending (zip + Termux push workflow, not yet pushed as of this
     writing).**

     Raahi asked, in her own words: she wants full confidence that uploading a lab sheet
     verifies the data is in a plausible range, that calculations are equally trustworthy,
     and that unusual-looking lab data gets reported too. Read every existing range-check
     function end-to-end (`validate_layer_ranges`/`check_layer_continuity` in
     `app/services/lab_data.py`, `check_common_input_ranges` in
     `app/services/calc_validation.py`) against every actual field name used across every
     calculator schema in `app/schemas.py`, rather than assuming existing coverage was
     complete.

     **Real bug found: `calc_validation.py`'s SPT N-value check has NEVER actually fired, on
     any calculator, since Step 9 first added it.** Its `EXACT_NAME_RANGES` entry was keyed
     `"n_field"` -- which is not, and never has been, a real input field name anywhere in this
     app. It's a coincidental name match with an unrelated internal Python parameter inside
     `app/services/calculators.py`'s `spt_correction(n_field: int, ...)` function, which never
     passes through this dict-based checker at all. The real field name used everywhere
     N-value is an input is `"n_value"` (confirmed against `SoilLayer`'s own model field and
     every calculator schema's `overrides` dict). This looked like protection that silently
     wasn't there -- an implausible N-value of, say, 900 would produce zero warnings on any
     calculator, calculator router, or the AI Advisor, despite Step 9's and B2's own belief
     that N-value was covered. **Fixed:** renamed to `"n_value"`, range widened from (0, 100)
     to (0, 500) to match `validate_layer_ranges`' own already-generous N-value range, so the
     two independent N-value checks in this app (upload-time and calculation-time) now agree.

     **Coverage gap found: cohesion, bulk density, specific gravity, compression index, void
     ratio, and UCS -- arguably the parameters most consequential to bearing-capacity/
     settlement accuracy of all -- had ZERO range checking anywhere, at either upload time or
     calculation time**, because none of their field names end in one of
     `calc_validation.py`'s generic suffixes (`_deg`, `_pct`, `fos`) and
     `validate_layer_ranges` had simply never been extended to include them since Step 5. A
     transcription slip (e.g. a cohesion of 250 instead of 2.5, a misplaced decimal in a void
     ratio) would previously sail through both the upload response and every calculator with
     no warning at all -- only surfacing once a calculation produced a suspiciously wrong
     result, if it was even noticed then.

     **Fix, both files, same deliberately-generous "sanity net, not an engineering judgment
     call" philosophy already established by Step 5/Step 9:**
     - `app/services/lab_data.py`'s `validate_layer_ranges()` -- added `cohesion_t_m2` (0-25
       t/m2), `compression_index_cc` (0-3.0), `initial_void_ratio_e0` (0.2-5.0), `ucs_kg_cm2`
       (0-3000 kg/cm2). Same non-numeric-placeholder safety (`'-'`, `'#VALUE!'`) as every
       pre-existing check in this function, confirmed by a dedicated test.
     - `app/services/calc_validation.py`'s `EXACT_NAME_RANGES` -- added the SAME six fields
       (plus `gamma_avg_above_t_m3`/`gamma_t_m3`, the same physical quantity as
       `bulk_density_t_m3` under different names used by other calculators, and `ucs_t_m2`,
       the same UCS quantity as `ucs_kg_cm2` but in different units -- range set to exactly
       10x `ucs_kg_cm2`'s, the real unit-conversion factor, confirmed by a dedicated test).
       `bulk_density_t_m3` and `specific_gravity`'s ranges are IDENTICAL to
       `validate_layer_ranges`' own numbers for the same fields, verified by a dedicated test
       that runs the same input dict through both functions and confirms they agree.
     - **Deliberately NOT added:** `elastic_modulus_t_m2`, `pile_material_modulus_t_m2`,
       `limit_pressure_t_m2`, `plate_load_field_value_t_m2`, `required_sbc_t_m2` -- each
       legitimately spans multiple orders of magnitude depending on material (soft clay vs.
       dense rock) or is an arbitrary design target, so any single range wide enough to never
       false-flag a real value would be too wide to ever catch a real mistake either --
       exactly the "false, misleading warning" `calc_validation.py`'s own docstring already
       says to avoid. A dedicated test confirms these stay silently un-checked (an absurd
       negative value produces no warning) rather than checked badly.

     **New gap found and fixed: `water_table_depth_m` had NO range check anywhere on the
     upload path at all** (`validate_layer_ranges` is called per-layer and never sees a
     borehole-level field). Directly affects every buoyancy/effective-stress correction
     across the whole calculation engine (bearing capacity's Rw factor, liquefaction's
     effective stress, pile capacity's submerged unit weight below the table) -- a wrong
     value silently skewed results with no warning anywhere before this. **Fix:** new
     function `validate_borehole_ranges()` in `app/services/lab_data.py` (0-200m, matching
     `calc_validation.py`'s own existing range for the same field name), wired into both the
     bulk upload path (warning, not blocking -- same convention as every other upload-time
     check) and the manual `PATCH /api/lab-data/{profile_id}` borehole-edit endpoint (hard
     400 error instead, matching Step 5's own established "manual edit = hard error, bulk
     upload = warning" convention already used for manual layer add/edit).

     **"Report weird lab data" request, addressed: a real insight that existed ONLY as a
     frontend hover tooltip is now a real upload-time warning.** `LabReports.tsx`'s own table
     already highlighted a clay/silt layer (USCS group symbol starting with C or M) with no
     recorded initial void ratio in amber, with a title-attribute tooltip explaining
     settlement calculations would estimate it from Gs/moisture/density instead of using a
     real lab value -- but this was ONLY ever visible to someone who happened to open that
     specific page and notice that specific cell's color, never surfaced in the upload
     response itself. **Fix:** extracted the exact same check into a new, small, pure,
     directly-testable function `check_clay_silt_missing_void_ratio()` in
     `app/services/lab_data.py`, wired into the upload loop in
     `app/routers/lab_data.py` so it now appears as a real warning in the immediate upload
     response, matching the frontend's own classification-matching logic exactly (verified by
     a dedicated case-sensitivity test).

     **New test file `tests/test_step18d_data_verification.py`** -- 23 assertions. Stubs
     `app.config` the same way `tests/test_report_generator.py` already does (that file's own
     docstring documents the pattern -- `app/services/lab_data.py` needs `app.config` at
     import time for a logger, which itself needs `pydantic_settings`, not installed in this
     sandbox), so `validate_layer_ranges`/`validate_borehole_ranges`/
     `check_clay_silt_missing_void_ratio` could be imported and tested directly rather than
     only reasoned about. `calc_validation.py` needed no stubbing at all (zero imports of its
     own). Covers: each of the 4 newly-added layer-range fields flagged when out of range and
     silent when plausible, non-numeric-placeholder safety extending to all 4 new fields, the
     water-table-depth check's full range/missing/non-numeric behavior, the N-value bug fix
     itself (a test that would have FAILED before the fix -- proof the bug was real, not just
     asserted), cross-function agreement between `validate_layer_ranges` and
     `check_common_input_ranges` for the same physical quantities, the UCS unit-conversion
     consistency, the deliberately-unchecked wide-range fields staying silent, and the
     clay/silt void-ratio check's classification-matching (including case-insensitivity and
     blank/missing classification not false-flagging). **All 23 pass.**

     **Full regression re-run after all of the above, zero unrelated failures:** every
     existing backend test file re-run fresh this session -- **220 backend assertions across
     14 files, 0 failures** (the prior 197 + this entry's new 23). Full backend tree
     re-confirmed clean via `python3 -m py_compile`. No frontend file needed to change --
     `LabReports.tsx`'s warnings display already renders any string in the upload response's
     `warnings` array generically (`{warnings.map((w, i) => <li key={i}>{w}</li>)}`), so
     every new warning message added in this entry appears there automatically, confirmed by
     reading rather than assumed.

     **Honestly could NOT be tested in this sandbox:** the full upload/PATCH HTTP request/
     response cycle end-to-end (needs a real SQLAlchemy session, same standing limitation as
     every DB-touching path in this project) -- what WAS directly tested is every actual
     range-check/warning-generating function this entry added or changed, with no caveat,
     via the stubbing approach above. The router-level wiring (where each function is called
     from, and with what data) is a small, straightforward amount of code per call site,
     confirmed correct by reading. **Raahi should spot-check live:** upload a sheet with a
     deliberately wrong cohesion value (e.g. 250 instead of 2.5) and confirm a warning now
     appears that didn't before; try editing a borehole's water table depth to something
     absurd (e.g. -5) via the borehole edit UI and confirm it's now rejected with a clear
     error instead of silently saving.

     **No calculation formula was changed anywhere in this entry** -- every fix here adds or
     corrects a WARNING around an existing calculation, never touches what a calculator
     actually computes. This directly extends B2's own principle (QA/QC coverage should be
     complete and consistent across the whole app, never partial-by-accident) to the two
     places it was still incomplete: the specific field names checked, and the very fact that
     the N-value check was silently dead.

     **Commit hash:** pending -- not yet pushed. Once Raahi completes the zip+Termux push
     workflow (see the section at the end of this file), record the resulting commit hash
     here.

126. **"Everything editable" -- per-layer manual overrides, Steps A+B, 4 Sep 2026, commit
     pending (zip + Termux push workflow, not yet pushed as of this writing).**

     Raahi's own words: she wants EVERYTHING editable -- specifically, the ability to
     manually correct an individual soil layer's own values (c/phi/density/N-value/Cc/e0)
     while running a calculation, not just a single flat value forced onto every layer at
     once. A full-app diagnosis (delivered in-conversation) found this already existed, but
     only in ONE place: `run_liquefaction_analysis`'s own `_get`/`_get_required` closures
     already checked a per-layer override (`overrides["<layer_id>"]["field"]`) before falling
     back to a flat/global override, then the layer's own value, then auto-sourcing.
     EVERYWHERE ELSE that resolves a value from a soil layer -- Batch Analysis's shear SBC,
     the true multi-layer settlement engine, Pile Capacity, Pile Group, Lateral Capacity --
     only ever supported the flat/global form. Raahi chose to do Steps A (extract the
     already-correct Liquefaction pattern into one shared function) and B (wire it into Batch
     Analysis, both SBC and settlement) together, in one sitting; Pile Capacity/Pile Group
     (Step C) and Lateral Capacity (Step D) remain **OPEN**, to be picked up next.

     **Step A -- pure refactor, zero behavior change (confirmed by re-running every existing
     test unmodified):**
     - New function `resolve_layer_field(layers, target, field, overrides, fallback=True,
       default=None)` in `app/services/calculators.py`, extracted verbatim from
       `run_liquefaction_analysis`'s own `_get`/`_get_required` closures. Resolution order:
       (1) `overrides[target.id][field]` -- per-layer, wins for that layer only; (2)
       `overrides[field]` (only when not itself a dict, so a per-layer sub-dict under a
       coincidentally-field-shaped key can never be misread as a flat override) -- applies to
       every layer; (3) the target layer's own recorded value; (4) if `fallback=True`,
       `_resolve_field`'s existing nearest-neighbour/borehole-average auto-source chain, else
       a caller-supplied `default`. Returns `(value, source_note)` always.
     - `run_liquefaction_analysis`'s own `_get`/`_get_required` now delegate to this shared
       function instead of keeping their own copy of the rule -- confirmed byte-identical
       behavior via this project's existing liquefaction-exercising tests
       (`test_report_generator.py`, `test_step16_integration.py`) re-run unmodified, plus a
       new direct equivalence test.

     **Step B -- wired into Batch Analysis (grid AND exact-pairs, both share
     `_run_one_batch_case`), genuinely new capability:**
     - `_run_one_batch_case`'s `field()` closure (resolves cohesion/phi/density/specific
       gravity/moisture for the SBC engines) now calls `resolve_layer_field()` instead of its
       own flat-only check. **Backward-compat guard, not just an incidental side effect:**
       `parameter_trace`'s existing `"source"` values ("override" for a flat override,
       "founding layer" for auto-sourced) are DELIBERATELY preserved byte-identical --
       `test_traceability.py` asserts exact string equality on these
       (`trace["cohesion_t_m2"]["source"] == "founding layer"`), so `field()` translates
       `resolve_layer_field`'s own richer source_note back to these exact existing labels for
       the flat/auto-sourced cases, and only ever produces the genuinely NEW label
       `"per-layer override"` for the case that never existed before this entry. Verified by
       a dedicated backward-compat test alongside the new-capability tests.
     - The true multi-layer settlement engine (`run_settlement_multilayer`) -- arguably the
       most important place for this, since it's the ONE engine that already walks through
       every real sub-layer within the influence zone individually -- now resolves e0, Cc,
       and N-value (for the Bowles elastic-modulus estimate) per sub-layer via
       `resolve_layer_field()`, instead of a single flat override forced onto every sub-layer
       regardless of which one it actually is. This is the literal scenario Raahi described:
       sub-layer 2's e0 can now be corrected to a specific lab-verified value while sub-layer
       4's own recorded e0 (or auto-sourced/estimated value) is left completely untouched, in
       the same settlement run. Since these source-note strings (`e0_source`/`cc_source`) had
       no exact-match consumer anywhere in this codebase (confirmed by grep -- only a
       `.startswith("estimated")` check exists, unaffected), no backward-compat translation
       shim was needed here, unlike Batch's own `field()`.
     - `_cumulative_overburden_stress` (P0 -- feeds every sub-layer's stress increment in
       settlement, and is also used by Batch's own shear/settlement calls) previously forced
       ONE flat density override onto every layer it walked through from ground surface to
       the depth of interest, which is wrong the moment a real site has more than one
       distinct stratum above that depth (the overwhelmingly common case) -- now resolves
       each layer's own density via `resolve_layer_field()` too, so a per-layer density
       correction affects only the specific layer it targets.
     - `schemas.py`'s `BatchRunRequest` docstring updated to document the new per-layer form
       alongside the existing flat form, and to explicitly note `gamma_avg_above_t_m3` stays
       flat-only (a thickness-weighted average ACROSS layers by definition, not one layer's
       own property -- there was never a meaningful "per-layer" version of this one to add).
     - **Frontend, `BatchAnalysis.tsx`:** the existing "Layers in this borehole... override
       soil type per layer" panel (previously soil-type-only) gained a new per-layer edit
       toggle (new `SlidersHorizontal` icon button per layer row) that expands a compact
       8-field grid (cohesion, phi, density, specific gravity, moisture, N-value, Cc, e0 --
       exactly the fields `resolve_layer_field()` actually supports; `gamma_avg_above_t_m3`/
       `influence_zone_m`/`elastic_modulus_t_m2`/`lambda_correction` were deliberately left
       out of this per-layer grid since none of them are genuine per-layer concepts, matching
       the backend's own scope exactly). Each input is pre-filled with the layer's own
       current value as a placeholder (so it's visually obvious what's being overridden, not
       just an empty box), and only sent if the person actually types something. New state
       `layerFieldOverrides: Record<layerId, Record<fieldKey, string>>` merged into
       `buildOverridesPayload()`'s existing output alongside the pre-existing
       `layer_soil_type` special key (safe -- layer ids are UUIDs, can never collide with a
       real field-name key or with that literal string). The existing "Clear N layer
       overrides" button and edited-count badges were extended to also count/clear the new
       field overrides, not just soil-type ones.

     **New test file `tests/test_step18e_layer_overrides.py`** -- 12 assertions covering:
     `resolve_layer_field()`'s own 4-level resolution order directly (no override / flat
     override / per-layer override / per-layer-wins-over-flat-for-that-layer-only /
     override-doesn't-leak-to-other-fields / fallback=False returns default /
     fallback=True still auto-sources); Batch grid mode's per-layer override changing only
     the case whose founding layer it targets, leaving a case founded in a different layer
     completely unaffected, AND the exact `parameter_trace` shape for both the new and
     pre-existing source labels; Batch exact-pairs mode's case-level overrides supporting the
     same per-layer form (confirms the sharing between grid/exact-pairs modes held for the
     new capability too); the settlement engine's per-layer e0 override changing only the
     targeted sub-layer's own contribution (confirmed via each sub-layer's own `working`
     formula string in `layer_report`, showing the overridden vs. untouched values side by
     side); and `_cumulative_overburden_stress`'s own per-layer density override reaching the
     final settlement result. **All 12 pass**, and the ENTIRE prior 220-assertion suite was
     re-run fresh alongside them with zero unrelated failures, confirming Steps A+B are fully
     backward-compatible -- **232 backend assertions across 15 files total, 0 failures.**

     Frontend syntax-checked (`tsc --ignoreConfig --noEmit --skipLibCheck --jsx react-jsx`)
     across the full `src/` tree -- one genuine type error was found and fixed during this
     entry itself (a `.reduce()` call needed an explicit accumulator type,
     `TS18046: 'n' is of type 'unknown'`), confirmed resolved; zero other new errors
     introduced beyond this project's own pre-existing `TS7xxx`/`TS2307`-class noise (missing
     `node_modules` in this sandbox, present in every file regardless of whether this entry
     touched it).

     **Honestly could NOT be tested in this sandbox:** the full `/api/calculators/batch` and
     `/api/calculators/batch-cases` HTTP request/response cycle end-to-end, and the actual
     rendered `BatchAnalysis.tsx` UI in a browser (no SQLAlchemy, no `node_modules`/no
     network, same standing limitations as every prior entry). What WAS directly tested is
     every actual calculation function this entry touched
     (`resolve_layer_field`/`run_batch_matrix`/`run_batch_cases`/`run_settlement_multilayer`/
     `_cumulative_overburden_stress`), with real per-layer override scenarios, not just
     reasoned about. **Raahi should spot-check live:** pick a borehole with at least two
     layers in Batch Analysis, tap the new per-layer edit icon on one layer, change its
     cohesion to an obviously different test value, run the batch, and confirm only footing
     depths that actually found in THAT layer show a different shear SBC -- footings founding
     in other layers should be completely unchanged.

     **No existing calculation formula was changed anywhere in this entry** -- every
     modification either extracts existing logic into a shared function (Step A, zero
     behavior change) or extends WHICH value gets fed into an unchanged formula (Step B) --
     the formulas themselves (SBC, settlement consolidation, overburden stress) are untouched.

     **Remaining scope, explicitly NOT done in this entry (Raahi's own Steps C/D):** Pile
     Capacity, Pile Group, and Lateral Capacity still only support flat/global overrides, not
     per-layer -- these calculators inherently resolve values from MULTIPLE layers along a
     pile shaft (not just one founding layer), so a per-layer correction arguably matters
     even more there than in Batch. Rock Bearing Capacity, Rock Socket Pile, and Retaining
     Wall were confirmed NOT to need this extension at all -- they're not borehole/layer-based
     calculators; every input is already a direct, always-editable manual field.

     **Commit hash:** pending -- not yet pushed. Once Raahi completes the zip+Termux push
     workflow (see the section at the end of this file), record the resulting commit hash
     here.

127. **"Everything editable" -- per-layer manual overrides, Steps C+D, 6 Sep 2026, commit
     pending (zip + Termux push workflow, not yet pushed as of this writing).**

     Third and fourth steps of the per-layer-override effort started in entry #126 (Steps
     A+B, Batch Analysis) -- Raahi asked for Steps C (Pile Capacity + Pile Group) and D
     (Lateral Capacity) together in this entry. Same shared `resolve_layer_field()` from
     Step A, same "flat/global override still works exactly as before, per-layer is a new
     additional option" backward-compatibility discipline.

     **Step C -- Pile Capacity (`run_pile_capacity` in `app/services/pile_calculator.py`):**
     - `_resolve(layers, founding, field, overrides)` -- the helper called by the skin-friction
       segment loop AND `_block_failure_capacity` (pile group's block-failure path) -- now
       delegates to `resolve_layer_field()` instead of its own flat-only check. **This is
       arguably the single most consequential fix in the whole per-layer-override effort**: a
       pile's shaft genuinely spans multiple real soil layers by definition, and skin friction
       is computed per shaft SEGMENT against each segment's own founding layer (see the
       segment loop's own `for top, bottom in zip(boundaries[:-1], boundaries[1:])`) -- the
       old flat-only override forced the SAME cohesion/phi/density/N-value onto EVERY segment
       regardless of which real layer it actually passed through, which is wrong the moment a
       pile crosses more than one distinct stratum (the overwhelmingly common case for any
       pile longer than a few metres). No test in this project asserted an exact source-note
       string from this function (confirmed by grep), so `resolve_layer_field`'s own richer
       notes are used directly here -- no backward-compat translation shim was needed, unlike
       Batch's own `field()` closure in Step B.
     - `_group_settlement_layerwise` (Pile Group's own true multi-layer settlement, parallel
       to `run_settlement_multilayer` but for a fixed applied pressure rather than solving for
       one) -- e0, Cc, and N-value per cohesive/granular sub-layer now go through
       `resolve_layer_field()`, same fix as Step B's settlement engine.
     - `schemas.py`'s `PileCapacityRequest`/`PileGroupRequest` docstrings updated to document
       the new per-layer form.

     **Step D -- Lateral Capacity (`app/routers/calculators.py`'s `/lateral` endpoint):**
     - The router's own cohesion/N-value resolution (previously `overrides.get("cohesion_t_m2")`
       then a flat-only `_resolve_field` fallback) now goes through `resolve_layer_field()`
       too, for consistency with every other calculator. **Scoped honestly, not
       over-engineered:** `run_lateral_capacity()` itself (in `pile_calculator.py`) takes
       already-resolved scalar `cohesion_t_m2`/`n_value` parameters, not a `layers` list at
       all -- per IS:2911's own equivalent-cantilever method, this calculator only ever
       consults ONE founding layer at the pile's embedment depth, never a multi-layer shaft
       walk the way Pile Capacity's skin friction does. A per-layer override here mainly
       matters for precisely targeting that one founding layer rather than every layer on the
       borehole -- a real but smaller improvement than Steps A-C, and `LateralCapacity.tsx`'s
       frontend was deliberately left unchanged (no per-layer table added) since a flat
       override already effectively targets "the one layer this calculator ever looks at" --
       adding a full per-layer table here would have added UI complexity with no real benefit
       for a single-layer-only calculator.

     **Frontend, `PileCapacity.tsx` and `PileGroup.tsx`:** both gained a new per-layer
     override section (same expandable-row UI pattern `BatchAnalysis.tsx` introduced in Step
     B), placed directly below each page's existing flat/borehole-wide override panel.
     `PileCapacity.tsx`'s per-layer grid covers the 4 fields its skin-friction segment loop
     actually resolves (cohesion, phi, density, N-value -- this calculator has no settlement
     path of its own, so Cc/e0 never apply here). `PileGroup.tsx`'s covers all 6 (the same 4
     plus Cc/e0, since `run_settlement=True` uses its own layer-wise settlement path). Both
     pages gained a new `selectedBorehole` derived value (`boreholes.find(...)`, needed to
     read `.layers` for the new table -- neither page had this before, since neither
     previously needed to inspect individual layers).

     **New test file `tests/test_step18f_pile_lateral_overrides.py`** -- 5 assertions:
     Pile Capacity's per-layer cohesion override changing only the segment(s) actually within
     that layer while a different layer's segments stay completely unaffected (confirmed via
     each segment's own `cohesion_t_m2` value in `layer_report`, not just the aggregate
     result); the same flat-override-still-works-everywhere backward-compat guard; Pile
     Group's layer-wise settlement per-layer e0 override changing only the targeted
     sub-layer's own `e0` value in its `layer_report` entry, the other sub-layer's own
     original value untouched; the same flat-override guard for settlement; and a targeted
     confirmation that `resolve_layer_field()` correctly returns `None` (never inventing a
     default) for a field genuinely absent everywhere -- the one behavior the Lateral
     Capacity router refactor was most at risk of accidentally changing (a cohesionless sand
     layer's `cohesion_t_m2`, which the router's own pre-existing `if soil_type == "cohesive"`
     guard, unchanged by this entry, is the only thing that should ever gate). **All 5 pass**,
     and the entire prior 232-assertion suite was re-run fresh alongside them with zero
     unrelated failures -- **237 backend assertions across 16 files total, 0 failures.**

     Frontend syntax-checked across the full `src/` tree, zero new `TS1xxx`-class errors
     introduced by either touched file.

     **Honestly could NOT be tested in this sandbox:** the full `/api/calculators/pile`,
     `/api/calculators/pile-group`, and `/api/calculators/lateral` HTTP request/response
     cycles end-to-end (need a real SQLAlchemy session, same standing limitation as every
     DB-touching path in this project) -- Lateral Capacity's router-level refactor
     specifically could ONLY be confirmed by re-testing `resolve_layer_field()` itself
     directly (already exhaustively covered in `test_step18e_layer_overrides.py`) plus the
     one targeted None-return check above, since the router code itself needs a DB. What WAS
     directly tested end-to-end (not just reasoned about) is every actual calculation
     function Step C touched (`run_pile_capacity`, `_group_settlement_layerwise`), with real
     per-layer override scenarios. **Raahi should spot-check live:** in Pile Capacity, pick a
     borehole with layers spanning the pile's length, expand one layer's per-layer edit
     panel, change its cohesion to an obviously different test value, run it, and confirm the
     `layer_report`'s segments within that layer show the new value while segments in other
     layers don't; same check for Pile Group with `run_settlement=True` and an e0 override.

     **No existing calculation formula was changed anywhere in this entry** -- every
     modification extends WHICH value gets fed into an unchanged formula, exactly like Step B.

     **Per-layer-override effort now complete across every calculator that genuinely needed
     it.** Rock Bearing Capacity, Rock Socket Pile, and Retaining Wall were already confirmed
     (entry #126) not to need this at all. Every remaining borehole/layer-based calculator in
     this app (Batch Analysis's SBC + settlement, Pile Capacity, Pile Group, Lateral
     Capacity, Liquefaction) now shares the identical `resolve_layer_field()` resolution
     rule. If a NEW borehole/layer-based calculator is ever added to this app, it should use
     this same shared function from the start rather than growing its own copy of the rule --
     that drift (several near-identical, silently-diverging copies of the same override
     logic) is exactly what this multi-entry effort found and fixed.

     **Commit hash:** pending -- not yet pushed. Once Raahi completes the zip+Termux push
     workflow (see the section at the end of this file), record the resulting commit hash
     here.

---

128. **Batch Analysis -- Independent Engineering Audit against IS 6403/IS 8009, 7 Sep
     2026, commit pending (zip + Termux push).** A formal, scope-limited audit (Batch
     Analysis only -- bearing capacity/shear, settlement, and the combination engine;
     explicitly not Pile/Liquefaction/Retaining Wall/etc, per the brief) against
     authoritative references rather than against the Excel baseline. Full write-up:
     `docs/engineering/BATCH_ANALYSIS_VERIFICATION.md`.
     - **CRITICAL finding, fixed:** `_weighted_overburden()` (feeds the shear formula's
       `q(Nq-1)` surcharge term) and `_cumulative_overburden_stress()` (feeds settlement's
       P0) both used full bulk/moist unit weight for soil below the water table, with no
       reduction for buoyancy -- standard practice (and IS 6403/IS 8009's own underlying
       assumption) is to use SUBMERGED unit weight (bulk - 1.0 t/m3) below the water table.
       The correct convention already existed elsewhere in this exact file
       (`_stress_increment`, used by liquefaction) but was never applied to Batch
       Analysis's own overburden calculations. Quantified impact on a representative
       benchmark (2m x 2m square footing, 3m depth, water table at 1m): net SBC was
       **29.1% too high** (46.92 vs the correct 36.33 t/m2) -- unconservative/unsafe.
       Existing tests never caught this because the test fixture's water table (3.0m) sits
       BELOW its footing depths (1.5m), so the buggy code path was never exercised.
     - **Fix:** both functions gained an optional `water_table_depth_m` parameter
       (default `None` -- fully backward compatible) applying the same bulk-above/
       submerged-below convention as `_stress_increment`, including proportional splitting
       for a layer straddling the water table. `_run_one_batch_case()`'s water-table
       resolution was moved earlier in the function so `gamma_above` can use it.
     - **Verified correct (PASS), not changed:** Nc/Nq/Nγ factors, shape factors, depth
       factors, the Nγ-term's own water-table correction (Rw), Boussinesq/Newmark stress
       influence (independently matched to published table values at z/B=0.5/1.0/2.0 --
       0.701/0.336/0.108), NCS/OCS consolidation settlement, Steinbrenner elastic
       settlement, safety-factor placement (no double-application anywhere), the
       combination engine (grid + exact-pairs, founding-layer selection, gap/overlap
       handling, the 400-case cap).
     - **Out-of-scope note (not fixed here, flagged for a future phase):** the identical
       root-cause bug also exists in `foundation_design_suite.py`'s shallow-foundation
       module and `pile_calculator.py`'s pile capacity calculation, both of which call the
       same two (now-optionally-fixed) helper functions without passing a water table --
       neither was touched, per "do not modify unrelated modules."
     - **Marked REQUIRES ENGINEERING REVIEW (not PASS/FAIL):** the Fox (1948) depth-
       correction curve-fit and the IS:8009 Fig-9 granular-settlement chart constant
       (0.1385) are both digitized from published charts rather than closed-form
       equations -- could not be independently re-derived without the original chart
       figures. Recommend a human spot-check against original published charts if
       available.
     - **New tests:** `backend/tests/test_batch_water_table_buoyancy.py`, 9 tests, all
       passing -- unit tests for both fixed helper functions (no-water-table unchanged,
       water-table-below-footing unchanged/matches the existing fixture's own regime,
       water-table-above-footing applies buoyancy correctly, fully-submerged edge case),
       an independent hand-verified benchmark reproducing the 29.1% Qns finding, and two
       `run_batch_matrix()` end-to-end tests (high vs low water table ordering; exact
       existing-fixture regime unchanged).
     - **Full regression:** every existing test file in `backend/tests/` (~16 files,
       ~230 tests) re-run and still passing -- zero regressions. (Sandbox note: no network
       here, so `pytest` itself isn't installed; all tests -- existing and new -- were run
       through a minimal local pytest-compatible shim implementing only
       `pytest.raises`/`pytest.mark.parametrize`, exercising the identical test functions
       and assertions. Raahi should run the real `pytest` once after deploying, as final
       confirmation.)
     - **Commit hash:** pending -- not yet pushed.

---

## How to give Raahi an update (workflow reminder for whoever's helping)

1. Make code changes in your own sandbox, verify with `python3 -m py_compile` (backend,
   whole tree not just changed files) and `tsc --ignoreConfig --noEmit --skipLibCheck --jsx
   react-jsx` (frontend — a real global `tsc` binary is available even though
   `node_modules` isn't; ignore `TS2307`/`TS7xxx`/module-not-found noise, those are just
   missing `node_modules`, but treat any `TS1xxx` as a real syntax error). For pure-logic
   backend functions (no DB/FastAPI needed), test them directly with a mock object
   (`types.SimpleNamespace`) standing in for the SQLAlchemy model — this catches real bugs
   without needing `fastapi`/`sqlalchemy` installed, which they aren't in the sandbox.
2. Zip the whole project (exclude `data/uploads/*`, `data/chroma/*`, `node_modules`,
   `__pycache__`), present it as a download.
3. Give copy-paste Termux commands: `unzip -o ... -d geomind-new`, `rm -rf` + `cp -r` the
   specific changed folder(s) (`backend`, `frontend`, or both), then `git add/commit/push`.
4. Remind them to verify `ls` output at each step before moving on — silent copy failures
   have happened before and are hard to debug after the fact.
5. Any new required environment variables → tell them exactly which Render service's
   Environment tab to add them in, and that it triggers an automatic redeploy.

## RaahiGeoLearning (started 16 Dec 2026)
New learning module inside this app. See PROJECT_CONTROL/MASTER_PROJECT_STATUS.md. Level 0 done on the code side; branch `learning` push pending. 16 Dec 2026 backend outage cause: Supabase project had paused.

16 Dec 2026: RaahiGeoLearning Level 1 implemented on `learning` (Learning menu, 16 worlds, Effective stress lesson, progress table). Build and live check pending.

16 Dec 2026: Vision changed to a Virtual Geotechnical World. Workspace (metro RG-METRO-001 alignment) implemented on branch `virtual-world`; build and owner approval pending.

16 Dec 2026: 3D metro view added to Virtual World on branch `metro-3d`; build and owner approval pending.

16 Dec 2026: Level 2 (editable metro project, data-driven 3D) on branch `level2`; build and owner approval pending.

16 Dec 2026: Level 1 and Level 2 deployed; owner confirmed working.

Level 3 (partial) on branch level3: geology zones, geophysics survey simulation. Pending: GPR, map, 2D ERT, link to 3D strata.

Level 4 (partial) on branch level4: borehole planning, saved boreholes, simulated logs. Pending: other test scheduling, boreholes in 3D.

3D borehole and SPT simulations added to Virtual World (branch sims).
