---
name: run-bulk-ops
description: 'Run a bulk change campaign across Charmed HPC repositories with scripts/bulk-ops/bulk-ops.py from the hpc-team repository: clone the repository set, apply a change with exec, push branches to forks and open pull requests, then check status and merge. Use when asked to apply a change across many repositories, open bulk pull requests, or review and merge an existing campaign. Do NOT use when developing or debugging bulk-ops.py itself; use develop-bulk-ops instead.'
license: Apache-2.0
---

# Run a bulk-ops campaign

Apply one change across many Charmed HPC repositories and open, track,
and merge the resulting pull requests, using
`scripts/bulk-ops/bulk-ops.py` from a checkout of the hpc-team
repository. Run all commands from the hpc-team repository root.

Repository sets live in `scripts/bulk-ops/repos/` (`all`, `charms`,
`libs`, `not-team`): one `owner/repo` per line, `#` comments ignored. A
path to a file in the same format works anywhere a set name does. Work
happens on cached clones under `~/.cache/bulk-ops` (override with `-w`),
so every step is re-runnable and nothing is pushed until `push`.

## Process

### 1. Clone the set

```shell
scripts/bulk-ops/bulk-ops.py clone -s charms
```

Re-run to refresh: updating resets each clone to the latest default
branch and discards uncommitted changes.

### 2. Apply the change on a branch

The command after `--` runs at the root of each clone, so anything that
modifies the working tree works:

```shell
scripts/bulk-ops/bulk-ops.py exec -s charms -b chore/ubuntu-26-04 \
  -- sed -i 's/ubuntu-24.04/ubuntu-26.04/' charmcraft.yaml
```

With `-b` the branch is cut from a freshly fetched `origin/<default>`,
so the change applies to current upstream. Without `-b`, `exec` runs on
the clone's current state. Fix-ups afterwards are just edits in
`~/.cache/bulk-ops` - nothing is pushed yet.

Other example commands:

```shell
# Apply a prepared patch ($PWD expands in your shell before exec runs,
# so the patch can live anywhere)
-- git apply "$PWD/update-ci.patch"

# Delete a file everywhere
-- rm .github/workflows/stale.yaml

# Copy a whole directory of shared workflows
-- cp -r "$PWD/shared-workflows/." .github/workflows/

# Run a formatter or linter autofix
-- sh -c 'tofu fmt -recursive && ruff check --fix . || true'
```

Use `sh -c '...'` for shell features (globbing, pipes, `&&`); `$REPO`
and `$REPO_DIR` are set inside each clone for per-repository
customization. If `exec` fails on a repository, re-run with
`--interactive` (`-i`) to open a shell in that clone
(`git apply --3way`, fix markers, `git add`), then exit the shell to
continue; exit with no changes to mark it failed.

### 3. Preview, then push

```shell
# Prints the full staged diff per clone (absolute paths) and changes
# nothing:
scripts/bulk-ops/bulk-ops.py push -s charms -b chore/ubuntu-26-04 \
  -m "chore: update base to Ubuntu 26.04" --dry-run

# Commits, pushes each branch to a fork (created automatically), and
# opens or updates the pull requests:
scripts/bulk-ops/bulk-ops.py push -s charms -b chore/ubuntu-26-04 \
  -m "chore: update base to Ubuntu 26.04"
```

`push` opens real pull requests on `canonical/*` repositories. Always
run `--dry-run` first. Re-running `push` with the same branch
force-pushes and updates the existing pull requests rather than opening
duplicates, and repositories in the `failed` bucket are safe to re-run -
a re-run picks up commits a failed run left stranded.

Pull request bodies default to each repository's own template. `-e`
edits the body in your editor (one session per distinct template,
cached under `<workdir>/.bodies/<branch>/` and reused by later runs);
`--body`/`--body-file` set the text directly; `--no-cached-body` starts
over from the template.

### 4. Review and merge

```shell
scripts/bulk-ops/bulk-ops.py status -s charms -b chore/ubuntu-26-04
scripts/bulk-ops/bulk-ops.py merge -s charms -b chore/ubuntu-26-04 --auto
```

`status` prints one line per repository - name, pull request URL, GitHub
merge state, and review decision:

```
canonical/slurmutils    https://github.com/canonical/slurmutils/pull/93	CLEAN	no-review
```

Merge states are `CLEAN`, `UNSTABLE` (with failing/pending check counts,
e.g. `UNSTABLE (2 failed)`), `BLOCKED`, `BEHIND`, `DIRTY`, and `UNKNOWN`;
review decisions are `no-review`, `REVIEW_REQUIRED`, `APPROVED`, and
`CHANGES_REQUESTED`. `no open pull request` means the repository produced
no changes during `push`, or the pull request was closed or merged.
`-d`/`--diff` prints each pull request's diff under its status line.

`merge --approve` records a real approval on every pull request before
merging; GitHub refuses approvals on your own pull requests, so it only
works when reviewing someone else's campaign. `--auto` queues each pull
request to merge once required checks pass (needs auto-merge enabled in
the repository's settings). `--delete-branch` removes head branches
after merging.

See `scripts/bulk-ops/bulk-ops.py <command> --help` for all options and
`scripts/bulk-ops/README.md` for the full reference.

## Constraints

- DO NOT run a real `push` without a `--dry-run` review first.
- DO NOT use bulk-ops for a single repository - use `gh` directly.
