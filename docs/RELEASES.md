\# StayEasy.ai — Release History



This file records every stable release of StayEasy.ai. Each release is a Git

annotated tag pointing at a verified commit. Tags are immutable; corrections

ship as new PATCH releases.



\---



\## v1.0.0 — 2026-12-10



\- \*\*Status:\*\* Stable. Deployed to production.

\- \*\*Commit:\*\* `636312d9393fbe5de62dae0c75c96b1c580b847f`

\- \*\*Date:\*\* 2026-12-10

\- \*\*Previous stable release:\*\* none (this is the first stable release)

\- \*\*Rollback target:\*\* not applicable — no prior tagged release

\- \*\*Rollback procedure:\*\* see \[ROLLBACK.md](ROLLBACK.md)



\### Included phases



\- Phases 0–10: full application build (auth, roles/permissions, hotels, rooms,

&#x20; reservations, housekeeping, maintenance, restaurant, guest experience,

&#x20; analytics, AI chat with tool calling and confirmations)

\- Phase 11.4: CORS locked to production frontend origin

\- Phase 11.5: monitoring (`/ready`, global exception handler, manual backup)

\- Phase 11.6: final security review — 6 cross-tenant isolation defects fixed

\- Phase 12.1: pilot — 27/27 non-INFO workflow checks pass; cross-tenant

&#x20; isolation verified live

\- Phase 12.2: bug-fix cycle — zero confirmed product defects



\### Verification evidence at this commit



| Check | Result | Step |

|---|---|---|

| Full test suite | \*\*1327 passed, 0 failed\*\* | 12.1 |

| Security review | 6 defects found + fixed; live verified | 11.6 |

| CORS preflight (frontend origin) | 200, explicit origin, credentials true | 11.6 / 12.1 |

| `/ready` (DB-aware health) | 200 `{"status":"ok","db":"ok"}` | 11.6 / 12.3 |

| Cross-tenant isolation | admin A cannot see hotel B users | 11.6 / 12.1 |

| Pilot workflows | 27 PASS / 0 FAIL / 4 INFO | 12.1 |



\### Known limitations (not blockers)



\- Real OpenRouter AI call not exercised in local pilot — `.env` key empty

\- Browser UI pilot not performed (API-level verified only)

\- Neon Free PITR window: \*\*6 hours\*\* — daily manual `pg\_dump` is mandatory

&#x20; (see Step 11.5 report). Not yet scheduled.

\- Restore test against a disposable Neon branch not yet exercised.

\- `frontend/package.json` version field still `0.1.0` — intentionally not

&#x20; bumped in this release (release version ≠ frontend package version;

&#x20; bump requires a rebuild + redeploy, deferred)



\---



\## How to add a new release



1\. Choose semantic version (MAJOR.MINOR.PATCH)

2\. Confirm target commit is deployed, verified, and all tests pass

3\. `git tag -a vX.Y.Z <commit-sha> -m "<release message>"`

4\. `git push origin vX.Y.Z`

5\. Append a new section above (this is the only file that changes at

&#x20;  release time)

6\. Update the previous release's "Rollback target" line



Never rewrite history. Never delete tags. Never re-tag an existing version.

