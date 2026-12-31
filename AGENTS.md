# Agent notes

- Create git worktrees under `.worktrees/<slug>` (git-ignored), e.g. `git worktree add .worktrees/<slug> -b feat/<slug> main`.
- Never read, copy or commit spreadsheets or real household data; `oracle/` is private (see docs/SPEC.md section 2).
- Before merging a release-please PR, check the README images (`docs/images`) and `docs/GETTING-STARTED.md` against the release's changes; update them first in a separate PR (`just screenshots` recaptures the images).
