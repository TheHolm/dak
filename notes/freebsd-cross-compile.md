# Cross-compiling dak for FreeBSD from Linux

How to check, link and build the FreeBSD binary on a Linux host (clang + lld, a sysroot taken from `base.txz`, cargo linker configuration), and how the same sysroot is built in CI.

Worked out and verified on a Debian 13 (trixie) Linux sandbox cross-compiling for, and testing against, a FreeBSD 14.5-RELEASE amd64 VM; CI later confirmed the sysroot list against 15.0 and 15.1. Re-verify version-specific details (library sonames, `base.txz` URLs) when the target release changes. FreeBSD backend bugs and fixes (`uhid` vs `hidraw`, the read-path thread leak) are in `vendor/README.md`, not here.

## What works without any extra setup

```sh
rustup target add x86_64-unknown-freebsd
cargo check --target x86_64-unknown-freebsd
```

This alone is enough to catch **all** compile-time/type errors (missing
`cfg` gates, API mismatches, etc.) - it's how the `vendor/async-hid-freebsd`
FreeBSD backend was developed and iterated on entirely from Linux, before any
sysroot existed. `cargo check` never invokes the linker, so it does not need
anything FreeBSD-specific installed.

**This is the cheap, fast CI check to run on every commit.** It would have
caught, for instance, the original "no FreeBSD backend in upstream
`async-hid`" problem instantly.

## What needs extra setup: actually linking a binary

`cargo build --target x86_64-unknown-freebsd` fails out of the box:

```
error: linking with `cc` failed: exit status: 1
/usr/bin/ld: cannot find -lexecinfo: No such file or directory
/usr/bin/ld: cannot find -lkvm: No such file or directory
/usr/bin/ld: cannot find -lmemstat: No such file or directory
/usr/bin/ld: cannot find -lprocstat: No such file or directory
/usr/bin/ld: cannot find -ldevstat: No such file or directory
```

These are **not `dak` dependencies** - they're baked into `rustc`'s own
default link args for the `x86_64-unknown-freebsd` target (for `libstd`'s
backtrace/stack-overflow-guard support), and none of them exist on a Linux
host. Cross-*linking* (unlike cross-*checking*) genuinely needs a FreeBSD
sysroot: real `.so`/`.a`/`.o` files from an actual FreeBSD system.

## Toolchain: use `clang` + `lld`, not GCC

GCC on Linux has no idea how to target FreeBSD. `clang` does, via `--target=`.
Install both:

```sh
apt-get install -y clang lld
```

## Building a sysroot

Pull the exact files needed from a real FreeBSD box (matching release/arch).
This list was derived by iterating on the linker's "cannot find" errors until
it succeeded - it is a minimal **link-time** set, not a minimal runtime set
(see [freebsd-jail-testing.md](freebsd-jail-testing.md) for what's
actually loaded at runtime, which is much smaller).

```
/lib/libc.so.7
/usr/lib/libc.so          # linker script: GROUP ( /lib/libc.so.7 /usr/lib/libc_nonshared.a )
/usr/lib/libc_nonshared.a
/lib/libm.so.5
/usr/lib/libm.so
/lib/libutil.so.9
/usr/lib/libutil.so
/lib/librt.so.1
/usr/lib/librt.so
/usr/lib/libexecinfo.so.1
/usr/lib/libexecinfo.so
/lib/libkvm.so.7
/usr/lib/libkvm.so
/usr/lib/libmemstat.so.3
/usr/lib/libmemstat.so
/usr/lib/libprocstat.so.1
/usr/lib/libprocstat.so
/lib/libdevstat.so.7
/usr/lib/libdevstat.so
/lib/libthr.so.3
/usr/lib/libthr.so        # <- easy to miss! libpthread.so -> libthr.so -> ../../lib/libthr.so.3
/usr/lib/libpthread.so    # the WHOLE symlink chain must exist, not just the final target
/lib/libgcc_s.so.1
/usr/lib/libgcc_s.so
/usr/lib/crt1.o
/usr/lib/Scrt1.o
/usr/lib/crti.o
/usr/lib/crtn.o
/usr/lib/crtbegin.o
/usr/lib/crtbeginS.o
/usr/lib/crtbeginT.o
/usr/lib/crtend.o
/usr/lib/crtendS.o
```

