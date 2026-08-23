# RaahiGeo — Status Summary

## Step 3 — 22 Aug 2026: Production configuration finalized (raahigeo.in)

**What was checked:** `frontend/src/api/client.ts`, `frontend/src/pages/Reports.tsx`,
`frontend/index.html`, `frontend/public/manifest.json`, `render.yaml`, and
`backend/main.py`'s CORS/auth middleware. **No further code changes were needed** — the
CORS fix (21 Aug) and persistence fix (22 Aug, above) already left the production setup
correct.

**Resolved: does raahigeo.in need to point at both frontend and backend?** No. It only
needs to be a custom domain on the **frontend** Render Static Site. The backend keeps its
own `geomind-ai.onrender.com` URL and is called cross-origin from the frontend — this
works cleanly because:
- Login uses a Bearer token stored in `localStorage`, not cookies — so there's no
  same-origin/SameSite cookie restriction to work around.
- `CORS_ORIGINS` on the backend already allows `https://raahigeo.in` and
  `https://www.raahigeo.in` (from the 21 Aug fix).

No `api.raahigeo.in` subdomain or any other backend-side domain change is needed.

**Hardcoded-URL check (for anything that could break under a custom domain):** only 2
found, both already safe — `frontend/src/api/client.ts` and `Reports.tsx` use
`VITE_API_URL` first, falling back to `http://localhost:8000` only when that env var is
unset (local dev only; production always has it set at build time). `index.html` and
`manifest.json` use only relative paths, so they work under any domain.

**Live-verified:** fetched `https://raahigeo.in` directly — resolves over HTTPS and serves
the correct app shell, confirming the custom domain + SSL are correctly provisioned.

**Could not do from this sandbox (needs Raahi — requires login credentials):** the full
authenticated walkthrough below. Please run through it from `https://raahigeo.in` itself
and let me know if anything fails:
1. Open `https://raahigeo.in` and log in
2. Open Lab Data / Borehole list, confirm it loads
3. Run any one calculator (e.g. Bearing Capacity) and confirm it returns a result
4. If any documents are indexed, try a chat/search query against them

**Remaining manual check (Render dashboard, not code):** under `raahigeo-frontend` →
Settings → Custom Domains, confirm BOTH `raahigeo.in` and `www.raahigeo.in` show a
verified/active SSL status. `CORS_ORIGINS` already allows both, but if only one is
actually registered as a custom domain in Render, visitors on the other will hit a
DNS/certificate error before the request ever reaches CORS.

---

## Step 2 — 22 Aug 2026: Making data persistent (survive restart/redeploy)

**The situation found on inspection:** the persistence architecture was
*already fully built* in the code, in three independent, auto-switching
pieces — it just wasn't turned on yet:

| What | Where it lives today (not configured) | Where it lives once configured | Switches on |
|---|---|---|---|
| Borehole/lab data, documents metadata, chat history, calc logs, login | Local SQLite file (`backend/data/db/raahigeo.db`) | External Postgres (e.g. Supabase free tier) | `DATABASE_URL` env var |
| RAG search index (embedded chunks) | Local disk ChromaDB (`backend/data/chroma/`) | **pgvector, inside the same Postgres database** — no separate service | Automatically, the moment `DATABASE_URL` is Postgres (see `app/rag/vectorstore.py`) |
| Uploaded PDF files themselves | Local disk (`backend/data/uploads/`) | Supabase Storage (bucket `documents`) | `SUPABASE_URL` + `SUPABASE_SERVICE_KEY` env vars |

**Update from Raahi:** Render's `raahigeo-backend` service already had `DATABASE_URL`,
`SUPABASE_URL`, and `SUPABASE_SERVICE_KEY` set before this was looked into — so borehole/
lab data was already landing in Postgres.

**What was actually changed (small, code-review-only fix):**
- `backend/main.py`'s `/api/health` endpoint had a small bug: it only checked
  `CHROMA_API_KEY` to decide the `vector_store` status, so it kept reporting "local disk
  (WIPED...)" even after Postgres/pgvector was correctly active. Fixed to check Postgres
  first, and added a `file_storage` field (wasn't reported at all before).

**Live-verified (commit `7c97fa7`):** `GET /api/health` now shows:
```
"database": "external Postgres (persistent)"
"vector_store": "pgvector (persistent, same Postgres database)"
"file_storage": "Supabase Storage (persistent)"
```
All three confirmed persistent on the actual live deploy.

**Not done / still open:** the actual restart-survives-upload round-trip test (upload a
borehole → manually restart `raahigeo-backend` on Render → confirm it's still listed
afterwards) — recommended to Raahi as the final real-world confirmation.

---

## Step 1 — 21 Aug 2026: "Network error" on deployed frontend (CORS)

**Symptom:** Frontend deployed at the custom domain `raahigeo.in` showed
"Network error — could not reach the server" on API calls (Lab Data upload,
Borehole List, and potentially others), even though the backend itself was
healthy and reachable directly.

**Root cause:** the backend's default `CORS_ORIGINS` allowlist (`backend/app/config.py`)
never included `https://raahigeo.in` / `https://www.raahigeo.in` — only
`geomind-ai-1.onrender.com` + localhost. Browser blocked every cross-origin call before it
reached the server, surfacing to JS as a plain "network error", not a CORS-specific one.
`VITE_API_URL`, the frontend API client, the backend URL, and the Lab Data/Borehole List
endpoint logic were all checked and were correct — not the cause.

**Fix:** added `https://raahigeo.in,https://www.raahigeo.in` to the default `CORS_ORIGINS`
in `backend/app/config.py`, `backend/.env.example`, and `render.yaml`.

---

## Current overall status

RaahiGeo AI is a RAG-based geotechnical engineering assistant (React + FastAPI +
Google Gemini) deployed on Render free tier, live at the custom domain
`raahigeo.in` (frontend) with the backend on `geomind-ai.onrender.com`, and full
persistence configured via Supabase (Postgres + pgvector + Storage). The Batch
Analysis milestone (lab data import → calculators → matrix engine →
liquefaction/pile/lateral → report generation → pile groups → soil replacement →
comparison → method selection → formula versioning → full traceability →
performance hardening) is complete.

For full build history, architecture, known issues, and roadmap, see
`PROJECT_STATUS.md` in the repo root — that remains the single source of
truth; this file is a shorter pointer summary.
