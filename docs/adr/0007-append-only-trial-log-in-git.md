---
status: accepted
---

# Append-only trial log, one JSON + one parquet per trial, committed to git

Every trial writes two new files with a unique name (timestamp + config hash) in `trials/`, committed to git and
never edited or deleted (schema in `docs/trials.md`). The number of trials is the input of the DSR, so it must be
verifiable by anyone: a file per trial can be counted, and a deleted file shows in the pull request diff and stays
in the git history. New files with unique names also merge without conflicts when two branches log trials.

## Considered options

- **SQLite**, as the programming guidelines suggest for outputs: rejected. Git cannot merge two versions of a
  binary file, so merging two branches that both logged trials would keep one version and silently drop the other
  branch's trials from the count; and a deleted row leaves no trace in a diff. A local SQLite view can be rebuilt
  from the files, not committed.
- **Summary metrics only**: rejected. PBO, the effective number of trials and the block bootstrap need the full
  daily PnL.
