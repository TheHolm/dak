# Device disconnect and reconnect on FreeBSD

How each kind of disconnect looks to `dak` on FreeBSD (VM USB passthrough), the open re-enumeration problem and the v0.14.1 hardware run; the code is `src/reconnect.rs`.

Findings from testing v0.12.0's reconnect support (`src/reconnect.rs`,
`run_device`'s `'connection` loop) on a FreeBSD 15.1-RELEASE VM with the
keypad (AKP03E rev. 2) passed through from a Linux KVM host. Not yet tried on
bare metal; **treat FreeBSD reconnect as flaky** until it has been.

## Setup inside the guest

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
  vCPUs - fine for a test VM, no need for the cross toolchain from [freebsd-cross-compile.md](freebsd-cross-compile.md).

## What each kind of disconnect looks like to dak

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

## Open problem: device not re-enumerated after a hypervisor unplug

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

## v0.14.1 hardware run (FreeBSD 15.1 VM, keypad passed through)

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