**Gotcha:** `usr/lib/libpthread.so` is a *relative* symlink to `libthr.so`
(not `libthr.so.3` directly). If you only copy the final target
(`/lib/libthr.so.3`) and forget the intermediate `usr/lib/libthr.so` symlink,
linking fails with `unable to find library -lpthread` even though
`libthr.so.3` is right there - the chain is broken. Copy the whole chain of
symlinks, not just where they eventually point.

Pull them (adjust the SSH target), preserving the `lib/` vs `usr/lib/`
layout, e.g. with `rsync --files-from`:

```sh
cat > /tmp/sysroot_files.txt <<'EOF'
/lib/libc.so.7
/usr/lib/libc.so
/usr/lib/libc_nonshared.a
/lib/libm.so.5
/usr/lib/libm.so
/lib/libutil.so.9
/usr/lib/libutil.so
/lib/librt.so.1
/usr/lib/librt.so
/usr/lib/libexecinfo.so.1
/usr/lib/libexecinfo.so
/lib/libkvm.so.7
/usr/lib/libkvm.so
/usr/lib/libmemstat.so.3
/usr/lib/libmemstat.so
/usr/lib/libprocstat.so.1
/usr/lib/libprocstat.so
/lib/libdevstat.so.7
/usr/lib/libdevstat.so
/lib/libthr.so.3
/usr/lib/libthr.so
/usr/lib/libpthread.so
/lib/libgcc_s.so.1
/usr/lib/libgcc_s.so
/usr/lib/crt1.o
/usr/lib/Scrt1.o
/usr/lib/crti.o
/usr/lib/crtn.o
/usr/lib/crtbegin.o
/usr/lib/crtbeginS.o
/usr/lib/crtbeginT.o
/usr/lib/crtend.o
/usr/lib/crtendS.o
EOF
rsync -avz --files-from=/tmp/sysroot_files.txt --relative <freebsd-host>:/ ./freebsd-sysroot/
```

## Building the same sysroot without a live FreeBSD host (CI)

`.woodpecker/release.yaml`'s `freebsd-pkg` step needs the same file list but
has no live FreeBSD box to `rsync` from - only outbound internet access. It
instead downloads a release's `base.txz` distribution set directly from
`download.freebsd.org` and extracts just the needed members with GNU tar's
selective extraction (`tar -xJf base.txz -C sysroot <member> <member> ...`).

This needs two adjustments relative to the `rsync` recipe above, both found
by actually downloading and inspecting a real FreeBSD **15.0-RELEASE**
`base.txz` (`tar -tvJf base.txz`, ~30k entries) after the CI step first
failed with every single member reporting "Not found in archive":

