# Notes index

Persistent facts and hard-won knowledge about `dak`, one file per topic, for
anyone (human or agent) working on it. Rules for agents are in `AGENTS.md`;
known bugs and gaps are in `BUGS.md`; planned features are in `TODO.md`.

**Search here first.** Each line below says what a file covers, so you can
find the right one (or `grep -r` this folder) without reading them all.

The topics are not fixed: agents add, split, merge, rename and remove files
as the knowledge changes. Whenever you do, update this index in the same
change (one line per file, a one-line description of what it holds), and
fix every reference to a file you moved. Keep each file about one topic and
small enough to read at once; when one grows past a few hundred lines or
turns into a mix, split it. Put a new fact in the file whose topic it
belongs to, and create a new file when none does.

## FreeBSD builds and packaging

- [freebsd-cross-compile.md](freebsd-cross-compile.md) - checking, linking and
  building the FreeBSD binary from Linux: clang + lld, the sysroot from
  `base.txz` (by hand and in CI), cargo linker config, open items
- [freebsd-pkg-format.md](freebsd-pkg-format.md) - the `.pkg` format, the
  manifest schema, the leading-slash gotcha, validating with the real `pkg`
- [freebsd-jail-testing.md](freebsd-jail-testing.md) - testing a package in a
  bare jail, cleanup gotchas, and the four shared libraries `dak` needs at
  runtime
- [package-licences.md](package-licences.md) - the combined `debian/copyright`
  both `.deb`s and the `.pkg` ship, and the Debian/Ubuntu policy behind it
- [ci-downloads.md](ci-downloads.md) - verifying CI downloads (`base.txz`,
  rustup) and tools without pinned hashes
- [ci-advisories.md](ci-advisories.md) - the `cargo deny` advisory gate, `deny.toml`,
  the weekly GitHub Actions check and its issue, mirror settings
- [ttf-parser-risk.md](ttf-parser-risk.md) - the accepted advisory
  exception for the unmaintained `ttf-parser`, migration plan and triggers

## Device and runtime behaviour

- [device-reconnect.md](device-reconnect.md) - what each kind of disconnect
  looks like, the FreeBSD re-enumeration problem, the v0.14.1 hardware run
- [device-locks.md](device-locks.md) - the per-keypad `flock(2)` lock files
  and the kernel/filesystem behaviour behind their design
- [device-library-limits.md](device-library-limits.md) - inputs that make
  `mirajazz` panic or overflow and the config checks that avoid them
- [animated-images.md](animated-images.md) - measured redraw throughput,
  USB-bus traffic, shutdown and `ssh` gotchas for animated buttons
- [fonts.md](fonts.md) - drawable font formats, the startup glyph scan and
  its timings on real fonts
- [service.md](service.md) - the systemd user unit, XDG autostart, rescan
  hooks, and why there is no rc.d script

## Testing and examples

- [hardware-tests.md](hardware-tests.md) - the real-keypad test files, why
  they are split and serialized, and what was verified by hand
- [coverage.md](coverage.md) - measuring coverage with `cargo llvm-cov` and
  its gotchas
- [example-configs.md](example-configs.md) - checking `examples/*.json` and
  `config.json.example` without hardware, and pitfalls when writing them
