# Sessions
## 1 (16 Dec 2026): Level 0
Done: read-only audit (App, nav, database, routers), control documents. Changed: PROJECT_CONTROL/, PROJECT_STATUS.md note. Not done: branch push (owner), Level 1.
## 2 (16 Dec 2026): Level 1
Added `frontend/src/learning/`, `/api/learning`, `learning_progress` table, nav entry, pilot lesson. Not built or run.
## 3 (16 Dec 2026): Level 1 v2
Audit: Level 1 v1 = lazy LearningPage, data.ts, EffectiveStress, /api/learning, learning_progress. All kept; world list moved to #/learning/reference. Added learning/world/ workspace. No backend change. Git history not inspected directly.
## 4 (16 Dec 2026): 3D metro
Added `frontend/public/metro-3d.html` (three.js r128 from CDN) in an iframe on the workspace; chainages in metro.ts aligned with it. Debt: the 3D page holds its own profile and fictional strata, not metro.ts; boreholes are not saved.
## 5 (16 Dec 2026): Level 2
Editable project (name, sections, lengths) saved in `learning_projects`; 3D built from that data. Levels per section kind are nominal assumptions. Boreholes not saved.
- Level 3 partial: IMPLEMENTED, build and live check pending.