- **Every member needs a literal leading `./`** (e.g. `./lib/libc.so.7`, not
  `lib/libc.so.7` or `/lib/libc.so.7`) - `base.txz`'s tar members are all
  stored as `./lib/...`/`./usr/lib/...`, and GNU tar's selective extraction
  does **not** normalize away a missing/extra leading `./` when matching
  member names given on the command line - it needs an exact string match.
  (This is unrelated to the leading-slash `.pkg`-building gotcha in
  [freebsd-pkg-format.md](freebsd-pkg-format.md), which is
  about `-P`/`--transform` and tar member names on *write*, not `extract`
  argument matching on *read* - don't conflate the two.)
- **`libutil.so.9` is `libutil.so.10` in FreeBSD 15** (soname bump between
  14.5 and 15.0) - confirmed via `grep libutil /tmp/full_list.txt` against
  the real 15.0-RELEASE `base.txz`. Every other file in the list is
  unchanged between 14.5 and 15.0.

If a future FreeBSD release moves another soname, the same
download-and-`tar -tvJf`-grep process will find the new name - don't
re-guess from the 14.5 list.

## Cargo/linker configuration

`.cargo/config.toml` (this exact file is **gitignored** - see below - because
the sysroot path is machine-specific; regenerate it per-environment):

```toml
[target.x86_64-unknown-freebsd]
linker = "clang"
rustflags = [
    "-C", "link-arg=--target=x86_64-unknown-freebsd14",
    "-C", "link-arg=--sysroot=/absolute/path/to/freebsd-sysroot",
    "-C", "link-arg=-fuse-ld=lld",
    "-C", "link-arg=-B/absolute/path/to/freebsd-sysroot/usr/lib",
]
```

Notes:
- `--target=x86_64-unknown-freebsd14` is passed to **clang** (not rustc) so
  clang knows FreeBSD ABI/PIE defaults; the major version (`14`) is enough,
  no need for the full `14.5`.
- `-fuse-ld=lld` avoids relying on Linux's GNU `ld` needing to understand
  anything FreeBSD-specific; `lld` is target-agnostic at the ELF level as
  long as the input objects (which `rustc` already produced correctly for
  the FreeBSD target) are correct.
- `-B<sysroot>/usr/lib` helps clang find the CRT object files
  (`crt1.o`/`Scrt1.o`/`crtbegin*.o`/`crtend*.o`) alongside `--sysroot`.

For CI, generate this file dynamically (e.g. `envsubst` a template, or a
`build.rs`/shell step) rather than committing one with a baked-in path - or
use environment variables instead of a config file:
`CARGO_TARGET_X86_64_UNKNOWN_FREEBSD_LINKER=clang` and put the rest in
`RUSTFLAGS`.

## Build

```sh
cargo build --release --target x86_64-unknown-freebsd
```

Verify the output is a real FreeBSD binary:

```sh
readelf -h target/x86_64-unknown-freebsd/release/dak | grep 'OS/ABI'
# OS/ABI:  UNIX - FreeBSD
```

This binary is byte-for-byte a normal FreeBSD executable - it was copied to
a real FreeBSD 14.5 VM and ran correctly against real hardware, with
identical behavior (including the same clean-shutdown/no-thread-leak
properties) to one built natively on FreeBSD with `cargo build` there. There
is no meaningful functional difference between the cross-compiled and
natively-built binary.

## Alternatives not used (and why)

- **`cargo-zigbuild`**: considered but not tried. Zig bundles portable
  sysroots for several targets but FreeBSD support is not as mature/well-known
  as its Linux/macOS/Windows support. The manual-sysroot approach above is
  more predictable and was already proven to work in one pass once the right
  file list was found.
- **`pkg`/`libpkg` running on Linux directly**: not possible - `pkg` is a
  FreeBSD-native binary (syscalls, capsicum sandboxing, etc.) and Linux has no
  FreeBSD binary-compatibility layer (unlike FreeBSD's own Linux emulation
  layer, there's no equivalent the other way). This is why package building
  (see [freebsd-pkg-format.md](freebsd-pkg-format.md)) hand-constructs the `.pkg` format instead of trying to run real
  `pkg create`.

## Open items

- `cargo check --target x86_64-unknown-freebsd` needs no sysroot (see "What works
  without any extra setup") but no CI job runs it yet: the only pipelines are the
  tag-triggered `.woodpecker/release.yaml` and the monthly
  `.woodpecker/check-target-freshness.yaml`. It would be a fast check for every commit
  or pull request.
- Only `amd64` has been tried. The CI sysroot file list is verified against FreeBSD
  15.0 and 15.1 `base.txz`; the 14.5 details in this file were verified by hand.
  Re-verify library sonames and the `base.txz` URL shape for any other release or
  architecture.
- Whether newer upstream `mirajazz`/`async-hid` releases exist is not checked
  automatically; that is `TODO.md` item 1.
