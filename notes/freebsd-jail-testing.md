# Testing a FreeBSD package in a jail, and dak's runtime dependencies

How to check a built `.pkg` installs and runs in a bare FreeBSD jail without a full VM, and which shared libraries `dak` actually needs at runtime.

Verified on a FreeBSD 14.5-RELEASE host; the jail steps need a real FreeBSD kernel and cannot be done from Linux.

A FreeBSD **jail** with a fresh base system is a good, cheap way to verify a
package's *runtime* dependencies are complete (as opposed to link-time
dependencies, which can be a superset - see "dak's runtime dependencies" below) - much lighter than
spinning up a whole new VM, and it still needs to run on an actual FreeBSD
host/kernel (jails are not containers in the Linux sense - they share the
host FreeBSD kernel, so this step cannot be done from Linux).

## Fetch a minimal base system

```sh
mkdir -p /jails/daktest
cd /jails/daktest
fetch https://download.freebsd.org/releases/amd64/amd64/14.5-RELEASE/base.txz
sudo tar -xf base.txz -C .
rm base.txz   # may need sudo depending on how it was fetched
```

(~679MB extracted for 14.5-RELEASE base; ~154MB compressed download.)

## Install the package into the jail root - no bootstrap needed

`pkg`'s `-r` flag installs into an arbitrary root without needing `pkg`
itself present there:

```sh
sudo pkg -r /jails/daktest add ./dak-0.6.0.pkg
```

## Run something inside the jail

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

## Cleanup gotchas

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

## dak's runtime dependencies on FreeBSD

Verified via `ldd` inside a bare jail (see above): only **4** shared objects
are actually loaded at runtime, despite the much longer link-time library
list in [freebsd-cross-compile.md](freebsd-cross-compile.md) ("Building a sysroot"):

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

## Not automated

Jail testing is a manual procedure. It could become a script that fetches `base.txz`
once, caches it, and repeats the install, `ldd` and run steps for each package build.
