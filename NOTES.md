# NOTES.md

> **Disclaimer for agents:** this file is a working knowledge base, not
> user-facing documentation. It exists so agents (and humans) don't have to
> re-derive things by trial and error every time. It records *how things were
> figured out* - exact commands, gotchas, real error messages - not polished
> explanations. Treat it as a scratchpad of hard-won facts:
>
> - Prefer copy-pasteable commands over prose.
> - When you learn something new or find something here is stale/wrong, **fix
>   it in place** rather than leaving it to rot. Note the FreeBSD version /
>   host details things were verified against, since these facts can be
>   version-sensitive.
> - This is about **infrastructure** (cross-compiling, packaging, testing
>   without a full VM). Project-specific FreeBSD backend bugs/fixes (the
>   `uhid` vs `hidraw` story, the read-path thread-leak fix, etc.) live in
>   `vendor/README.md` instead - this file cross-references that one rather
>   than duplicating it.
> - Nothing here has been wired into actual CI yet (see the TODO section) -
>   it's the reconnaissance for building that.

All of sections 1-5 below was worked out and verified on: a Debian 13
(trixie) Linux sandbox (no root filesystem access beyond apt/rustup)
cross-compiling for, and testing against, a FreeBSD 14.5-RELEASE amd64 VM.
Re-verify version-specific details (library sonames, jail base.txz URL,
etc.) if the target FreeBSD release changes. Section 6 is unrelated
(animated button images against real Linux-attached hardware, not
FreeBSD/cross-compiling) and states its own environment inline.

## Table of contents

