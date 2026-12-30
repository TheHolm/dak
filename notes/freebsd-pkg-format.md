# FreeBSD .pkg format and building one on Linux

The on-disk `.pkg` format, the manifest schema and the gotchas found while building packages without a FreeBSD host; the build itself is `scripts/build-freebsd-pkg.py`.

No FreeBSD needed at all for this - verified by round-tripping through the
*real* `pkg` tool on a FreeBSD VM (`pkg add`, `pkg info -l`, `pkg check -s`,
`pkg delete` all worked correctly against a package built by the script
mentioned under "Building the package").

## Format (reverse-engineered from a real package)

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

## Manifest schema (fields seen in a real manifest)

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

## Building the package

The recipe is `scripts/build-freebsd-pkg.py`, run by `.woodpecker/release.yaml`. It
walks a staged install root, so there is no file list to keep in step. One trap in it
worth knowing: GNU tar's `-C` is positional and cumulative, so once a command has more
than one `-C`, every later `-C` must be an absolute path or tar looks for it inside the
previous directory (`tar: <dir>: Cannot open: No such file or directory`). The script
resolves its stage root to an absolute path for that reason.

## Validating the result

Round-trip through the real `pkg` tool (needs a FreeBSD host/VM/jail - see
[freebsd-jail-testing.md](freebsd-jail-testing.md) for testing without a *full* VM):

```sh
pkg add ./dak-0.6.0.pkg          # install
pkg info -l dak                  # lists installed files - cross-check
pkg check -s dak                 # verifies checksums match
pkg delete -y dak                # clean removal, verify nothing left behind
```

All four passed cleanly on the first correctly-formatted attempt (after
fixing the leading-slash gotcha above).
