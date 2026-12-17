# AGENTS.md

Guidance for AI agents working in this repository.

## Repository

- `terraform/` — OpenTofu plans for Charmed HPC infrastructure. Check with
  `just validate` (the justfile lists all recipes).
- `scripts/gen-contrib` — generates per-repository CONTRIBUTING.md files.
- `scripts/bulk-ops/` — the bulk repository operations tool. Load the
  `run-bulk-ops` skill to run a campaign with it, or the
  `develop-bulk-ops` skill to change the tool itself.
- `.agents/skills/` — the team's agentic skills, usable from any project;
  see the README there for the full catalog.

## Conventions

- Every new source file gets the Apache-2.0 license header
  ("Copyright <year> Canonical Ltd.").
- Follow the conventional commit subjects configured in `.commitlintrc.yaml`.
