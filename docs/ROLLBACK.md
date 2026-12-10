\# StayEasy.ai — Rollback Procedure



Purpose: restore production to a previous stable release if v1.0.0 or a

future release fails after deploy. This document is the authoritative

procedure. Nothing here deletes tags or rewrites Git history.



\---



\## Quick reference



\- \*\*Current production:\*\* `v1.0.0` at `636312d9393fbe5de62dae0c75c96b1c580b847f`

\- \*\*Previous stable:\*\* none (v1.0.0 is the first stable release)

\- \*\*Next release will become v1.0.0's rollback target\*\*



\---



\## Step 1 — Identify the current release



```powershell

git -C '<repo>' describe --tags --exact-match HEAD 2>$null

\# or, on the production host (Render), check the deployed commit in the dashboard

