# Reusable GitHub Actions workflows

## Overview

This is the Charmed HPC organization's `.github` repository, published as
`canonical/hpc-team`. It maintains reusable GitHub Actions workflows and
composite actions for Charmed HPC repositories, the organization profile,
Terraform for organization management, and agent skills.

Consumers reference the reusable assets with
`canonical/hpc-team/.github/workflows/<workflow>.yaml@main` and
`canonical/hpc-team/.github/actions/<action>@main`.

The source layout is:

```text
.
├── .github
│   ├── workflows/          # Reusable and repo-internal workflows
│   ├── actions/            # Composite actions
│   │   ├── charmcraft-matrix/  # Charm build plan -> runner matrix
│   │   ├── publish-charm/      # Pack and upload one charm to Charmhub
│   │   └── setup-just/         # Legacy pinned-just installer
│   └── AGENTS.md           # This file
├── profile/                # Organization profile
├── terraform/              # Organization Terraform plans
└── .agents/skills/         # Agent skills for Charmed HPC repositories
```

The project uses:

- `just` as the task runner (see `justfile`), installed from a snap channel.
- `tofu` for the organization Terraform plans.
- `uv` to run Python scripts embedded in composite actions (PEP 723 inline
  script metadata, no repository-level Python dependencies).
- `craft-platforms` to compute Charmcraft build plans in
  `actions/charmcraft-matrix`.

## Reusable workflows and actions

### `charm-ci.yaml`

Static checks, unit tests, and integration tests for one or more charms.
The matrix is derived from each charm's `charmcraft.yaml` build plan and
exposed as the `matrix` workflow output (one entry per charm and
architecture). The integration tests fan out over architectures only, so
repos with a single shared test suite pay for one run per architecture.

Repos must provide `just unit` and `just integration` recipes; the
workflow runs them as-is on each job.

Usage on a pull request:

```yaml
name: CI
on:
  pull_request:
jobs:
  ci:
    uses: canonical/hpc-team/.github/workflows/charm-ci.yaml@main
```

The workflow installs the charm toolchain (`just`, `uv`, `charmcraft`) in
every job; the `*-channel` inputs select the snap channels, and
`setup-commands` runs after the toolchain for repo-specific extras. The
static checks come from `charmed-hpc-ci-v2.yaml`, a snap-channel variant
of `charmed-hpc-ci.yaml` (which is kept unchanged for existing consumers
until they migrate).

| Input | Default | Description |
|---|---|---|
| `setup-commands` | `""` | Commands to install additional repo-specific tools or override the pinned tool versions, run after the toolchain is installed in each job. Also forwarded to the static checks. |
| `free-disk-space` | `true` | Remove preinstalled SDKs and toolchains (Java, Haskell, .NET, Swift, Boost, and the runner tool cache) at the start of the integration tests. Disable for repos whose tests need them. |
| `just-channel` | `latest/stable` | just snap channel. |
| `ci-runner` | `ubuntu-26.04` | Runner label for the unit-test and matrix-preparation jobs. |
| `paths` | `charmcraft.yaml` | Glob patterns for Charmcraft project files, split on whitespace by the action. Monorepos pass e.g. `charms/*/charmcraft.yaml`. |
| `runners` | `{"amd64":"ubuntu-26.04","arm64":"ubuntu-26.04-arm"}` | JSON map of architecture to GitHub runner label. |
| `provider` | `lxd` | Juju provider for the integration tests. |
| `lxd-channel` | `5.21/stable` | LXD snap channel for the integration tests. |
| `juju-channel` | `3.6/stable` | Juju snap channel for the integration tests. |
| `charmcraft-channel` | `latest/stable` | charmcraft snap channel used by the checks, unit, and integration jobs. |
| `uv-channel` | `latest/stable` | uv snap channel used by the checks, unit, and integration jobs. |

| Output | Description |
|---|---|
| `matrix` | JSON matrix object with one `{charm, charm-path, architecture, runner}` entry per charm and architecture, for dependent jobs in the caller workflow. |

