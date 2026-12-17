# Testing
- Level 0: documents only; no app code changed, so no tests were run.
- Before any merge: `cd frontend && npm install && npm run build`; `cd backend && pytest`.
## Risks
- No preview environment: Render deploys `main` only, and the database is shared with production.
- `npm run build` in Termux is not yet tried.
- Level 1: Python compile and TypeScript syntax check only. `npm run build`, pytest and live checks pending.
- Level 1: npm run build passed in Termux (16 Dec 2026). pytest not run.
- Level 1 v2: npm run build passed (16 Dec 2026). Merge approved by owner.
- 3D metro view: npm run build passed. Merge approved by owner.
- Level 2: npm run build passed. Merge approved by owner.
- Level 3 partial: npm run build passed. Merge approved by owner.
- Level 4 partial: npm run build passed. Merge approved by owner.
- 3D borehole and SPT: npm run build passed. Merge approved by owner.