1. [Cross-compiling `dak` for FreeBSD from Linux](#1-cross-compiling-dak-for-freebsd-from-linux)
2. [Building a FreeBSD `.pkg` on Linux](#2-building-a-freebsd-pkg-on-linux)
3. [Testing a package without a full VM (jails)](#3-testing-a-package-without-a-full-vm-jails)
4. [`dak`'s actual runtime dependencies on FreeBSD](#4-daks-actual-runtime-dependencies-on-freebsd)
5. [CI TODO / open questions](#5-ci-todo--open-questions)
6. [Animated button images: real-hardware findings](#6-animated-button-images-real-hardware-findings)
7. [Device disconnect/reconnect on FreeBSD](#7-device-disconnectreconnect-on-freebsd)
8. [Package licence files (`debian/copyright`)](#8-package-licence-files-debiancopyright)
9. [Font formats and the startup glyph scan](#9-font-formats-and-the-startup-glyph-scan)
10. [Device lock files shared between users](#10-device-lock-files-shared-between-users)
11. [Running as a service (systemd, autostart, hooks)](#11-running-as-a-service-systemd-autostart-hooks)
12. [Measuring test coverage](#12-measuring-test-coverage)
13. [Device library limits dak keeps away from](#13-device-library-limits-dak-keeps-away-from)
14. [Verifying CI downloads without pinned hashes](#14-verifying-ci-downloads-without-pinned-hashes)
15. [Writing and checking example configs](#15-writing-and-checking-example-configs)

---

## 1. Cross-compiling `dak` for FreeBSD from Linux

### 1.1 What works without any extra setup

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

### 1.2 What needs extra setup: actually linking a binary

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

### 1.3 Toolchain: use `clang` + `lld`, not GCC

GCC on Linux has no idea how to target FreeBSD. `clang` does, via `--target=`.
Install both:

```sh
apt-get install -y clang lld
```

### 1.4 Building a sysroot

Pull the exact files needed from a real FreeBSD box (matching release/arch).
This list was derived by iterating on the linker's "cannot find" errors until
it succeeded - it is a minimal **link-time** set, not a minimal runtime set
(see [section 4](#4-daks-actual-runtime-dependencies-on-freebsd) for what's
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

### 1.4a Building the same sysroot without a live FreeBSD host (CI)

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
  (This is unrelated to the section 2.1 `.pkg`-building gotcha, which is
  about `-P`/`--transform` and tar member names on *write*, not `extract`
  argument matching on *read* - don't conflate the two.)
- **`libutil.so.9` is `libutil.so.10` in FreeBSD 15** (soname bump between
  14.5 and 15.0) - confirmed via `grep libutil /tmp/full_list.txt` against
  the real 15.0-RELEASE `base.txz`. Every other file in the list is
  unchanged between 14.5 and 15.0.

If a future FreeBSD release moves another soname, the same
download-and-`tar -tvJf`-grep process will find the new name - don't
re-guess from the 14.5 list.

### 1.5 Cargo/linker configuration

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

### 1.6 Build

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

### 1.7 Alternatives not used (and why)

- **`cargo-zigbuild`**: considered but not tried. Zig bundles portable
  sysroots for several targets but FreeBSD support is not as mature/well-known
  as its Linux/macOS/Windows support. The manual-sysroot approach above is
  more predictable and was already proven to work in one pass once the right
  file list was found.
- **`pkg`/`libpkg` running on Linux directly**: not possible - `pkg` is a
  FreeBSD-native binary (syscalls, capsicum sandboxing, etc.) and Linux has no
  FreeBSD binary-compatibility layer (unlike FreeBSD's own Linux emulation
  layer, there's no equivalent the other way). This is why package building
  (section 2) hand-constructs the `.pkg` format instead of trying to run real
  `pkg create`.

---

## 2. Building a FreeBSD `.pkg` on Linux

No FreeBSD needed at all for this - verified by round-tripping through the
*real* `pkg` tool on a FreeBSD VM (`pkg add`, `pkg info -l`, `pkg check -s`,
`pkg delete` all worked correctly against a package built by the recipe
below).

### 2.1 Format (reverse-engineered from a real package)

A `.pkg` file is a **zstd-compressed tar archive** (modern `pkg`, FreeBSD
14.x; older releases used `.txz` = xz instead of zstd - check
`xxd yourfile.pkg | head -1`: zstd magic is `28 b5 2f fd`, xz magic is
`fd 37 7a 58 5a`). Confirmed by pulling a real cached package from
`/var/cache/pkg/*.pkg` and inspecting it:

```sh
zstd -dc somepackage.pkg | tar tvf -
```

Contents, in order:
1. `+MANIFEST` - full JSON manifest (see schema below), stored **without** a
   leading slash, at the tar root.
2. `+COMPACT_MANIFEST` - the same JSON minus the `files` and `scripts` keys
   (used for repo catalog browsing without downloading the full package).
   Also no leading slash.
3. The actual files, at their **absolute install paths, WITH a leading
   slash** in the tar member name (e.g. `/usr/local/bin/dak`), owned by
   `root`/`wheel` (uid/gid 0/0), with real permission bits.

**Gotcha (cost real debugging time):** if the real files are stored in the
tar *without* a leading slash (e.g. `usr/local/bin/dak`), `pkg add` fails
with:

```
pkg: File //usr/local/bin/dak not specified in the manifest
```

(note the double slash - `pkg` prepends `/` when checking, so a relative tar
entry name mismatches the manifest's absolute key.) The fix is to give the
files a real leading slash in the tar. With GNU `tar`, this needs
`-P` (`--absolute-names`, so tar doesn't strip a leading `/` for safety) plus
`--transform 's,^usr/,/usr/,'` (anchored so it does *not* also mangle
`+MANIFEST`/`+COMPACT_MANIFEST`, which must stay slash-less). Anchoring to
`^usr/` also makes the transform safely idempotent if it ends up applied more
than once (GNU tar's `--transform` accumulates across the whole command line
rather than applying positionally per-file the way `-C` does - if you build
the tar command by looping and appending `--transform` once per file, it
gets applied multiple times to *everything*, including files added earlier
in the argument list; an anchored, idempotent transform sidesteps needing to
reason about that).

### 2.2 Manifest schema (fields seen in a real manifest)

```json
{
  "name": "dak",
  "origin": "sysutils/dak",
  "version": "0.6.0",
  "comment": "short one-liner",
  "maintainer": "you@example.com",
  "www": "https://...",
  "abi": "FreeBSD:14:amd64",
  "arch": "freebsd:14:x86:64",
  "prefix": "/usr/local",
  "flatsize": 1234567,
  "licenselogic": "single",
  "licenses": ["AGPL3"],
  "desc": "longer, possibly multi-line description",
  "categories": ["sysutils"],
  "deps": {"other-pkg": {"origin": "category/other-pkg", "version": "1.0"}},
  "shlibs_required": ["libfoo.so.1"],
  "files": {
    "/usr/local/bin/dak": {
      "sum": "1$<sha256 hex of file contents>",
      "uname": "root",
      "gname": "wheel",
      "perm": "0555",
      "mtime": 1234567890
    },
    "/usr/local/bin/symlink-example": {
      "sum": "...",
      "uname": "root",
      "gname": "wheel",
      "perm": "0755",
      "symlink_target": "dak",
      "mtime": 1234567890
    }
  },
  "scripts": {"post-install": "shell code", "post-deinstall": "shell code"}
}
```

Notes:
- `sum` is `"1$" + sha256_hexdigest(file_bytes)` - the `1$` is a hash-format
  version prefix.
- `perm` is a **4-digit octal string**, e.g. `"0555"`, not a bare number.
- `abi` and `arch` use different casing/separator conventions from each
  other (`FreeBSD:14:amd64` vs `freebsd:14:x86:64`) - copy both exactly as
  shown, don't try to derive one from the other.
- `deps`/`shlibs_required` were empty/omittable for `dak` (it only links
  base-system libraries, which `pkg` doesn't model as installable
  dependencies) - only add them if actually needed.
- Field order in the JSON does not matter (verified: `pkg` does not
  re-validate manifest field ordering, and the per-file `sum` hashes file
  *content*, not the manifest itself).

### 2.3 Minimal build recipe (Python, using only `tar`/`zstd`/stdlib)

```python
#!/usr/bin/env python3
import hashlib, json, os, subprocess

ROOT = "./stage-root"        # files laid out at their final install paths
OUT = "./dak-0.6.0.pkg"
FILES = {                     # path -> octal perm
    "/usr/local/bin/dak": 0o555,
    "/usr/local/share/doc/dak/README.markdown": 0o644,
}

def sha256_of(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

files_manifest, flatsize = {}, 0
for rel, perm in FILES.items():
    st = os.stat(ROOT + rel)
    flatsize += st.st_size
    files_manifest[rel] = {
        "sum": "1$" + sha256_of(ROOT + rel),
        "uname": "root", "gname": "wheel",
        "perm": oct(perm)[2:].zfill(4), "mtime": int(st.st_mtime),
    }

manifest = {
    "name": "dak", "origin": "sysutils/dak", "version": "0.6.0",
    "comment": "...", "maintainer": "...", "www": "...",
    "abi": "FreeBSD:14:amd64", "arch": "freebsd:14:x86:64",
    "prefix": "/usr/local", "flatsize": flatsize,
    "licenselogic": "single", "licenses": ["AGPL3"],
    "desc": "...", "categories": ["sysutils"],
    "files": files_manifest,
}
compact = {k: v for k, v in manifest.items() if k not in ("files", "scripts")}

os.makedirs("stage", exist_ok=True)
json.dump(manifest, open("stage/+MANIFEST", "w"), separators=(",", ":"))
json.dump(compact, open("stage/+COMPACT_MANIFEST", "w"), separators=(",", ":"))

tar_cmd = ["tar", "--numeric-owner", "--owner=0", "--group=0",
           "-P", "--transform=s,^usr/,/usr/,",
           "-C", "stage", "-cf", "-", "+MANIFEST", "+COMPACT_MANIFEST"]
for rel in FILES:
    tar_cmd += ["-C", os.path.abspath(ROOT), rel.lstrip("/")]

with open(OUT, "wb") as out:
    p1 = subprocess.Popen(tar_cmd, stdout=subprocess.PIPE)
    subprocess.run(["zstd", "-19", "-q", "-c"], stdin=p1.stdout, stdout=out)
    p1.wait()
```

**Gotcha (found later, when this recipe was promoted into
`scripts/build-freebsd-pkg.py` and actually exercised in real CI - the
throwaway version above was hand-run once and happened not to hit this,
which is why it isn't flagged in section 2.4 below):** GNU tar's `-C` is
positional/cumulative, not reset per use - a later `-C <relative-dir>`
resolves **relative to wherever the previous `-C` left tar's directory
context**, not the original invocation cwd. This command has `-C stage`
first (for the manifest files), then `-C <ROOT>` for every staged file - if
`ROOT` is relative, tar looks for it *inside* `stage/`, not next to it, and
fails with `tar: <ROOT>: Cannot open: No such file or directory`. Fix (also
already applied above): pass `-C` an **absolute** path
(`os.path.abspath(ROOT)`) once more than one `-C` appears in the same tar
invocation.

(This is the exact shape of the script used and validated against the real
`pkg` tool - see section 2.4. It was a throwaway script, not committed
anywhere; extend the `FILES` dict with whatever docs/licenses/examples a
release actually needs.)

### 2.4 Validating the result

Round-trip through the real `pkg` tool (needs a FreeBSD host/VM/jail - see
section 3 for testing without a *full* VM):

```sh
pkg add ./dak-0.6.0.pkg          # install
pkg info -l dak                  # lists installed files - cross-check
pkg check -s dak                 # verifies checksums match
pkg delete -y dak                # clean removal, verify nothing left behind
```

All four passed cleanly on the first correctly-formatted attempt (after
fixing the leading-slash gotcha above).

---

## 3. Testing a package without a full VM (jails)

A FreeBSD **jail** with a fresh base system is a good, cheap way to verify a
package's *runtime* dependencies are complete (as opposed to link-time
dependencies, which can be a superset - see section 4) - much lighter than
spinning up a whole new VM, and it still needs to run on an actual FreeBSD
host/kernel (jails are not containers in the Linux sense - they share the
host FreeBSD kernel, so this step cannot be done from Linux).

### 3.1 Fetch a minimal base system

```sh
mkdir -p /jails/daktest
cd /jails/daktest
fetch https://download.freebsd.org/releases/amd64/amd64/14.5-RELEASE/base.txz
sudo tar -xf base.txz -C .
rm base.txz   # may need sudo depending on how it was fetched
```

(~679MB extracted for 14.5-RELEASE base; ~154MB compressed download.)

### 3.2 Install the package into the jail root - no bootstrap needed

`pkg`'s `-r` flag installs into an arbitrary root without needing `pkg`
itself present there:

```sh
sudo pkg -r /jails/daktest add ./dak-0.6.0.pkg
```

### 3.3 Run something inside the jail

```sh
sudo jail -c path=/jails/daktest mount.devfs host.hostname=daktest ip4=inherit \
    command=/usr/local/bin/dak --help

# Check actual runtime shared-library resolution:
sudo jail -c path=/jails/daktest mount.devfs host.hostname=daktest ip4=inherit \
    command=/usr/bin/ldd /usr/local/bin/dak
```

If a required shared library were missing from the package's dependency
chain, this would fail with a dynamic-linker error (`Shared object "libX.so"
not found`) instead of running the program - a clean run (even one that ends
in an expected *application-level* error, like "no compatible devices
found" when there's no USB access from inside the jail) confirms nothing is
missing.

### 3.4 Cleanup gotchas

```sh
sudo umount /jails/daktest/dev   # may need running twice - devfs got double-mounted
                                   # once in testing; harmless to run twice, umount
                                   # just no-ops/errors on the second call if already gone
sudo chflags -R noschg /jails/daktest   # base-system files ship with the
                                          # system-immutable flag set (init, login,
                                          # su, passwd, libc.so.7, ld-elf.so.1, ...) -
                                          # plain `rm -rf` fails on all of them with
                                          # "Operation not permitted" until cleared
sudo rm -rf /jails/daktest
```

---

## 4. `dak`'s actual runtime dependencies on FreeBSD

Verified via `ldd` inside a bare jail (section 3): only **4** shared objects
are actually loaded at runtime, despite the much longer link-time library
list in section 1.4:

```
libthr.so.3    (pthreads)
libgcc_s.so.1  (compiler runtime, unwinding)
libc.so.7
libm.so.5
```

The extra link-time-only libraries (`libexecinfo`, `libkvm`, `libmemstat`,
`libprocstat`, `libdevstat`) are part of `rustc`'s default FreeBSD link flags
(for `libstd`'s backtrace machinery) but get dropped from the final binary's
`DT_NEEDED` list by the linker's `--as-needed` flag, since `dak` never
actually calls into them. **They're still required at link time** (the
linker needs to find and open them to resolve/verify symbols even if none end
up used) **but not at install/runtime time** - don't be tempted to skip
fetching them into the sysroot just because `ldd` doesn't list them.

This means a `.pkg`'s `shlibs_required` field could, if populated at all,
correctly list just those 4 - though `pkg` seems to tolerate omitting it
entirely for a binary that only depends on base-system libraries (verified:
`dak`'s test package had no `shlibs_required` key at all and installed/ran
fine).

---

## 5. CI TODO / open questions

Nothing below is implemented yet - this is a punch list for whoever wires
this into an actual CI pipeline.

- [ ] Decide where the FreeBSD sysroot for CI comes from: re-derive it fresh
      from a FreeBSD container/VM image on every run (slow but always
      correct), or cache a pre-built tarball of it (fast but needs a process
      for detecting when it's stale against a new FreeBSD release).
- [ ] `cargo check --target x86_64-unknown-freebsd` needs no sysroot at all -
      this should be a fast, mandatory CI job on every PR (see 1.1).
- [ ] Full `cargo build --target x86_64-unknown-freebsd` (needing the
      sysroot) could be a slower, separate/optional job.
- [ ] No automated check exists yet for "did `vendor/mirajazz-freebsd` or
      `vendor/async-hid-freebsd` fall behind a newer upstream crates.io
      release" (this is also item 1 in `TODO.md`) -
      would be good to fold into the same CI effort.
- [ ] The `.pkg`-building script currently only exists as a throwaway; if
      packages become a real release artifact, promote the recipe in
      section 2.3 into a real, tested script under version control (with
      real metadata, not placeholders).
- [ ] Jail-based dependency testing (section 3) isn't automated - could be
      turned into a script that fetches base.txz once, caches it, and
      re-runs the install+ldd+run dance per package build.
- [ ] Nothing here has been tried on FreeBSD architectures other than
      `amd64`, or FreeBSD releases other than 14.5 - version/arch-specific
      details (library sonames, `base.txz` URL shape, jail cleanup
      specifics) may need re-verification.

---

## 6. Animated button images: real-hardware findings

Verified on a real Ajazz AKP03E (protocol v2, VID:PID `0300:3002`) over SSH
against a Linux (Debian 13) test VM, using throwaway (never committed)
example binaries that pushed a drawn-not-static animation to button images
each frame instead of the usual "set once, leave it" usage. Buttons here
means the first 6 device-relative keys (0-5) - the screen-capable ones on
this device model; keys 6-8 have no display at all.

### Sustained throughput: 30fps across 6 buttons is free

A steady 30fps update of all 6 button screens at once ran for a full 3 hours
straight with **zero** HID write errors and **zero** fps dips - averaged
exactly 30.00fps for the entire run, every one of 360 logged 30-second
windows on target, no slowdown trend. Each frame (6 images staged +
1 shared `flush()`) cost ~12ms average / ~24ms worst case, comfortably
inside the 33ms/frame budget. Conclusion: 30fps on every screen at once is
solidly within this device's capability for as long as you'd want to run it,
not just a short demo.

### Max throughput and where the real bottleneck is

Removing all pacing (push frames as fast as the code + device allow) on the
same 6 buttons sustained **~85fps**, not much more - and the reason why is
useful:

- Per frame: encode (draw + JPEG-encode 6 images) ~1.9ms (~16%) vs. HID
  transfer (write + flush) ~9.9ms (~84%). Transfer dominates completely;
  encoding is nearly free.
- Process CPU usage: ~31% of *one* core, with 2 cores available - nowhere
  near CPU-bound.
- Actual USB-bus utilization (measured via `usbmon`, see below): only
  **~2.7%** of the 480Mbit/s High-Speed link.
- What *is* saturated: the rate of individual HID reports going out -
  **~1,600 reports/sec (~0.62ms/report)**, matching the observed frame rate
  almost exactly (a 6-button frame takes ~19 reports: a "BAT" header +
  ~2 image-data chunks per button, plus one shared "STP" flush report).

So the bottleneck is neither this host's CPU nor raw USB bandwidth - it's
the **number of individual HID reports per update**, each a fixed 1024-byte
interrupt-OUT transaction (protocol v2's `packet_size` is 1024) regardless of
how little of that report is meaningful payload. A short command (the image
header, the flush) costs exactly as much wire time as a full data chunk.
This means: fewer, larger writes would help throughput far more than a
faster host, less CPU work, or smaller images - there's currently no way to
batch multiple buttons' image data into fewer reports (mirajazz's
`send_image` always emits one "BAT" header per button), so this is a
protocol-level ceiling, not something dak's own code controls.

### Gotcha: `Device::shutdown()` blanks the display like `sleep()`

`Device::shutdown()`'s final wire command is byte-for-byte the same as
`Device::sleep()` (`"HAN"`). A test/demo that runs for a fixed duration and
then calls `shutdown()` will have already gone dark by the time a human
actually looks at the screen, since there's essentially always some delay
between "the program finished" and "someone checks" - this bit a first
attempt at an animation demo (ran, finished, blanked, all within the time it
took to report back "done"). Fix: for anything meant to be *watched live*,
loop until interrupted (SIGINT/`kill -INT <pid>`) instead of a fixed
duration, so there's a real window to look during which the screen is
still lit and updating.

### mirajazz tip: getting the encoded byte size

`Device::set_button_image` (and the `ButtonDevice` trait dak wraps it with)
hides the encoded JPEG size - it encodes and caches internally, returning
only `Result<(), _>`. Both `mirajazz::images::convert_image_with_format`
(the `pub fn` that does the encoding) and `Device::write_image` (the
`pub` method that stages already-encoded bytes, which
`set_button_image` calls internally after encoding) are public, so calling
them directly instead - encode yourself, then stage the bytes - gets you the
byte count for free, with an identical wire format either way.

### Gotcha: backgrounding a job over a non-interactive `ssh` doesn't reliably detach it

`ssh host 'nohup cmd >log 2>&1 </dev/null & disown; ...'` does start `cmd`
detached on the remote host correctly, **but** the invoking `ssh` command
itself can hang/block well past the point where the remote shell has
finished its own script - don't assume it returning promptly is required or
even expected; verify independently with a fresh `ssh host pgrep ...`
instead of trusting the return of the command that launched the background
job.

The converse bit harder: a local "poll until the remote job finishes" loop
(`ssh host 'while pgrep ...; do sleep 60; done; ...'`) that gets force-killed
from the *local* side (e.g. a tool's own timeout) does not necessarily kill
the *remote* loop - it can be left running as an orphan on the VM
indefinitely. Observed directly: such a loop kept polling for ~7 hours after
the process it was waiting for had already exited (and the loop's own exit
condition had been true the whole time) simply because nothing ever
re-connected to check on it or kill it. Always explicitly check for (and
clean up) stray remote processes after this pattern - killing/timing-out the
local side is not sufficient.

### Measuring real USB-bus traffic with `usbmon`

Independent of whatever the app itself reports, the kernel's `usbmon`
facility gives ground-truth bytes/URBs on the wire:

```sh
# one-time, needs root:
/sbin/modprobe usbmon        # full path: kmod's modprobe may not be on a non-root PATH via `su -c`

# find which USB bus the device is actually on:
lsusb -d 0300:3002           # e.g. "Bus 002 Device 003: ..." -> bus 2

# capture that bus only while the workload runs (bus number 0 = all buses combined):
cat /sys/kernel/debug/usb/usbmon/2u > capture.txt   # needs root; file is mode 0600 root:root
```

Text format, one line per event: `tag timestamp_us S|C|E address
status_or_pending length [hex data...]`, where `address` looks like
`Io:2:003:3` (`I`nterrupt/`C`ontrol, direction `i`n/`o`ut, bus, device
number, endpoint). `S` = submission, `C` = completion - sum the **`C`**
lines' length field for actual transferred bytes (summing both `S` and `C`
double-counts, since every URB gets one of each). One-liner for one
endpoint's total bytes/URB count:

```sh
awk '$3=="C" && $4 ~ /^Io:2:003/ {sum+=$6; n++} END {print n, sum}' capture.txt
```

---

## 7. Device disconnect/reconnect on FreeBSD

Findings from testing v0.12.0's reconnect support (`src/reconnect.rs`,
`run_device`'s `'connection` loop) on a FreeBSD 15.1-RELEASE VM with the
keypad (AKP03E rev. 2) passed through from a Linux KVM host. Not yet tried on
bare metal; **treat FreeBSD reconnect as flaky** until it has been.

### Setup inside the guest

- `hw.usb.usbhid.enable=1` was already on in the template; `hidraw` needed
  `kldload hidraw` (plus `hidraw_load="YES"` in `/boot/loader.conf`).
- devfs rule `hidraw*` mode 0660 group operator plus the user in `operator` (what
  `INSTALL.md` said until v0.15.0; it now recommends a devd attach rule matching the
  keypad's vendor/product and a dedicated `dak` group, since `hidraw*` covers every HID
  device including keyboards and `operator` can read raw disks. The devd rule relies
  on hidbus children's pnpinfo carrying `vendor`/`product`; not yet run on hardware). The keypad appears as three `hidraw` nodes (two for its
  own two `usbhid` interfaces, one for the QEMU tablet); dak uses `hidraw0`.
- `usbconfig power_off`/`power_on`/`reset` need root even with those devfs
  rules (the `ugen`/`usb` nodes are not covered by them).
- A native `cargo build --release` (`pkg install rust`) takes ~6 min on 2
  vCPUs - fine for a test VM, no need for the cross toolchain from section 1.

### What each kind of disconnect looks like to dak

| Trigger (in guest) | First error dak sees | Recovery |
|---|---|---|
| `usbconfig -d ugenX.Y power_off` | reader: `HidError(Disconnected)` (read gets `EIO`) | `power_on` -> re-enumerated, reconnect + repaint |
| `devctl detach usbhid0` with a refreshing button | write: `HidError(Other(ENXIO))` (flush) | see below |
| `devctl detach usbhid0` on a static screen | reader: `HidError(Disconnected)` | see below |
| unplug via the hypervisor (remove passthrough device) | write: `HidError(Other(ETIMEDOUT))`, then reader `Disconnected` | re-add -> reconnect + repaint |

- The errno values arrive as `nix` errors (`ENXIO`, `ETIMEDOUT` in the
  `Display` text), not `std::io::Error`, which is why
  `is_disconnect_error` matches them by name. `ETIMEDOUT` was missed at first
  and produced a spurious `error: button N: failed to flush output` before the
  reader noticed - hence timeouts now count as disconnects.
- After a disconnect the vendored `hidraw_bsd` background reader thread exits
  cleanly (thread count drops by one, no `hidraw` fd left open, 0% CPU while
  waiting): a read on a detached `hidraw` node returns an error, not a 0-byte
  EOF, so no busy loop. Ctrl-C while waiting exits in well under a second.
- `devctl attach usbhid0` after a `devctl detach` fails with "No such file or
  directory"; `usbconfig -d ugenX.Y reset` re-attaches it instead.

### Open problem: device not re-enumerated after a hypervisor unplug

After one remove/re-add of the passthrough device dak reconnected and
repainted fine, but a later scene switch timed out mid-write and the keypad
then vanished from the guest for good:

```
usbd_setup_device_desc: getting device descriptor at addr 1 failed, USB_ERR_TIMEOUT
usbd_req_re_enumerate: addr=1, set address failed! (USB_ERR_IOERROR, ignored)
ugen1.2: <Unknown > at usbus1 (disconnected)
uhub_reattach_port: could not allocate new device
```

dak behaved correctly (kept waiting, idle), but nothing in software brought
the keypad back. Unresolved whether this is the keypad's firmware, QEMU's
USB passthrough, or FreeBSD's xhci. One suspect: the device was passed through
on a USB3 port (`usb3=1`) although it is a USB 2.0 high-speed device; retry
with USB3 off, and on bare metal, before blaming dak.

### v0.14.1 hardware run (FreeBSD 15.1 VM, keypad passed through)

Unplug/re-plug through the hypervisor reconnected and repainted fine this time;
the "not re-enumerated" problem above did not recur. Everything else passed
too: `cargo test` with the keypad (hardware tests really ran), `dak --map`,
presses, turns and scene switches. Two things were found and fixed:

- **SIGHUP lost the keypad.** The `hidraw_bsd` reader thread sat in a blocking
  `read(2)` that nothing ended on an idle keypad, so after a reload the old
  session's thread still held `/dev/hidraw0` open (`fstat` showed it, `procstat
  -kk` showed the thread in `hidraw_read`). `hidraw(4)` allows one open, so
  rediscovery skipped the device as busy ("defined in config was not found"),
  and SIGUSR1 did not help. The thread now waits in `poll(2)` for 200 ms at a
  time (`hidraw_poll` exists and times out properly), stops once its channel's
  receiver is gone, and `HidrawDevice`'s `Drop` joins it. Joining matters: a
  version without the join still failed the first reload, because the
  reconnect happened before the thread noticed. Checked with three SIGHUPs in a
  row (one `hidraw` fd, steady thread count) and by
  `tests/hardware_read_loop.rs`'s `reader_releases_the_device_when_dropped`,
  which fails against the old backend.
- **Encoder turns "did nothing".** They arrived and ran their actions, but the
  test config used `$(/usr/bin/expr ...)`, and FreeBSD has `expr` in `/bin`.
  Validation skipped the missing-program check whenever the command held a
  `$var`. It now checks the program word unless the program itself is a
  reference. The shipped examples use bare names found in `PATH`.

Probing `/dev/hidraw0` with a plain C `read`/`poll` loop got no reports at
all: the keypad only sends input after mirajazz's initialization (brightness,
clear), so test input paths through dak, not raw.

`dak --map` in a VM: turning an encoder exactly one notch is hard, and a missed
notch followed by a push used to record the push's release as the second
direction. The capture now ignores pushes and extra notches; only a change of
code separates the directions. A timing-based variant (quiet period per
direction) was tried and dropped: reports of the next step arrived during the
previous one's window and shifted the whole capture.

---

## 8. Package licence files (`debian/copyright`)

Since v0.13.0 the binary embeds fonts with their own licences (DejaVu Sans
Mono: Bitstream Vera + Arev terms; monochrome Noto Emoji: OFL-1.1), so every
package must carry more than the AGPL. Findings and decisions:

- **Debian Policy 12.5** (Ubuntu adopts Debian Policy wholesale, no
  Ubuntu-specific rule for this): exactly one uncompressed, non-symlink
  `/usr/share/doc/<pkg>/copyright` with the full text of every licence,
  except those in `/usr/share/common-licenses`, which are referenced instead.
  No separate `LICENSE`/`OFL.txt` files in the package - that is the
  "20 copies of the same licence" complaint on debian-devel.
- **common-licenses** is identical on trixie (base-files 13.8) and Ubuntu
  24.04/26.04: Apache-2.0, Artistic, BSD, CC0-1.0, GFDL*, GPL*, LGPL*,
  MPL-1.1/2.0. AGPL, OFL-1.1 and Bitstream Vera are **not** there (OFL was
  requested in Debian bug #884228, 2017, never added), so all are quoted in
  full.
- **cargo-deb (3.8)**: without an asset at `usr/share/doc/<pkg>/copyright`
  it generates one from Cargo.toml metadata. With only `license = "..."` set
  that file just *names* the licence (a 200-byte file, no text) - the state
  of every .deb up to v0.12.0. `license-file` would copy a file, but an
  explicit asset is simpler: when one targets that path cargo-deb logs "Not
  generating a default copyright" and ships ours verbatim.
- **`debian/copyright`** (DEP-5) is the single source for both the .debs
  and the FreeBSD .pkg (`/usr/local/share/doc/dak/copyright`).
  `tests/packaging.rs` checks it quotes `LICENSE`, `fonts/OFL.txt` and the
  Bitstream/Arev sections of `fonts/LICENSE.txt` verbatim and lists every
  `fonts/*.ttf`; if a licence file changes, regenerate the matching
  paragraph (each body line indented one space, blank lines as ` .`).
- **FreeBSD manifest** licence names follow the ports tree:
  `x11-fonts/dejavu` uses `AREV BITSTREAM` (plus `AMS` for the math font we
  do not embed), `x11-fonts/noto-emoji` uses `OFL11`; with several licences
  `licenselogic` is `multi` (= all apply, ports' `LICENSE_COMB=multi`).
  `pkg` treats these as free-form strings; not yet verified with
  `pkg info -l`/`pkg install` on a real FreeBSD host.
- **lintian** on the built .deb (run report-only in CI): the only remaining
  finding is `E: no-changelog usr/share/doc/dak/changelog.Debian.gz` -
  we ship no Debian changelog. Setting `section = "utils"` in
  `[package.metadata.deb]` fixed the `recommended-field Section` warning.

---

## 9. Font formats and the startup glyph scan

`src/text.rs` draws with `ab_glyph`, which rasterises outlines only; colour
bitmaps (CBDT/sbix, PNG or premultiplied BGRA) are decoded with the `image`
crate and blended as pictures. COLR (v0/v1) and SVG-in-OpenType are **not**
drawn. `scan_font` (ttf-parser 0.25, already in the tree via ab_glyph; unmaintained,
see section 16) checks
every mapped character of each configured font at startup.

**Real fonts** (measured 2026-09, release build, on a throwaway Debian 13 VM with
2 vCPU "QEMU Virtual CPU 2.5+", files in page cache; a Ryzen 5 5600 host was
~1.5x faster):

| Font | Size | Tables | Chars | Drawable | Scan |
|---|---|---|---|---|---|
| DejaVu Sans Mono 2.37 | 0.3 MiB | glyf | 3306 | all but U+FFF9-FFFC* | 3.5 ms |
| Noto Emoji mono 3.000 | 1.9 MiB | glyf | 1441 | all | 7.3 ms |
| Noto Color Emoji (Debian `fonts-noto-color-emoji` 2.051) | 10.7 MiB | CBDT | 1455 | all (PNG) | 0.3 ms |
| Noto Color Emoji (Google Fonts download) | 23.1 MiB | glyf+COLR+SVG | 1448 | none | 0.4 ms |
| Twemoji Mozilla 0.7.0 | 1.4 MiB | glyf+COLR | 1401 | none | 0.4 ms |
| Twitter Color Emoji SVGinOT 15.1 | 14.6 MiB | glyf+SVG | 1413 | all (outlines) | 12.8 ms |
| Noto Sans CJK Regular `.ttc#0` | 18.6 MiB | CFF | 44805 | all but 4 Hangul fillers* | ~130 ms |
| Noto Sans CJK Super OTC `#0` | 111.8 MiB | CFF | 44805 | same | ~140 ms (+44 ms read) |

\* blank by design; `is_blank_by_design` skips them, so the real run reports
nothing. DejaVu Sans Mono **Oblique** 2.37 genuinely has an empty U+1D3D (unit
test `embedded_fonts_scan_clean` allows exactly that).

Gotchas found on the way:

- The "Noto Color Emoji" on fonts.google.com is the COLRv1 build; distro
  packages ship the CBDT build. GitHub `raw/main` URLs for the noto-emoji fonts
  404 (the files are LFS/release assets) - `apt-get download
  fonts-noto-color-emoji` is the easy way to get the CBDT one.
- COLR fonts have a `glyf` table, but the cmap-mapped base glyphs are empty;
  the layer glyphs carry the outlines. So "has glyf" does not mean drawable -
  hence scanning glyphs rather than checking tables.
- ttf-parser's `glyph_raster_image(id, u16::MAX)` picks the largest strike
  (109 ppem for Noto Color Emoji); sbix JPEG/TIFF/PDF images return `None`.
- Tests build fonts in memory (`tests/common/font_builder.rs`): minimal
  head/hhea/maxp/hmtx/cmap(format 12)/glyf/loca, optional CBDT+CBLC (index
  format 1, image format 17), empty COLR+CPAL / SVG. `loca` needs numGlyphs+1
  entries - one short and ttf-parser silently finds no outlines at all.
- `-d fonts` classifies undrawable glyphs with ttf-parser: `is_color_glyph`
  (COLR base record), `glyph_svg_image` (SVG document), a raster image in a
  format we do not decode (mono/grey), an `sbix` table without a readable
  image (ttf-parser returns `None` for JPEG/TIFF/PDF - so only "probably"),
  else empty. Counts in the listing differ slightly from the scan-bench
  numbers above because `is_blank_by_design` skips a few more characters.
- CJK coverage (checked against the real fonts): DejaVu Sans Mono has **no**
  CJK ideographs, kana, Hangul syllables (0/11172), half-width katakana,
  full-width ASCII or CJK punctuation - Noto Sans CJK has all. Noto Sans CJK
  and the emoji fonts share only 39 characters outside DejaVu, all squared
  emoji (U+1F170.., U+1F201..); the emoji fonts have no CJK text. Hence the
  lookup puts `extra` after the emoji fonts. Loading Noto Color Emoji +
  Noto Sans CJK `#0` (read + scan + parse) takes ~100 ms on the dev host.
- CJK sizing: Noto Sans CJK's em is only 0.69 of its line box (DejaVu 0.86,
  Noto Emoji 0.85), so fitting by line box left ideographs at 67% of their
  two columns. Fitted glyphs are now sized by em box to 93% of the line
  height (`FITTED_EM_FILL`); 100% left 1 px between stacked lines on the
  60x60 LCD and looked cramped. Noto Emoji's OS/2 typo metrics copy its line
  box, not its em, so they are only trusted when they span exactly one em -
  otherwise a lone emoji moved 4 px down.
- Supporting COLR/SVG later: estimated ~1.3-1.8k lines hand-written (COLRv1
  painter on tiny-skia + resvg for SVG) or ~300 via usvg's own text rendering
  (which would also bring shaping: ZWJ sequences, flags, Arabic); +2-4 MB.

---

## 10. Device lock files shared between users

`src/lock.rs` keeps one `flock(2)` lock file per keypad so two `dak`s (any users)
never drive the same device. Things learned while building it:

- Linux happily lets several processes open one `/dev/hidrawN`; FreeBSD's
  `hidraw(4)` refuses the second open with `EBUSY` (an opaque `HidError::Other`).
  The lock gives both platforms the same, explained behaviour.
- The directory must be shared by all users: `/run/lock` (Debian/Ubuntu: tmpfs,
  mode 1777) else `/tmp`; FreeBSD has no `/run/lock`, so `/tmp`. Both are sticky.
- `fs.protected_regular` (on by default on Debian/Ubuntu, value 2 on some) makes an
  `open(O_CREAT)` of *another user's existing* file in a sticky world-writable
  directory fail with `EACCES`, even with mode 0666. So the file is opened without
  `O_CREAT` first and only created (`O_CREAT|O_EXCL`) when missing.
- Created files are `fchmod`ed to 0666 (the umask would leave 0644) so the next user
  can rewrite the holder record. If a file is still not writable (another user's,
  0644), it is opened read-only: `flock` works on read-only fds, only the record is
  not updated.
- `O_NOFOLLOW` stops a planted symlink, `O_NONBLOCK` stops a planted FIFO from hanging
  the open, and a non-regular file is refused.
- `flock` locks belong to the open file description: two opens in one process conflict
  like two processes do (the tests rely on this), and a forked child that inherited
  the fd would keep the lock alive - the file is opened `O_CLOEXEC` and locks are taken
  after any detaching fork.
  Also: while *any* thread forks a child, that child briefly holds a copy of every
  fd until its exec closes the `O_CLOEXEC` ones, so a just-released lock can look
  held for an instant. Harmless at runtime (`--wait` retries), but tests must poll.
- `--replace` does **not** trust the record: lock files are 0666, so anyone can write
  `pid=-1` (kill(-1) = every process) or another process's pid into one. `Holder::parse`
  rejects pid <= 1, and `holder_is_genuine` requires the pid to be a live process with
  the recorded effective uid running the same program as us (`/proc/<pid>/status` +
  `comm` on Linux, `sysctl kern.proc.pid` `ki_uid`/`ki_comm` on FreeBSD; comparing
  with our own comm lets the test binaries act as each other's holder). Then the
  own-uid-or-root rule applies. The FreeBSD branch is cross-compiled only so far.
- `O_NOFOLLOW` does not stop hard links. FreeBSD's default
  `security.bsd.hardlink_check_uid=0` lets anyone hard-link a victim's file into `/tmp`
  under the lock name, and dak would truncate and rewrite it. So the lock file must
  have `st_nlink == 1` (`check_lock_file`).
- Lock names hash (FNV-1a, stable) identities that are not already plain
  `[A-Za-z0-9._-]{1,96}`, so `A/B` and `A_B` no longer share a lock. Plain serials keep
  their pre-0.15 names, so an older dak still conflicts correctly with a newer one.
- Any local user can hold a lock forever (DoS) - inherent to a shared directory;
  documented in README/`dak.1`, `DAK_LOCK_DIR` is the way out.
- Not verified on FreeBSD hardware yet; the Linux runs here had the keypad enumerable
  via sysfs but no `/dev/hidraw*` node, so the lock paths were tested up to the point
  the device is opened.

---

## 11. Running as a service (systemd, autostart, hooks)

- The systemd unit is a **user** unit (`debian/dak.service`, installed to
  `usr/lib/systemd/user/`): actions need the user's session (DISPLAY, Wayland,
  D-Bus) and config. `Type=notify`: `serve()` sends `READY=1` once every device task
  reported (connected / waiting for a lock), `RELOADING=1` + `MONOTONIC_USEC` on
  SIGHUP (required by systemd >= 253 for notify-reload semantics), `STOPPING=1`.
  Without devices it still sends `READY=1` (status: send SIGUSR1) so the unit does
  not time out; `service_mode` keeps it running instead of exiting 4.
- `KillMode=process`: `launch` children (own process groups) survive `systemctl
  stop`; the default `control-group` would kill them.
- `RestartPreventExitStatus=3`: config errors do not restart-loop.
- No rc.d script (one was written and dropped): rc.d starts system services at
  boot, before any login, with one fixed user, and FreeBSD has no per-user login
  hook for services - but dak must run in the user's session (DISPLAY, Wayland,
  D-Bus). So FreeBSD (and non-systemd Linux) start it from the session: the XDG
  autostart example `examples/service/dak.desktop` (`dak --detach --wait`,
  `X-systemd-skip=true` so systemd sessions use the unit instead) or `~/.xinitrc`.
  A detached dak has its own session and survives logout; INSTALL.md documents
  `pkill -u "$USER" -x dak` in the logout path. Not verified on a FreeBSD desktop
  yet.
- udev/devd hooks just `pkill -USR1 -x dak`; a dak with nothing to look for only
  logs a debug line. The udev rule matches `SUBSYSTEM=="hidraw"` with `ATTRS{}` (the
  ids live on the USB parent), so it fires once the node exists. The devd rule
  matches `attach` on vendor/product; `attach` fires before `hidraw` is ready on
  some systems - if so, dak's rescan simply retries on its reconnect interval.
- `--detach` is for autostart/xinitrc and hand starts; systemd must not use it.

---

## 12. Measuring test coverage

Environment: `cargo-llvm-cov` 0.9.x with the `llvm-tools` rustup component, on
Linux (Debian trixie container) and on a FreeBSD 15.1 VM (rustup toolchain; pkg's
`rust` has no llvm-tools). Last measured for v0.15.0: 95.7% of lines on Linux (v0.14.1: 95.6%).

- Run `cargo llvm-cov --summary-only` (`--show-missing-lines` for line numbers,
  `--no-fail-fast` to get a report despite a failing test). Point
  `CARGO_LLVM_COV_TARGET_DIR` somewhere outside the repo to keep the instrumented
  build (slow: the first one takes well over 10 minutes) apart from `target/`.
- **Stale profiles.** Reusing a coverage target dir after large source changes
  produced nonsense totals (files reported with more lines than they have, 66%
  overall) even after `cargo llvm-cov clean --workspace`. A fresh target dir gave
  the real numbers. If a file's line total does not roughly match `wc -l`, start
  from an empty target dir.
- **Forked daemon.** Code that only runs in the `--detach` daemon *is* counted.
  Checked by running the instrumented binary with
  `LLVM_PROFILE_FILE=.../dak-%p-%m.profraw`: only one file appeared (named after the
  parent's pid), yet `serve`'s READY/readiness lines, which only the daemon runs,
  had counts in it. The forked child keeps writing to the profile file it inherited.
  So `daemon.rs`'s remaining misses are the real failure branches
  (`pipe`/`fork`/`setsid`/`chdir`/`dup2` errors), not a measuring gap.
- **Spawned test processes and pipes.** Tests that spawn `dak` (or `sleep` from an
  action) keep inherited stdout/stderr open. Running `cargo test ... | tail` then
  waits for those children too, and an agent's shell tool can look hung. Redirect
  to a file and use `</dev/null`.
- **FreeBSD.** `cargo install cargo-llvm-cov` and the instrumented run work
  natively. `vendor/*` is not in the report (path dependencies that are not
  workspace members are excluded), so the FreeBSD HID backend has no numbers.
  FreeBSD-only lines in `src/`: the non-Linux `@abstract` `NOTIFY_SOCKET` branch in
  `daemon::notify_to` (untested), and `lock_dir`'s `/tmp` fallback (covered there,
  since FreeBSD has no `/run/lock`).
- **Unreachable on purpose.** Roughly 250 lines are `unreachable!` arms,
  syscall-failure branches, `Default`/`Debug` boilerplate, and the hardware glue
  listed under "Status / known gaps" in `AGENTS.md`. Do not add tests just to hit
  these.
- **Parallel-test races seen while raising coverage** (both fixed in v0.14.1):
  1. A lock file just released can look held for a moment. Another test's `fork`
     briefly copies the fd, which stays open until `exec` closes it (`O_CLOEXEC`).
     Tests that release and retake a lock must retry (see `lock_frees_up`,
     `rescan_until_done`).
  2. `Supervisor::run` used to sample the reload/rescan counters itself, after
     `READY=1`. A SIGUSR1/SIGHUP arriving right after READY was counted before the
     sample and silently dropped. That was a real bug, seen on FreeBSD under
     parallel load. The counters are now sampled in `Supervisor::new`.

## 13. Device library limits dak keeps away from

mirajazz asserts (panics) on `protocol_version` 0 or above 3, computes `key + 1` in a
`u8` (overflows for 255) and stores an image's byte length in 16 bits. The config check
rejects protocol versions outside 1..=3 (`actions::PROTOCOL_VERSIONS`) and counts above
254 (`MAX_CONTROL_COUNT`); `--map` offers only 1..=3. The 16-bit length cannot be
reached: every image is shrunk to 240 px (`imaging::shrink`) and then resized to the
button (60x60) and JPEG-encoded, a few KiB.

## 14. Verifying CI downloads without pinned hashes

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
- `cargo-deb` and `cargo-audit` are installed with fixed `--version`s (update them
  deliberately). `cargo audit` exits 0 on "unmaintained" warnings; in 2026-09 it
  reported only RUSTSEC-2026-0192 (`ttf-parser`, via `ab_glyph`; accepted, see section 16).
  v1.0.1 dropped `chrono` (RUSTSEC-2026-0543) too, leaving that as the only warning.
- Docker images stay referenced by tag, not digest.

## 15. Writing and checking example configs

Learned while updating `examples/` and `config.json.example` for v1.0.0 (2026-09, Debian
13 sandbox, no keypad attached).

- **Load check without hardware:** `cargo test --test validation example_configs_load
  shipped_example_config_loads` loads every `examples/*.json` and `config.json.example`.
  `./target/debug/dak -c FILE` also prints the load warnings before failing with
  `HidError(NotConnected)`; that error just means no keypad, not a config problem.
- **Shell `$(...)` must be escaped.** A bare `$` in config text starts a dak variable
  reference, so `$(date +%s)` fails to load. Write `\$(...)` in dak text, which is
  `\\$(...)` inside a JSON string. Same for `$((...))` arithmetic.
- **A command containing `|`, `;`, `(` etc. runs through `sh -c`** automatically
  (`command_needs_shell`), and the load check then skips the "program not found in
  PATH" warning for it, since it cannot tell which word is the program.
- **Checking what a `text_exec` really prints:** the load check does not run commands.
  A throwaway crate under `/tmp` depending on `dak = { path = ... }` can run the
  actual command:
  `dak::variables::expand_pieces_with(params, |_| Err("no vars".into()))`, then
  `dak::actions::build_command_pieces(&pieces)` for the program and arguments, then
  `std::process::Command`. `dak::markup::parse(output, Markup::Tmux)` returns the
  parsed lines and any markup warnings.
- **A button shows 6 columns x 3 lines.** `HH:MM:SS` (8 columns) gets cut off; use
  `date +%H:%M%n%S` (two lines), as `scene-navigation.json` and `hello-dak.json` do.
- **Scene changes keep what the new scene does not redefine,** content and actions
  separately. Redrawing a button in another scene does not remove the action it had,
  so bind `""` to unbind it, and `clear` buttons that should not keep the other
  scene's content (see `hello-dak.json`).
- **Encoder references are never checked against the device.** An action on `1e04` for
  a 3-encoder device loads without a warning and simply never fires (`route` logs it
  only under `-d device`). A demo meant for every keypad should not rely on encoders.
  See `TODO.md` item 11.

## 16. Accepted risk: the unmaintained `ttf-parser` (RUSTSEC-2026-0192)

Decided during the v1.0.1 dependency update (2026-12): dak keeps `ttf-parser` for now
and the only `cargo audit` finding left is its "unmaintained" warning (exit status 0, so
the release pipeline still passes; nothing is ignored in an audit config, so the warning
stays visible on purpose). Fixing it is `TODO.md` item 12.

**Why it is acceptable.** The advisory is an abandonment notice, not a CVE. Behind it is
harfbuzz/ttf-parser#217: an unpublished algorithmic-complexity (CWE-407) weakness that
bypasses the crate's own guards, i.e. a CPU-exhaustion hang on a crafted font. The crate
is `forbid(unsafe_code)`, so memory corruption or code execution is not on the table.
dak parses only the embedded fonts and the paths in the user's own config
(`defaults.fonts`, loaded once at startup, 256 MiB cap); no font ever comes from a
button's program output, the network or a lock file. So the worst case needs a user to
install a hostile font themselves and then see dak spin at startup. `README.markdown` and
`dak-config(5)` tell users to configure only fonts they trust.

**Where it comes from.** Direct: `src/text.rs` (`em_box`, `scan_font`, `NoOutline`).
Indirect: `ab_glyph` -> `owned_ttf_parser` -> `ttf-parser`, which does all glyph lookup,
metrics and outline work. Removing only the direct use would not clear the warning.
`ab_glyph` has the same open question upstream (alexheretic/ab-glyph#125, and a draft
"Port to Skrifa", #122, still blocked on vertical metrics dak does not use).
`fontdue` and `rusttype` depend on `ttf-parser`/`owned_ttf_parser` as well, so they are
no way out.

**The way out, when it is worth doing.** Replace `ab_glyph` and `ttf-parser` with `skrifa`
(Google's fontations, actively maintained) plus `ab_glyph_rasterizer`, which has no
`ttf-parser` dependency. dak's `ab_glyph` use is small (glyph ids, advances, ascent/
descent/units per em, outline drawing, `px_bounds`, `glyph_raster_image2`, font bytes).
Plan: a thin wrapper keeping `text.rs`'s call shapes; `.ttc` faces via
`FontRef::from_index`; the `cmap` walk via `charmap().mappings()`; colour bitmaps via
`bitmap_strikes()`; COLR/SVG detection via `read-fonts` table access; keep
`tests/colour_fonts.rs` and `tests/cjk_fonts.rs` as the regression suite and compare
rendered pixels of the embedded fonts old versus new before removing `ab_glyph`. It is a
feature-sized change (likely a minor release), not a patch. Revisit sooner if
`ab_glyph` ships a skrifa port, if `ttf-parser` gets a maintainer (the issue was
reopened in 2026-08 by someone claiming to be its last releaser), or if the weakness is
published with a real exploit path.
