# Roadmap (in order; no level starts before the previous one meets acceptance)
| Level | Scope | Depends on |
|---|---|---|
| 0 | Audit, branch, control docs | none |
| 1 | Nav entry, dashboard, 16 worlds list, lesson layout, progress | 0 |
| 2 | Concept links, formulas, glossary, quizzes, worked examples, search | 1 |
| 3 | World 1: Engineering Fundamentals | 2 |
| 4 | World 2: Engineering Geology | 3 |
| 5 | World 3: Site Investigation | 4 |
| 6 | World 4: Field Testing | 5 |
| 7 | Worlds 5, 6: Soil and Rock Laboratory | 5 |
| 8 | World 7: Geophysics | 4, 5 |
| 9 | Worlds 8, 9: Shallow and Deep Foundations | 6, 7 |
| 10 | Worlds 10, 11: Retaining, Ground Improvement | 9 |
| 11 | Worlds 12, 13, 14: Slopes, Excavation, Rock | 10 |
| 12 | World 15: Tunnels, Numerical Modelling | 11 |
| 13 | Virtual Geotechnical World | 8, 12 |
| 14 | Metro capstone (incl. World 16) | 13 |
| 15 | Real project workspace (Excel, CSV, AGS, gINT) | 14 |

## Level 0 acceptance
Architecture documented, control docs present, `learning` branch pushed to GitHub.
## Level 1 plan and acceptance
1. `frontend/src/learning/` holds pages, components and world data. Lazy-loaded.
2. Routes `#/learning`, `#/learning/:worldId`, `#/learning/:worldId/:lessonId`; one "Learning" entry in NAV_SECTIONS (serves desktop and mobile).
3. One real pilot lesson (Effective Stress) to prove the layout. No placeholder lessons; unbuilt worlds show NOT_STARTED.
4. Progress: new `learning_progress` table and `/api/learning` router.
Accept when: `npm run build` passes, backend tests pass, existing pages still work, progress survives re-login, mobile layout checked.