The integration jobs run once per architecture; recipes that need to know
the architecture can query the host machine (for example with `uname -m`
or `dpkg --print-architecture`).

### `charm-release.yaml`

Publishes one charm to Charmhub, once per architecture. The workflow is
charm-agnostic: single-charm repos call it directly, and monorepos call it
in a matrix job over their charms, passing the charm name and path per
matrix entry. Architectures are passed with the `runners` input.
Single-architecture charms need no architecture configuration at all;
mixed-architecture repos set `runners` per charm.

Usage on push to the default branch:

```yaml
name: Release to latest/edge
on:
  push:
    branches:
      - main
jobs:
  ci:
    uses: canonical/hpc-team/.github/workflows/charm-ci.yaml@main
  release:
    needs: ci
    uses: canonical/hpc-team/.github/workflows/charm-release.yaml@main
    permissions:
      contents: write
    with:
      charm-name: sssd
      runners: '{"amd64":"ubuntu-26.04","arm64":"ubuntu-26.04-arm"}'
    secrets:
      CHARMHUB_TOKEN: ${{ secrets.CHARMHUB_TOKEN }}
```

The calling job must grant `permissions: contents: write` so the release
can create git tags.

| Input | Default | Description |
|---|---|---|
| `charm-name` | required | Name of the charm to publish. |
| `charm-path` | `.` | Path to the charm directory to pack and upload. |
| `runners` | `{"amd64":"ubuntu-26.04"}` | JSON object mapping architecture names to GitHub runner labels to publish for. When empty, a single `amd64` entry on `ubuntu-26.04` is used. |
| `stage-commands` | `""` | Commands to prepare the charm before upload. Callers can interpolate matrix values (e.g. the charm name) directly. |
| `built-charm-path` | `""` | Path to pre-built charms as comma-separated values, passed verbatim to upload-charm. When set, the charm is not packed by upload-charm. |
| `channel` | `""` | Charmhub channel to publish to, computed from the git ref when empty. |
| `tag-prefix` | `""` | Prefix for the release git tag. Empty for unprefixed `rev<N>` tags; monorepos should pass the charm name per matrix entry. |
| `destructive-mode` | `true` | Pack directly on the runner instead of in a managed LXD instance. LXD is set up when `false`. |
| `just-channel` | `latest/stable` | just snap channel. |
| `charmcraft-channel` | `latest/stable` | charmcraft snap channel used to pack the charm. |
| `uv-channel` | `latest/stable` | uv snap channel used by the stage commands. |
| `lxd-channel` | `5.21/stable` | LXD snap channel used when `destructive-mode` is `false`. |

| Secret | Description |
|---|---|
| `CHARMHUB_TOKEN` | Charmhub credentials exported from `charmcraft login --export`. |

Monorepos list one matrix entry per charm. Entries without a `runners`
key fall back to the single-amd64 default, so only multi-architecture
charms need the key:

```yaml
release:
  strategy:
    fail-fast: false
    matrix:
      charm:
        - {name: slurmctld, path: _build/slurmctld}
        - {name: slurmd, path: _build/slurmd}
        - {name: slurmdbd, path: _build/slurmdbd}
        - {name: slurmrestd, path: _build/slurmrestd}
        - {name: sackd, path: _build/sackd}
  uses: canonical/hpc-team/.github/workflows/charm-release.yaml@main
  permissions:
    contents: write
  with:
    charm-name: ${{ matrix.charm.name }}
    charm-path: ${{ matrix.charm.path }}
    stage-commands: just repo stage ${{ matrix.charm.name }} --clean
    destructive-mode: false
    tag-prefix: ${{ matrix.charm.name }}
  secrets:
    CHARMHUB_TOKEN: ${{ secrets.CHARMCRAFT_AUTH }}
```

### `actions/publish-charm`

