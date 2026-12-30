# Known bugs and gaps

Known bugs, untested areas and accepted risks. Planned features are in `TODO.md`, not here. Persistent background is in `notes/`; start at `notes/index.md`. Remove an entry when it is fixed or verified.

## Not covered by automated tests

- The glue that needs a real keypad: in `run_device`, everything between connecting and
  handing the connection to the `Session` (connect, device info logging, the
  `'connection` loop's reader setup and cleanup/shutdown), `ReopenDevice::reopen`,
  `connect_device`'s success path, the `ButtonDevice for Device` wrappers, and
  `run_map_wizard`'s discovery/lock/connect/shutdown glue. What they call is tested with
  fakes; the remaining end-to-end check is a manual run against hardware (pressing
  buttons, unplugging and re-plugging). See `notes/hardware-tests.md`.

## Not verified on real systems

- v0.15.0's security hardening is covered by tests but not yet re-run against hardware.
- The FreeBSD branch of `lock::process_identity` (cross-compiled only).
- The FreeBSD devd permission rule and the Linux `uaccess`-only udev rule in
  `INSTALL.md`.
- FreeBSD reconnect is flaky under VM USB passthrough, and untried on bare metal; see
  `notes/device-reconnect.md`.

## Bugs and gaps

- Control references the device definition cannot have load without a word and never
  fire. `Reference::parse` only checks the syntax, so an action on `1e04` for a device
  with `encoder_count: 3` (or on `2b01` with no device "2") is accepted and `route` only
  logs the unmatched code under `-d device`. A `setup` entry for an out-of-range button
  is at least warned about each time the scene is drawn. Checking every `setup`/`actions`
  key against the matching definition's `key_count`/`encoder_count` in `validate` would
  catch typos early. Only warnings, not errors: a config may be shared between keypads of
  different sizes. Found while writing `examples/hello-dak.json` (see
  `notes/example-configs.md`).

## Accepted risks

- The unmaintained `ttf-parser` (RUSTSEC-2026-0192) flagged by `cargo audit`. Only fonts
  the user names in `defaults.fonts` and the embedded ones are ever parsed, the crate
  forbids `unsafe`, and the worst case is a CPU hang on a hostile font the user
  installed. Kept visible, not suppressed. Replacing it is `TODO.md` item 12; reasoning
  and triggers are in `notes/ttf-parser-risk.md`.
