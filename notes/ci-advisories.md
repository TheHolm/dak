# Dependency advisory check (cargo deny)

How dependencies are checked for security advisories: `deny.toml`, the release gate, the weekly GitHub Actions check on the mirror and the issue it keeps.

- **One policy, two runners.** `cargo deny check advisories` with `deny.toml` is the
  release gate (`deb-trixie` step of `.woodpecker/release.yaml`) and the weekly check
  (`.github/workflows/advisories.yml`). Both install the same pinned `cargo-deny` and use
  the same `rust:` image, so the weekly verdict is the release gate's;
  `tests/advisories.rs` checks they are kept in step. Only advisories are checked: no
  licence, ban or source checks (not configured).
- **What fails.** A security advisory, an unsound crate, an unmaintained crate or a
  yanked crate (`unsound = "all"`, `unmaintained = "all"`, `yanked = "deny"`), unless
  listed in `deny.toml`'s `ignore` with a reason. The only exception is RUSTSEC-2026-0192
  (`ttf-parser`), see [ttf-parser-risk.md](ttf-parser-risk.md); remove it when the crate
  is replaced. `tests/advisories.rs` (`deny_config_keeps_its_policy`) pins the exception
  list, so adding one means changing that test too. `[graph] targets` lists the Linux
  and FreeBSD triples so the vendored FreeBSD-only crates are included.
- **`cargo-deny` version.** 0.21.0, the newest release whose MSRV (1.89) the
  `rust:1.92-trixie` image satisfies; 0.22.x needs Rust 1.95. Raise the version and the
  image in both files together, then run the weekly workflow by hand.
- **A tag can fail on unchanged code.** `cargo deny` reads the live RustSec database and
  crates.io yank state, so an advisory published after a merge can fail the next tag.
  Run `cargo deny check advisories` on `master` right before tagging and fix with a
  targeted `cargo update -p <crate>`, not a blanket `cargo update`. A tag that already
  failed is not moved: the fix is a new patch release.
- **The weekly workflow** runs on the GitHub mirror only (`if: github.repository`
  guard), not on Woodpecker, which ignores `.github/`. Triggers: weekly, manual, and a
  push to `master` touching `Cargo.lock` or `deny.toml`. It uses no actions at all: the
  checkout is a plain `git fetch --depth 1` of `$GITHUB_SHA` from the public mirror (with
  `safe.directory`, since the workspace is mounted with another owner), and cargo-deny is
  installed afresh each run (no cache, a few minutes), so no outside code runs. The JSON
  report goes to stderr, not stdout.
- **The issue.** `scripts/advisory-issue.py` keeps one open issue labelled `cargo-deny`
  (opened, commented on when its hidden fingerprint changes, closed by a passing run)
  using only the built-in `GITHUB_TOKEN` and Debian trixie's `gh` 2.46. It refuses a
  report it cannot trust (no summary line, failing status without findings, summary count
  mismatch) and leaves the issue alone, so a run that could not fetch the advisory
  database never closes it. The issue is public: only the advisory ID, title (escaped),
  crate, version and fix go into it, never log lines or CI values. Fixtures are
  `tests/fixtures/cargo-deny-*.json` (real cargo-deny output, trimmed).
- **Never push from it.** The workflow must never push code or open pull requests: the
  Gitea push mirror overwrites GitHub. For the same reason Dependabot security updates
  stay off.
- **GitHub settings on the mirror** (`TheHolm/dak`), as tight as the workflow allows:
  Actions and Issues enabled; "Allow TheHolm actions and reusable workflows" (enough,
  as no action is used; adding one needs this setting and the test changed); "Require
  actions to be pinned to a full-length commit SHA" on; workflow permissions read-only by
  default (the workflow asks for `issues: write` itself); Actions may not create or
  approve pull requests.
- GitHub disables a scheduled workflow after 60 days without repository activity (with
  an email first); re-enable it in the mirror's Actions tab.