Composite action that packs and uploads one charm to Charmhub. Used by
`charm-release.yaml`, and usable directly in a hand-written matrix job.
The action installs the charm toolchain (`just`, `uv`, `charmcraft`),
runs optional stage commands, and uploads with
`canonical/charming-actions/upload-charm`. It does not check out the
repository: direct callers must run `actions/checkout` (and download any
pre-built artifacts) before invoking it.

| Input | Default | Description |
|---|---|---|
| `charm-path` | `.` | Path to the charm directory to pack and upload. |
| `stage-commands` | `""` | Commands to prepare the charm before upload. |
| `built-charm-path` | `""` | Path to pre-built charms as comma-separated values. When set, the charm is not packed by upload-charm. |
| `channel` | `""` | Charmhub channel to publish to, computed from the git ref when empty. |
| `tag-prefix` | `""` | Prefix for the release git tag. |
| `destructive-mode` | `true` | Pack directly on the runner instead of in a managed LXD instance. LXD is set up with `canonical/setup-lxd` when `false`. |
| `just-channel` | `latest/stable` | just snap channel. |
| `charmcraft-channel` | `latest/stable` | charmcraft snap channel used to pack the charm. |
| `uv-channel` | `latest/stable` | uv snap channel used by the stage commands. |
| `lxd-channel` | `5.21/stable` | LXD snap channel used when `destructive-mode` is `false`. |
| `credentials` | required | Charmhub credentials exported from `charmcraft login --export`. |
| `github-token` | required | GitHub token needed for automatic tagging when publishing. |

### `actions/charmcraft-matrix`

Composite action that maps the architectures of one or more charms to
GitHub runner labels by computing each charm's build plan from its
`charmcraft.yaml` with `craft-platforms`.

| Input | Default | Description |
|---|---|---|
| `paths` | `charmcraft.yaml` | Glob patterns for Charmcraft project files, split on whitespace by the action. |
| `runners` | `{"amd64":"ubuntu-26.04","arm64":"ubuntu-26.04-arm"}` | JSON map of architecture to GitHub runner label. |

Output `matrix` is a JSON object of `include` entries, one per charm and
build architecture:

```json
{
  "include": [
    {"charm": "sssd", "charm-path": ".", "architecture": "amd64", "runner": "ubuntu-26.04"},
    {"charm": "sssd", "charm-path": ".", "architecture": "arm64", "runner": "ubuntu-26.04-arm"}
  ]
}
```

The action requires a checkout of the consumer repository (it reads the
`charmcraft.yaml` files relative to the working directory) and a runner
with `snapd` (it installs `astral-uv` to run its Python script).

### `charmed-hpc-ci.yaml`

General CI for Charmed HPC repositories: inclusive naming check, commit
lint (on pull requests), `just check`, and optionally `just test`. This is
the legacy variant that pins `just` by version with the `setup-just`
action; new consumers should prefer `charmed-hpc-ci-v2.yaml`.

| Input | Default | Description |
|---|---|---|
| `setup-commands` | `""` | Commands to install repo-specific tools. |
| `run-test` | `true` | Run the `test` job (`just test`). |
| `just-version` | `1.59.0` | Pinned `just` version, installed with `setup-just`. |

### `charmed-hpc-ci-v2.yaml`

Same jobs as `charmed-hpc-ci.yaml`, but `just` is installed from a snap
channel instead of a pinned version. Kept alongside the legacy variant
until all consumers migrate; `charm-ci.yaml` uses this variant for its
static checks.

| Input | Default | Description |
|---|---|---|
| `setup-commands` | `""` | Commands to install repo-specific tools. |
| `run-test` | `true` | Run the `test` job (`just test`). |
| `just-channel` | `latest/stable` | just snap channel. |

### `publish-python-package.yaml`

Builds a Python package with `uv build` and publishes it to PyPI.

| Secret | Description |
|---|---|
| `PYPI_PUBLISH_TOKEN` | API token for authenticating and publishing to PyPI. Required. |

### `publish-monorepo-python-packages.yaml`

Detects version bumps in `pkg/*/pyproject.toml` between the pushed
commits, then builds and publishes each changed package to PyPI.

