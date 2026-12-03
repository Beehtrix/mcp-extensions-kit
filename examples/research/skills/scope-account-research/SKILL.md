---
name: scope-account-research
description: Upload a synthetic account list and choose the scope of a source-backed research report.
---

Upload a UTF-8 CSV with a single `account_id` column and one synthetic account ID per row.
Use `A-01` or `A-02`. Pass the returned list ID to `research_accounts`.

Choose `account` to see the sector or `account_and_role` to include the responsible role.
Decline the form or cancel the task while it is waiting to stop research.
If client polling times out, keep the task ID to check or resume the same task.

When the task completes, read each report sentence and use its source ID
(`S-01` or `S-02`) to match it with the corresponding CSV row and local catalog entry.
Pass the report ID to `export_report`, then verify the size and SHA-256 of `report.csv`.
