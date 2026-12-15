# Initial backlog

Dates are provisional; assign actual GitHub usernames and estimate at kickoff. P0 = MVP, P1 = useful, P2 = future.

| ID | Sprint | Owner | Priority | Story / acceptance criteria |
|---|---|---|---|---|
| RO-01 | 1 | A | P0 | Repo, develop, board, role decisions; all clone and open PR |
| RO-02 | 1 | B | P0 | Lab feasibility: read/edit/replace/read on R1, then 3 independent endpoints |
| RO-03 | 1 | A | P0 | API contract, database, seeded inventory; tests with fake adapter |
| RO-04 | 1 | B | P0 | Adapter session, capability checks, get-config; live read proof |
| RO-05 | 1 | A | P0 | Snapshot persistence and no-write-on-failed-backup unit test |
| RO-06 | 1 | C | P0 | React dashboard + API client; mock states and live health |
| RO-07 | 1 | D | P0 | Jenkins setup + first unit pipeline; one Webex bot and space |
| RO-08 | 2 | B | P0 | Three edits and independent managed-state verification |
| RO-09 | 2 | A | P0 | Transaction orchestration, per-device serialization, rollback status tests |
| RO-10 | 2 | C | P0 | Live change request/history/snapshot views; no reload; error handling |
| RO-11 | 2 | D | P0 | Real Webex notification after verified rollback; delivery separate |
| RO-12 | 2 | All | P0 | Real success + partial write rollback + policy failure; compare state |
| RO-13 | 2 | D | P0 | CI pass/fail evidence; test matrix and release review |
| RO-14 | 2 | All | P0 | README, references, PR evidence, final test reports and release |
| RO-15 | Later | C/A | P1 | Snapshot diff, manual restore with confirmation and fresh pre-restore snapshot |
| RO-16 | Later | A | P2 | Authenticated accounts/RBAC, external drift detection/AAA attribution |
| RO-17 | Later | B | P2 | Candidate/confirmed commit, vendor models, authorized virtual NOS forwarding tests |
| RO-18 | Later | A | P2 | Multi-device coordination, PostgreSQL/queue, production security |

Sprint 1 Dec 15–17: prove lab and basic snapshot increment; review and retrospective. Sprint 2 Dec 18–21: full change/rollback/Webex/CI increment; review, retrospective and release. Dec 22–28 documentation, demonstration and submission. Capture actual results continuously.