| Secret | Description |
|---|---|
| `PYPI_PUBLISH_TOKEN` | API token for authenticating and publishing to PyPI. Required. |

### `release-python-package.yaml`

Creates a git tag from the package version (`uv version --short`) if it
does not exist yet, and creates a GitHub release with generated notes.
Takes no inputs or secrets.

### `backport.yaml`

Backports merged pull requests labeled `backport` to the given branches
with `kiegroup/git-backporting`. Intended to be called on
`pull_request_target` events; callers must pass `secrets: inherit` so the
`UBUNTU_HPC_BOT_BACKPORT_PAT` secret is available.

| Input | Default | Description |
|---|---|---|
| `branches` | required | JSON array of branch names to backport merged commits to. |

### `tics-scan.yaml`

Runs the TIOBE TiCS scanner on the repository and uploads the results.

| Input | Default | Description |
|---|---|---|
| `project` | required | TiCS project name. |
| `test-command` | `just test unit` | Command that builds the project and runs coverage tests. |
| `runner` | `ubuntu-26.04` | GitHub Actions runner image. |
| `uv-version` | `0.12.x` | Version of uv to install. |

| Secret | Description |
|---|---|
| `TICSAUTHTOKEN` | TiCS authentication token. Required. |

### `update-org-labels.yaml`

Applies the Charmed HPC organization label configuration with OpenTofu.
Also runs on pushes to `main` in this repository.

| Secret | Description |
|---|---|
| `LABELS_TOKEN` | Token used to apply the organization labels. Required. |

### `actions/setup-just`

Composite action that installs a pinned version of `just` with
`extractions/setup-just`. New workflows should install `just` from a snap
channel instead; this action is kept for existing consumers until they
migrate.

| Input | Default | Description |
|---|---|---|
| `just-version` | `1.59.0` | Pinned `just` version. |

### Repo-internal workflows

`ci.yaml` (this repository's own CI) and `ssdlc-scanning.yaml` (scheduled
SBOM generation and security scanning) are maintained here but are not
intended for reuse by other repositories.

## Code style

Follow the conventions used by the existing workflows, plus:

### License headers

Every new source file (workflow, action, Python script) must carry the
Apache 2.0 license header at the top, with the copyright owner set to
Canonical Ltd. and the year to the current year. When editing an existing
file whose copyright year is stale, extend the range.

### Action references

Third-party actions must be pinned to a full commit SHA with a comment
recording the human-readable version, for example:

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
```

This prevents dependency-injection through mutable tags. When updating an
action, update both the SHA and the comment. References to this
repository's own reusable assets use `canonical/hpc-team/...@main`.

### Local references in reusable workflows

Do not use `./` paths for actions or workflows inside reusable workflows
and composite actions: they resolve against the caller's checkout, which
breaks cross-repo consumers. Use qualified
`canonical/hpc-team/.github/...@main` references instead.

### Toolchain installation

Install `just`, `uv`, and `charmcraft` from snap channels, selected with
`*-channel` inputs (default `latest/stable`). Do not pin tool versions and
do not use the `setup-just` action in new workflows; it is kept only for
existing consumers of `charmed-hpc-ci.yaml`.

### Permissions

Declare least-privilege `permissions` blocks. Test workflows use
`contents: read`; release jobs use `contents: write` for tagging, and
callers of release workflows must grant the same on the calling job.

### Python scripts in actions

Python scripts embedded in composite actions use PEP 723 inline script
metadata and run with `uv run`. Handle errors explicitly with `raise`
statements and intermediate variables rather than one-liners or ternary
expressions. Every public function must have a PEP 257 docstring and
explicit type annotations.

### Comments

Do __not__ add generic one-off comments throughout the main codebase. Do
add comments where they explain non-obvious constraints, such as the
cross-repo reference rule above.

## Build commands

```bash
just setup      # Initialize the Terraform plans (`tofu init`).
just check      # Apply static checks (`fmt` + `validate`).
just clean      # Remove Terraform state, lock files, and .terraform dirs.
just fmt        # Format the justfile and Terraform plans.
just validate   # Validate the Terraform plans.
just apply      # Apply the Terraform plans (needs CHARMED_HPC_ORG_PAT).
```

## Testing

Workflow and action changes are validated locally before pushing:

```bash
# Parse every workflow/action file.
python3 -c "import yaml; [yaml.safe_load(open(f)) for f in [...]]"

