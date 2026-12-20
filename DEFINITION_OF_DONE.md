# Done

Every applicable requirement below is a gate, not a suggestion.

The documented inputs, selected asset, checksum handling, and environment
match what subsequent steps observe. Regression cases cover changed behavior.
The [contributor checks](CONTRIBUTING.md) pass and the action is tested from
the repository root on each supported target. Independent code review and
specification checks are completed on the final head with all valid findings
resolved, and any new runner requirement or change that requires a consumer
edit is called out explicitly.

## Live verifier

The live verifier exercises `frostney/setup-lwpt` as a consumer GitHub Actions
workflow would, running before handoff and, for a `merged` delivery, again on
the merge commit on `main`.

### Before handoff

- Run the contributor checks (`python3 -m unittest discover -s tests`,
  `shellcheck scripts/install.sh`, `actionlint`, `git diff --check`) and
  confirm `.github/workflows/ci.yml` (`fixtures` and all six `smoke` targets:
  `ubuntu-latest`, `ubuntu-24.04-arm`, `macos-15-intel`, `macos-latest`, and
  `windows-latest` for both `i386-win32` and `x86_64-win64`) passes on the
  final PR head.
- For changes affecting `action.yml` or `scripts/install.sh`, run at least one
  real consumer workflow (such as `frostney/duetto`'s `.github/workflows/pr.yml`
  on a test branch) green with `uses: frostney/setup-lwpt@<head SHA>` pinned to
  the changed commit.

### After merge (`merged` delivery)

- Wait for `.github/workflows/ci.yml` to pass on the merge commit on `main`.
- For changes affecting `action.yml` or `scripts/install.sh`, confirm a real
  consumer workflow (such as `frostney/duetto`'s `.github/workflows/pr.yml`)
  runs green with `uses: frostney/setup-lwpt@<merge SHA>` pinned to the merge
  commit. Bumping consumers' standing pins on their default branches is each
  consumer's own separate change.
- For docs- or CI-only changes that do not alter `action.yml` or
  `scripts/install.sh`, confirm the updated files and passing `ci.yml` on
  `main`.
