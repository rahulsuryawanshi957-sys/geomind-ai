# Architecture (audited from code)
- Frontend: React 18, TypeScript, Vite, Tailwind, react-router HashRouter. Routes in `src/App.tsx`; nav in `NAV_SECTIONS` (`components/Sidebar.tsx`), shared with MobileNav. API calls in `src/api/client.ts`. Theme via CSS variables in `index.css`.
- Backend: FastAPI (`backend/main.py`), routers in `app/routers` under `/api/*`, SQLAlchemy models in `app/models.py`.
- Database: Supabase Postgres with pgvector; files in Supabase Storage. New tables are created at startup by `create_all`; new columns need the `NEW_COLUMNS` list.
- Auth: one shared login, Bearer token, enforced by middleware for all `/api/*`. No per-user accounts.
- Deploy: Render, from GitHub. Frontend static site, backend web service.
- Reusable: FormulaLibrary page, TheorySection component, existing calculators, document search.

## Learning module boundary
`frontend/src/learning/`, `backend/app/routers/learning.py`, tables prefixed `learning_`. Existing calculators are called, never copied.
## Data rule
Training data (fictional) and real project data stay in separate tables. Values are tagged measured, derived, assumed or interpolated. Metro length is data, never hard-coded.
