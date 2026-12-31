# Verifying CI downloads without pinned hashes

How `.woodpecker/release.yaml` verifies what it downloads (`base.txz`, rustup) and installs tools without pinning checksums.

`release.yaml` pins no checksums (they would need updating for every OS/toolchain
release). Instead:

- `base.txz`: `scripts/verify-freebsd-dist.sh` checks it against the release `MANIFEST`
  (tab separated: set, sha256, ...), and requires that MANIFEST to be byte-identical on
  download.freebsd.org and on every reachable mirror of `FREEBSD_MIRRORS` (default
  ftp.de.freebsd.org and mirror.aarnet.edu.au, both HTTPS with valid certificates as
  of 2026-09; ftp.uk.freebsd.org's certificate did not match). At least one mirror must
  answer. Checked live against 15.1-RELEASE.
- rustup (Ubuntu job): `scripts/fetch-verified.sh` against
  `static.rust-lang.org/.../rustup-init.sha256`, replacing `curl sh.rustup.rs | sh`.
- `cargo-deb` and `cargo-deny` are installed with fixed `--version`s (update them
  deliberately). The advisory gate is `cargo deny check advisories`; see
  [ci-advisories.md](ci-advisories.md). The one accepted exception is RUSTSEC-2026-0192
  (`ttf-parser`, via `ab_glyph`; see [ttf-parser-risk.md](ttf-parser-risk.md)).
  v1.0.1 dropped `chrono` (RUSTSEC-2026-0543).
- Docker images stay referenced by tag, not digest.
