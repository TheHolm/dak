# Hardware tests and what they cover

How the tests that talk to a real Ajazz keypad are organised, and what was verified against real hardware, so you know what `cargo test` can and cannot prove. Open gaps are in `BUGS.md`.

## What is tested with fakes

Everything in `run_device` that does not touch the real device is tested with fakes:
`Session`, `route`, `run_connection` over `input::ScriptedInput`, `await_reconnect`
over a scripted `Reopen`, and `map_connected` over `Console`. What only hardware
exercises is the connection glue, listed in `BUGS.md`.

## The hardware test files

`tests/hardware.rs` and `tests/hardware_read_loop.rs` run against a real keypad when one
is attached and skip themselves otherwise, so `cargo test` passes either way. They
cover enumeration, connect/identify/shutdown, `set_brightness`, the
`set_button_image`/`flush`/`clear_button_image` image path, opening the raw input reader
without erroring, and (`reader_releases_the_device_when_dropped`) that a dropped reader
releases the device so the same process can reopen it.

- The raw-input-reader tests are in their own binary, `tests/hardware_read_loop.rs`.
  On FreeBSD the backend's reader thread used to keep the `hidraw` node open for the
  rest of the process's life once started, which made every later hardware test in the
  same process falsely report "no device attached" (it also broke SIGHUP reload until
  v0.14.1; see [device-reconnect.md](device-reconnect.md)). Keeping them separate means
  a regression cannot spoil `tests/hardware.rs`.
- Both files serialize their own tests via `tests/hardware_common`'s `lock_hardware()`
  (see its doc comment). The real device allows one open handle at a time, and
  `cargo test`'s default parallelism otherwise races tests against it, causing that
  same false "no device" skip or genuine failures.
- A keypad that is enumerable but cannot be opened (for example a container that sees
  the host's sysfs but has no `/dev/hidraw*` node) makes the hardware tests skip, but
  `dak --map` still lists it. `tests/exit_status.rs`'s `--map` test accepts both
  outcomes: no device (exit 4), or device listed and stdin at EOF at the first question
  (exit 1).

## Manual hardware verification

v0.14.1 was verified by hand on Debian 13 and FreeBSD 15.1 (VMs with the keypad passed
through): full `cargo test`, `dak --map`, every press kind on all buttons and encoders,
encoder turns, scene switches, SIGHUP reload, and unplug/re-plug with repaint. The
FreeBSD findings are in [device-reconnect.md](device-reconnect.md). Config actions should
use bare program names (`expr`, `date`), not `/usr/bin/...`: FreeBSD keeps several of
them in `/bin`.
