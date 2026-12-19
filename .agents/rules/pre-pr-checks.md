---
description: Block PR submit until pre-pr-checks pass; format before check; no truncated output
alwaysApply: true
---

# Pre-PR checks (required)

`pre-pr-checks` lives in **repository-helpers**, not in this repo. Resolve the clone once:

```bash
rh="${REPOSITORY_HELPERS_DIR:-$HOME/work/ai/repository-helpers}"
```

`pre-pr-checks` and the `submit-stack` wrapper both resolve their target from `$PWD`, so run from a feature worktree here they check and submit **this** repo, not the repository-helpers clone.

Before submitting a PR:

1. Run **`"${rh}/scripts/dev/pre-pr-checks"`** from this repo's feature worktree (must exit 0), then submit from the same worktree. Prefer **`"${rh}/scripts/dev/submit-stack"`**: it reruns pre-pr-checks, submits with the backend named in `.github/stacking-tool`, and waits for PR CI. For a bare submit when the marker is `gh-stack`, use **`gh stack submit --auto --open`** (without `--open` the PRs are drafts). Graphite is retired (repository-helpers#772): `merge-stack --help` says a `graphite` marker is refused, so stop and migrate it to `gh-stack` first (see `.agents/rules/stacking-tool.md`).

2. Do **not** submit if pre-pr-checks failed or was skipped. A skipped job is allowed **only** when the user has approved it for this PR: pass `PRE_PR_CHECKS_SKIP=job1,job2` (never a silent skip) and record the skipped jobs and the reason in the PR **Test plan**.

3. In the PR **Test plan**, note that `"${rh}/scripts/dev/pre-pr-checks"` passed (paste the final `==> pre-pr-checks passed` line from the full run).

4. Scripts must not leave changes on the **primary (main) worktree**.

## Desloppify (when the repo adopts it)

When the repo has `.github/ci/desloppify`, `pre-pr-checks` plans a `desloppify` job that runs the canonical quality gate (the helpers' `scripts/lib/ci-desloppify`). In the default `ratchet` mode it checks only the files you changed against the merge-base with `main`. In `full` mode (set by `mode` in `.github/ci/desloppify.json` or by `DESLOPPIFY_MODE`) it scans the whole repository. Do not open the PR while it fails: fix the findings it prints (in the changed files for `ratchet`, anywhere for `full`), commit, and re-run. Do not raise the repo's `.github/ci/desloppify.json` `allowlist` or `excludes`, or delete the wrapper, to make a finding go away, and use `PRE_PR_CHECKS_SKIP=desloppify` only with the user's approval, recorded in the PR **Test plan**. A repo with no supported language, or a diff with no code files, passes with a `SKIPPED:` notice, which is not a clean pass: nothing was checked. The version is pinned in the helpers' `scripts/lib/ci-desloppify`, which a consumer copies to `.github/ci/desloppify`. Bumping it is work for repository-helpers maintainers, not for a consumer repo: the helpers' `github-repo-lint` warns when the pin falls behind the newest release-age-eligible desloppify, and the consumer copy is re-synced from there.

## Apply formatters before check (required)

`pre-pr-checks` is **check-only** by default (e.g. `ruff format --check`, `cargo fmt -- --check`). After review-fix edits — especially string literals — **apply** formatters first, then run the gate:

```bash
# Python (match CI paths; adjust for the repo)
uv run ruff format .
# Rust
cargo fmt --all
# Then the gate
"${rh}/scripts/dev/pre-pr-checks"
# Or apply + check in one shot (mutates the worktree):
"${rh}/scripts/dev/pre-pr-checks" --fix
```

Commit any format-only diff before submit. Do **not** treat a green `pytest` / `ruff check` / partial job as a pre-PR pass.

## No truncated pre-PR output

Do **not** pipe `pre-pr-checks` to `tail` / `head`. Require exit **0** and the final `==> pre-pr-checks passed` line from the full run.

```bash
# ❌ Truncated — hides failures above the last few lines
"${rh}/scripts/dev/pre-pr-checks" 2>&1 | tail -8

# ✅ Full output + exit status
"${rh}/scripts/dev/pre-pr-checks"
```