# Lint and format Python action scripts.
ruff check .github/actions/*/main.py
ruff format --check .github/actions/*/main.py

# Execute action scripts against consumer repositories.
uv run .github/actions/charmcraft-matrix/main.py --runners '{"amd64":"ubuntu-26.04"}' -- charmcraft.yaml
```

There is no unit test suite for the workflows themselves; validate changes
with a canary consumer repository (currently `sssd-operator`) before
rolling them out to the other Charmed HPC repositories.

## Development workflow

1. Implement the workflow or action change.
2. Validate it locally as described in the Testing section.
3. Update the contract documentation in this file for every new, changed,
   or removed input, output, or secret. The tables in this file must stay
   in sync with the actual workflow and action definitions.
4. Update the agent skills under `.agents/skills/` if the change affects
   anything they document (for example the just version compatibility
   statements).
5. Roll out to a canary consumer repository first, then to the remaining
   Charmed HPC repositories.

Legacy assets (`charmed-hpc-ci.yaml` and `actions/setup-just`) must not be
changed in ways that break existing consumers; they will be deleted once
all repositories migrate to the new workflows.

Pipe the output of shell commands to either `head` or `tail` to capture
the `stdout` and/or `stderr`.

## Commit conventions

Use Conventional Commits prefixes for commit messages:

- `feat:` -- New user-facing feature.
- `fix:` -- Bug fix.
- `test:` -- Add or modify tests only.
- `chore:` -- Maintenance tasks (formatting, dependency updates, etc.).
- `docs:` -- Documentation only.
- `refactor:` -- Code change that neither fixes a bug nor adds a feature.
- `ci:` -- CI/CD pipeline changes.

Scopes are allowed (for example, `chore(deps):`, `chore(fmt):`,
`feat(ldap):`).

### Commit trailers

- Commits must be signed off (`Signed-off-by:` trailer) **by the human**.
  Agents must never add a `Signed-off-by:` trailer on the human's behalf.
- Agents must include an `Assisted-by:` trailer identifying the agent and
  model.
- Order trailers as: `Assisted-by:` first, then the human's
  `Signed-off-by:` last (added by the human).

Format:

    Assisted-by: AGENT_NAME:MODEL_VERSION[:MODEL_VARIANT]

- `AGENT_NAME`: The AI tool (for example, `opencode`).
- `MODEL_VERSION`: The specific model version used.
- `MODEL_VARIANT`: The variant of the model version used (for example,
  `low`, `medium`, or `high`). Optional.

Other rules:

- Commit messages must be ASCII only.
- Keep PRs small and focused.
- Maintain a linear git history.
- All pre-commit checks must pass.
- Do not create new commits or open pull requests unless you are
  explicitly granted approval by the human-in-the-loop.

### Constraints

- Do __not__ add new dependencies beyond what is already used in the
  repository without approval.
- Do __not__ install anything with `apt` or `snap` on the development
  machine.
- Do __not__ run commands that require `sudo`.
- Do __not__ break existing consumers of the legacy assets
  (`charmed-hpc-ci.yaml`, `actions/setup-just`).
- All errors must be handled explicitly in Python code.

## Further information

- [`charming-actions`](https://github.com/canonical/charming-actions) --
  the `channel` and `upload-charm` actions used to publish charms.
- [`craft-platforms`](https://github.com/canonical/craft-platforms) --
  build plan computation used by `actions/charmcraft-matrix`.
- [`sssd-operator`](https://github.com/canonical/sssd-operator) -- the
  canary consumer for the charm workflows.
- [`slurm-charms`](https://github.com/canonical/slurm-charms) -- the
  monorepo consumer for the charm workflows.
