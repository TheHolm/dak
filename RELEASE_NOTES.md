# Release Notes

History of tagged `dak` releases. Each entry has a **User-facing changes**
summary (what also appears in the tagged merge commit's own description)
and a **Details** section with the full low-level technical narrative.
See `AGENTS.md`'s conventions section for how this file is maintained.

## v1.0.1 — Dependency security update

### User-facing changes
- **Security fixes in dependencies.** dak now builds against `serde_json`
  1.0.158, which fixes three advisories in the JSON parser used for the
  config file and for `image_exec`/`text_exec` JSON handling: RUSTSEC-2026-0650
  (parsing untrusted input could overflow the stack), RUSTSEC-2026-0649
  (`RawValue` skipped JSON validation) and RUSTSEC-2026-0659 (a non-UTF-8 error
  message for a `bool` map key), and `tokio` 1.55.1, which fixes RUSTSEC-2026-0386
  (`AsyncFd::new` violating I/O safety).
- **No yanked crates remain.** `serde`, `serde_core`, `serde_derive`,
  `pin-project-lite` and `owned_ttf_parser` had been yanked from crates.io; all
  are now on current releases.
- **One advisory is knowingly left.** The font library `ttf-parser` is
  flagged as unmaintained (RUSTSEC-2026-0192). dak only reads the built-in
  fonts and fonts you name in `defaults.fonts`, so the risk is small, but you
  should only configure fonts you trust. Replacing it is on the TODO list.
- **`chrono` is gone.** It is flagged as unmaintained (RUSTSEC-2026-0543);
  log and lock-file timestamps now come straight from the C library, in the
  same format as before.

### Details
- `cargo audit` before: 3 vulnerabilities (serde_json), 1 unsound (tokio),
  5 yanked, 2 unmaintained. After: only the `ttf-parser` unmaintained warning.
- `Cargo.toml`: `serde_json` floor raised to `1.0.157` so an older lockfile
  cannot be resolved back to a vulnerable release. Version 1.0.1.
- `Cargo.lock`: updated `serde*` 1.0.229 -> 1.0.230, `serde_json` 1.0.151 ->
  1.0.158, `tokio` 1.53.1 -> 1.55.1, `pin-project-lite` 0.2.17 -> 0.2.19,
  `owned_ttf_parser` 0.25.1 -> 0.25.3, `ab_glyph` 0.2.32 -> 0.2.33, plus
  their transitive `libc`, `mio` and `windows-link`. `ab_glyph` has to move
  together with `owned_ttf_parser`: 0.2.32 does not compile against 0.25.3.
- Still reported by `cargo audit`, with no fixed upgrade available upstream:
  `ttf-parser` (RUSTSEC-2026-0192), an "unmaintained" notice, not a vulnerability.
  Accepted risk, documented in `NOTES.md` section 16, `TODO.md` item 12, the README
  Fonts section and `dak-config(5)` FONTS: a crafted font could make dak hang
  (resource exhaustion, no `unsafe`), but only configured fonts are ever parsed.
- `chrono` removed (it was used only for `log::timestamp`). `timestamp()` reads
  `SystemTime` and hands it to the new `format_timestamp(secs, millis)`, which
  uses libc `tzset`/`localtime_r` (`tm_gmtoff` gives the offset, so half-hour
  and negative zones work) and falls back to UTC via `gmtime_r`, then to the
  epoch, instead of panicking. Output is unchanged: `YYYY-MM-DDTHH:MM:SS.mmm+HH:MM`.
  The new `tests/timestamp.rs` pins `TZ` to UTC, +10, -03:30 and +05:30; it is its
  own test binary because it modifies the environment.
- Version strings updated in README, both man page `.TH` lines and `AGENTS.md`.

## v1.0.0 — First major release: config version validation

### User-facing changes
- **dak 1.0.0.** The first major release: the feature set of v0.15.0 plus a
  checked config schema version, so future config format changes can be
  detected and reported instead of silently misread.
- **The config `version` is now checked.** It must be a `"MAJOR.MINOR"`
  string (digits only, no leading zeros); this dak supports config version
  `1.0`, still assumed when the key is absent, so existing configs keep
  working. It is the version of the config format, not of dak.
- **A config written for a newer dak says so.** A higher minor version
  (e.g. `"1.1"`) loads with a warning that settings added after 1.0 will be
  rejected. A different major version (`"2.0"`, `"0.9"`) is refused as a
  config error (exit status 3) with that one message, instead of a list of
  unknown keys. Malformed versions (`"1"`, `"1.0.0"`, `"v1.0"`, ...) are
  config errors too; before, any string was accepted.

### Details
- `src/actions.rs`: new `ConfigVersion { major, minor }` (ordered, `Display`
  as `MAJOR.MINOR`) and `SUPPORTED_CONFIG_VERSION` replace the
  `DEFAULT_CONFIG_VERSION` string; `LoadedConfig::version` is now a
  `ConfigVersion`. `parse_config_version` accepts exactly two ASCII digit runs
  without leading zeros that fit a `u32`; `check_config_version` classifies
  the result as supported, newer minor (warning) or unsupported major (error
  saying whether a newer dak is needed or the file must be updated).
- `validate` checks the version before anything else and returns a
  major-version error alone; the rest moved into `validate_sections`. A
  newer-minor warning leads the warnings, and is also put in front of the
  errors when the config fails, since those are most likely the newer settings.
- Tests: unit tests for parsing, ordering, display and every comparison
  outcome; `tests/validation.rs` covers absent/supported/newer-minor/
  newer-major/older-major/malformed/non-string versions;
  `tests/exit_status.rs` checks exit status 3 for a newer major and a normal
  start with a warning for a newer minor; `tests/man_pages.rs` requires
  `dak-config.5` to name `SUPPORTED_CONFIG_VERSION`.
- Docs: `dak-config(5)` and the README describe the format and the rules.

## v0.15.0 — Security hardening

### User-facing changes
- **Variable values can no longer inject commands.** A `$name` value (often
  the output of another program, such as a track title stored with
  `$title := $(playerctl metadata title)`) is now always data inside a
  command. In a plain command it is exactly one argument: never split at
  spaces, never tilde-expanded, and it never makes the command run through a
  shell. In a command that uses a shell, the value is handed to `sh` as a
  positional parameter the script only expands. A value also never changes
  what kind of action runs.
- **`$!name` restores the old behaviour for trusted values.** It pastes the
  value in as if it were config text, so it may add arguments or shell
  syntax, and as a whole action (`"$!v"`) may be `@scene` or an assignment.
  Configs that relied on a variable splitting into several arguments or
  carrying shell syntax need `$!` now. Use it only for values you control.
- **`--replace` checks before it signals.** Lock files can be written by
  every user, so dak now only sends `SIGTERM` to a recorded holder that
  really is a dak of the recorded user, and never to pid 1 or below. Lock
  files that are symlinks, hard links or not regular files are refused.
  Serials that differ only in unusual characters no longer share a lock.
- **Configs in other people's directories are ignored.** Without
  `--config`, a `config.json` in the current or the binary's directory that
  is not yours, or that others can write to (it, or its directory), is
  skipped with a warning. One in `~/.config/dak` or given with `--config` is
  loaded, with a warning.
- **Stricter log files.** A log file that is a symlink, has several hard
  links, belongs to someone else or is not a regular file is refused.
- **`image`/`text` entries only read regular files,** within 5 seconds. A
  device such as `/dev/zero`, or a FIFO, now shows the error label instead
  of being read (a FIFO used to freeze the keypad).
- **Image and text limits.** Images may be at most 4096 pixels wide and
  high, and only PNG, JPEG, GIF, BMP, ICO, WebP and PNM are read (EXR, TIFF,
  AVIF, DDS, HDR, QOI, TGA and Farbfeld are gone). Button text from programs
  and files is cut to what a button can show before it is processed, and at
  most three markup warnings are logged per drawing. The release binary is
  1.6 MB smaller.
- **Rate limits.**
  - At most 50 input events per control per second are acted on.
  - At most 32 action commands and `$(command)` assignments run at once;
    further ones are skipped with a warning.
  - Scene timers must be at least 1 second (a variable holding less counts
    as 1).
  - A keypad that keeps disconnecting is reconnected only after a growing
    pause.
- **No more leftover processes.**
  - Finished `launch` programs no longer stay behind as zombies.
  - An `image_exec`/`text_exec`/`$(command)` program that times out, fails
    or is no longer needed is killed together with everything it started.
  - A failed program no longer hangs dak when something it started keeps
    running.
- **Impersonating keypads are not guessed between.** When more than one
  attached device matches a definition, none is used and a warning says so.
  A lost keypad is only reconnected to a device with the serial it had.
- **Tighter device permissions in `INSTALL.md`.**
  - FreeBSD: a dedicated `dak` group and a devd rule that matches only the
    keypad, replacing the old rule that gave the `operator` group every HID
    device (keyboards included).
  - Linux: `uaccess` only, without the raw USB device node or `plugdev`.
- **Nothing from outside can drive your terminal or forge log lines.**
  Control characters (escape sequences, `\r`, bidi overrides) in anything
  dak logs or prints are shown as `\u{..}`, and device names and serials,
  lock file records, program error output and variable values in messages
  also have their newlines escaped.
- **Short input reports are ignored.** A truncated report from the keypad no
  longer reads as "button code 0 released", and code 0 never counts as a
  knob push.
- **Device definitions the device library cannot handle are config
  errors:** `protocol_version` outside 1-3 (0 used to crash dak) and more
  than 254 keys or encoders. `dak --map` no longer offers version 0.
- **Programs dak starts no longer see `NOTIFY_SOCKET`**, so they cannot
  report to systemd as dak. `image_exec`/`text_exec`/`$(command)` programs
  also lose `JOURNAL_STREAM`.
- **Fonts with nonsensical metrics are refused** (no line height, an `M`
  without width), and text scaling is bounded, so a broken font can no
  longer make drawing blow up.
- **Release downloads are verified.** The FreeBSD `base.txz` is checked
  against the release `MANIFEST`, confirmed by independent mirrors, and
  `rustup-init` against its published checksum. Only `vX.Y.Z` tags are
  released, `cargo audit` gates the release, and each release carries a
  `SHA256SUMS` file.

### Details
- **Command building (`src/variables.rs`, `src/actions.rs`).**
  - `expand_pieces`/`Variables::expand_pieces` return `Piece::Text`,
    `Piece::Value` (`$name`) and `Piece::Raw` (`$!name`).
  - `build_command_pieces` tokenises units: config characters, with raw
    values flattened into them, and whole values.
  - `units_need_shell` looks only at config characters.
  - `shell_script` emits `"${N}"`, `${N}` or `'"${N}"'` depending on the
    quoting context, and doubles a config backslash in front of a value.
  - `resolve_action` classifies the action by its config text and returns
    the new `Action::Run { spec }`. `merge_raw_pieces` makes a lone `$!v`
    re-parse.
  - Validation treats `$!...` actions as commands. `build_command` and
    `parse_command_line` keep their plain-text behaviour.
- **Lock files (`src/lock.rs`).**
  - `Holder::parse` rejects pid <= 1.
  - `process_identity` reads `/proc/<pid>/status` and `comm` on Linux, and
    `sysctl kern.proc.pid` (`ki_uid`, `ki_comm`) on FreeBSD. The FreeBSD
    path is cross-compiled only.
  - `holder_is_genuine` compares the uid and the command name with this
    process's. A mismatch gives the new `LockError::NotVerified`.
  - `check_lock_file` requires `st_nlink == 1`.
  - `DeviceKey::file_name` keeps plain `[A-Za-z0-9._-]{1,96}` identities
    unchanged (compatible with older versions) and hashes everything else:
    64 sanitised characters, `~`, then 16 hex digits of FNV-1a.
- **New `src/imaging.rs`.**
  - `decode`/`decode_as`/`open` go through `ImageReader` with limits of
    4096 px a side and 96 MiB of allocation.
  - `shrink` scales anything larger than 240 px down with `thumbnail`.
  - `open_regular_file` opens with `O_NONBLOCK` and checks for a regular
    file.
  - `image_exec` output is decoded in `spawn_blocking`.
  - Font BGRA strikes are size-checked in u64.
  - `image` is built with `default-features = false` and 7 formats (no
    rayon). Stripped binary: 9.4 MB, now 7.8 MB.
- **Text.**
  - `actions::clip_button_text` keeps 3 lines of at most 1024 characters
    before markup parsing.
  - `MAX_MARKUP_WARNINGS` is 3; each warning is cut to 200 characters.
  - `text::MAX_CLUSTER_CHARS` (8) caps the characters drawn per grapheme
    cluster.
- **New `src/limits.rs`.**
  - `EventLimiter` uses per-control one-second windows, and a release
    follows its press. `Session::on_report` warns through a 10 s throttle.
  - `CommandSlots`/`command_slots()` is a semaphore of 32, held by
    `spawn_action_command` and `start_command_assignment`. `BUSY_WARNING`
    throttles its warning to one per 5 s.
  - `MIN_TIMER_SECONDS` is enforced both in `check_timer` and in
    `timer_for_scene_with`.
- **Processes (`src/actions.rs`).**
  - `spawn_detached` hands the child to a waiter thread with a 64 KiB stack.
  - `run_command_with_timeout` uses `process_group(0)`, and `GroupKill`
    sends `killpg(SIGKILL)` on timeout, error or drop. A successful command
    disarms it, so its background jobs survive.
  - `AbortOnDrop` covers the stderr drain, and `STDERR_GRACE` (500 ms)
    bounds the wait for the excerpt after a failure.
  - `FILE_READ_TIMEOUT` (5 s) applies to `image`/`text` files.
- **Reconnect (`src/reconnect.rs`, `src/main.rs`).**
  - `Flapping` tolerates 5 disconnects per 60 s, then pauses for 1 s,
    doubling up to 60 s. Its state lives in `run_device` and a stop cancels
    the pause.
  - `match_devices`/`ReopenDevice::reopen` use `unique_match`.
  - `ReopenDevice` carries the held `DeviceKey` and checks it with
    `same_locked_device` (skipped for path-keyed locks).
- **Config lookup (`src/actions.rs`).** `config_file_problem`, `ConfigChoice`
  and `pick_config_path(explicit, dirs, euid)`. The log file
  (`src/log.rs`) opens with `O_NOFOLLOW|O_NONBLOCK`, and `check_log_file`
  checks it, on reopen too.
- **Control characters (`src/log.rs`).** `escape_controls` runs in
  `Sinks::write` (C0/C1, DEL, bidi embeddings/overrides/isolates/marks,
  keeping tab and newline). `escape_text` also escapes newline and tab and
  is used for outside text inside messages: `DeviceKey::describe`,
  `Holder::describe`, the device summary lines, "Connected to",
  `reconnected_message`, `CommandSpec::display`, `with_stderr`, markup
  warning excerpts, colour errors. `map::Console` escapes its output.
- **Input reports (`src/input.rs`).** `read_trimmed` reads through
  `DeviceStateReader.reader` and truncates to the length read (mirajazz's
  `raw_read_data` discards it). `Mapping::control_event` never matches a
  push code of 0.
- **Device ranges (`src/actions.rs`).** `check_mapping_ranges` with
  `PROTOCOL_VERSIONS` (1..=3) and `MAX_CONTROL_COUNT` (254). mirajazz's
  16-bit image length is unreachable (NOTES.md section 13).
- **Child environment.** `NOTIFY_SOCKET` is removed for all children
  (`CHILD_ONLY_DAK_ENV`), `JOURNAL_STREAM` for exec children.
- **Fonts (`src/text.rs`).** `check_font_metrics` at load, `sane_scale` for
  the text scale (at most 4x the button size), glyph and fit scales
  (`MAX_FIT_SCALE` 8), bitmaps at most the button's size, saturating
  `blend_picture`.
- **CI (`.woodpecker/release.yaml`, `scripts/`).**
  `verify-freebsd-dist.sh` (MANIFEST from download.freebsd.org plus
  ftp.de.freebsd.org and mirror.aarnet.edu.au, all reachable copies
  identical, at least one mirror), `fetch-verified.sh` (rustup-init against
  its `.sha256`), `check-release-tag.sh`, `cargo-deb` 3.8.0 and
  `cargo-audit` 0.22.2 pinned by version, `SHA256SUMS`. No checksum is
  stored in the repository, and base images stay referenced by tag.
  Tested offline by `tests/ci_scripts.rs` (fake `curl`); see NOTES.md
  section 14.
- **Test fixes found along the way.**
  - `check_executable_searches_path_for_bare_names` replaced `PATH` while
    other tests spawned programs. It now prepends.
  - Two `device_lock` tests now poll when re-taking a lock that was just
    released.
- **Coverage.** 95.7% of lines. The new modules are at 99% or above; what
  is left needs a non-root user (the `--replace` permission path) or a real
  keypad.
- **Not yet verified on hardware:** the FreeBSD `process_identity`, the
  FreeBSD devd permission rule and the new Linux udev rule.

## v0.14.1 — Bug fixes found while raising test coverage and testing on hardware

### User-facing changes
- **`dak --map` no longer hangs when its input ends.** With standard input
  closed or exhausted (e.g. `dak --map </dev/null`, or a pipe that runs dry)
  the wizard used to repeat its question forever at full CPU. It now stops with
  "input ended before the mapping was complete; nothing was written" and exit
  status 1. A read error on standard input ends it the same way.
- **A `SIGUSR1` or `SIGHUP` sent right after startup is no longer lost.** A
  rescan or reload requested just after dak reported that it was ready (for
  example by a udev/devd hook that fires as the service starts) could be
  silently ignored until the next signal. It is now always acted on.
- **FreeBSD: reloading with `SIGHUP` no longer loses the keypad.** After a
  reload dak reported the keypad "not found" (and, in the foreground,
  exited), because the old connection kept the device open. Found while
  testing on real hardware.
- **`dak --map` encoder capture is more forgiving.** Turn each way by any
  number of notches; extra notches and a knob push during the turn step are
  ignored instead of being recorded as the second direction.
- **Missing programs in `$(...)` are reported at startup** also when the
  command uses variables (`$(/usr/bin/expr $count + 1)`), instead of every
  action failing silently. The examples now use plain program names (`expr`,
  `date`, ...), so they also work on FreeBSD, where some of these live in
  `/bin`.

### Details
- Coverage went from 87.4% to 95.6% of lines (`main.rs` 70.9% → 93.4%,
  `map.rs` 65.6% → 91.8%). What is still uncovered is listed under "Status /
  known gaps" in `AGENTS.md`; how to measure is in `NOTES.md` section 12.
- **Lost signal (`src/main.rs`).** `Supervisor::run` sampled the reload/rescan
  counters when it started, after `serve` had sent `READY=1`. A signal counted
  in between was treated as already handled. The counters are now fields set
  in `Supervisor::new` (right after the signal handler is installed).
  `supervisor_acts_on_requests_made_during_startup` fails against the old
  sampling. Found on FreeBSD, where parallel tests widened the gap.
- **`--map` input (`src/map.rs`).** The `ask_*`/`confirm` helpers, which read
  stdin directly, became methods of `Console<R: BufRead, O: Write, E: Write>`
  that return `Result<_, MapError>`. New `MapError::InputClosed` and
  `MapError::Input` variants, and `MapError` implements `Display`.
  `run_map_wizard` is now device glue around testable steps: `choose_device`,
  `choose_protocol_version`, `map_connected` (steps 2–6, generic over
  `ButtonDevice` and the new `InputSource`) and `recheck_display`.
- **New `src/input.rs`.** It contains:
  - the `InputSource` trait (`read_report`), implemented for mirajazz's
    `DeviceStateReader`
  - `decode_report`/`encode_report`, replacing `main.rs`'s inline ACK check
    and `map::raw_event`
  - `ScriptedInput`, a channel-fed fake reader
- **`run_device` split up (`src/main.rs`).**
  - The input-loop state moved into `Session<D: ButtonDevice>`, with one
    handler per event (`on_report`, `on_timer`, `on_click`, `on_exec`,
    `on_refresh`, `reset_after_disconnect`) and `run_connection`, the
    `select!` loop over an `InputSource`.
  - Raw-code translation is the pure `route()` → `Dispatch`.
  - `await_reconnect` is generic over a `Reopen` trait; `ReopenDevice` is the
    real rediscover-and-connect.
  - Behaviour is unchanged.
- **Restored tests.** Commit `1661197` had replaced 18 dispatch tests in
  `main.rs` instead of adding next to them. The 14 still meaningful ones are
  back (press/release edges, short/long/double click, encoder turns, action
  lists, timer delivery, unknown scenes), adapted to the `variables` argument.
- **New tests.**
  - `main.rs` unit tests: `Supervisor` (busy/failed/cancelled starts,
    undrivable and unopenable devices, `--wait`, `finished`, parking, quit),
    `Session`/`route`/`run_connection`, `await_reconnect` (retries, give up
    and park, stop).
  - `map.rs` wizard tests (every question, EOF and read errors, scripted
    capture).
  - `logging` section type errors and `default_log_file` order (now through a
    pure `default_log_file_from`).
  - `apply_assignment` rejections, `$(...)` into strings (non-UTF-8 output,
    failing command), timer seconds from a variable, string-length checks at
    load time.
  - Variable declaration and expansion edge cases, `--replace` without a
    holder record and lock I/O errors.
  - Premultiplied-BGRA colour bitmaps (`font_builder` gained `Glyph::Bgra`).
  - `SceneRunner` edge cases.
  - Binary runs for `--map` with closed stdin, startup warnings and
    `-d fonts`, file logging without `HOME`, an absent configured device, and
    a service handling SIGUSR1/SIGHUP with an absent device and an
    unopenable log file.
- **Tests no longer need the gitignored `config.json`.** Two tests read the
  user's own file and failed on a fresh checkout.
  `load_config_reads_repo_config_json` became `shipped_example_config_loads`
  (it loads `config.json.example`), and the working-directory lookup test
  checks `config_search_dirs` directly. `AGENTS.md` now says so explicitly.
- **Test robustness.**
  - The parking tests retry when a just-released lock still looks held (a
    parallel test's `fork` briefly copying the fd).
  - `tests/daemon.rs` kills its spawned `dak` if a test fails, instead of
    leaving it running.
- **Small cleanup.** `text::format_ranges` lost a `(cont.)` branch that could
  never run.
- **FreeBSD reader thread (`vendor/async-hid-freebsd`).** The `hidraw_bsd`
  background reader waited in a bare `read(2)`, which never ended on an idle
  keypad, so a dropped connection kept `/dev/hidrawN` open. `hidraw(4)` allows
  one open, so a SIGHUP reload could not reopen it. The thread now polls
  (`poll(2)`, 200 ms), stops when its channel's receiver is dropped, and
  `HidrawDevice::drop` joins it (needs nix's `poll` feature). New hardware
  test `reader_releases_the_device_when_dropped` (fails on the old backend).
- **`--map` turn capture.** `TwistCapture` ignores codes seen pressed, so a
  push's release is never a turn. The prompt asks for any number of notches
  each way.
- **Validation.** `validate_command_rhs` checks the program word of a
  `$(...)` command that has references in its arguments. Examples use bare
  program names; the `scene-navigation.json` clock fits 6 columns.
- Verified on real hardware on Debian 13 and FreeBSD 15.1 (VMs with the
  keypad passed through): `cargo test` with the hardware tests running,
  `dak --map`, every press kind, turns, scene switches, SIGHUP, unplug and
  re-plug. See `NOTES.md` section 7.

## v0.14.0 — Runs as a proper daemon: background mode, logging, reload, one dak per keypad

### User-facing changes
- **Service support.** The `.deb` ships a systemd user unit
  (`systemctl --user enable --now dak`): dak starts with your graphical
  session, reports when it is ready, reloads with `systemctl --user reload
  dak` and stops at logout. Without systemd (e.g. FreeBSD) an XDG autostart
  example (`dak.desktop`, `dak --detach --wait`) starts dak with the desktop;
  INSTALL.md shows how to stop it at logout.
- **`--detach`** runs dak in the background. Config errors still show in the
  terminal, and the command only returns once the keypads are connected (or
  with the daemon's own exit status and error). **`--pid-file PATH`** writes
  the process id.
- **Signals.** `SIGTERM` now stops dak cleanly like Ctrl-C (buttons cleared,
  keypad shut down) instead of leaving stale images; a second one exits at
  once. `SIGHUP` re-reads the config: an invalid one is reported and the
  running one kept, a valid one restarts every keypad with it (from
  `on_start`, variables reset) and reopens the log file. `SIGUSR1` looks for
  keypads again.
- **Keypads that come back later.** A keypad dak gave up on
  (`device_reconnect_max_attempts`) is released and picked up again on
  `SIGUSR1`. Run as a service, dak keeps running without any keypad instead
  of exiting. Inactive udev and devd rules that send `SIGUSR1` whenever a
  keypad is plugged in are included as examples.
- **One dak per keypad.** Two dak instances (same or different users) no
  longer both drive the same keypad. The second one skips it with a message
  naming the holder's user and pid; `--wait` waits for the keypad to be
  released (good for switching users) and `--replace` stops your own running
  dak and takes over. `dak --map` refuses a keypad in use.
- **Logging.** New top-level `logging` section: outputs `console`,
  `journal` (with priorities, so `journalctl -p warning` works), `syslog`,
  `file` (timestamped, rotatable), or the default `auto` (journal under
  systemd, syslog when detached, console otherwise); plus `level`, `debug`,
  `syslog_facility` and `timestamps`. New flags `--log-level`, `--log-file`
  and `--syslog`.
- **Exit statuses.** 0 ok, 1 failure, 2 bad command line, 3 config error,
  4 no configured keypad, 5 all keypads in use by another dak.
- Programs run by actions, `text_exec` and `image_exec` get `/dev/null` as
  input and never the terminal; a failing `text_exec`/`image_exec` program's
  error output is shown in the warning.

### Details
- New modules: `src/exit.rs` (statuses, `EXIT_CODES` checked against
  dak(1)), `src/control.rs` (one signal task for INT/TERM/HUP/USR1 feeding a
  `Controller`: quit flag plus reload/rescan counters so bursts collapse;
  level-triggered `StopSource`/`StopSignal` replacing the per-iteration
  `tokio::signal::ctrl_c()` calls that could lose a Ctrl-C arriving
  mid-event), `src/lock.rs`, `src/daemon.rs`; `src/log.rs` rewritten.
- `main` is a plain function: parse CLI, bootstrap logger (CLI level/-d,
  console or journal), absolute config path, load + validate config, open
  log outputs, then fork if `--detach`, then build the tokio runtime by hand
  (forking must precede runtime threads).
- Logging: `Log` stays `Copy`, gains a `Level`; a debug line needs level
  debug and its subsystem. Lines go through a process-wide `Sinks`
  (console; journal = stderr with `<N>` per line; syslog via libc
  openlog/syslog("%s"); file appended 0600 in a 0700 dir, RFC 3339 ms
  timestamps, reopenable). `auto` = journal when `JOURNAL_STREAM` matches
  fd 2's dev:ino, syslog when detached, else console. CLI outputs are added
  after `auto` is resolved; `-d` raises the level unless `--log-level`.
- Locking: `flock(LOCK_EX|LOCK_NB)` on
  `dak-<vid>-<pid>-<serial|path-…>.lock` in `$DAK_LOCK_DIR`/`/run/lock`/
  `/tmp`, holder record pid/uid/user/since. Opened
  `O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC`, regular files only, without `O_CREAT`
  first (`fs.protected_regular`), created `O_EXCL` + `fchmod 0666`, read-only
  fallback. `--replace` signals only same uid or as root, 10 s timeout.
  Lock held through reconnects, released while parked. NOTES.md section 10.
- Detach: pipe, fork, setsid, fork, chdir /, stdio to /dev/null, pid file
  (O_NOFOLLOW; removed at exit only if it still holds our pid). The parent
  blocks on the pipe for one `StartupReport` (`R<text>`/`F<status> <text>`,
  last error from `log::last_error`). sd_notify is hand-written (datagram
  to a path or Linux abstract `@` socket).
- Supervisor (`main.rs`): JoinSet of device tasks, `LockTable` shared with
  them, per-generation `StopSource`. Device tasks report `Started::
  {Connected, Waiting}` once; READY=1 is sent after all reported or ended.
  Give-up parks the task (`park_until_rescan`) instead of ending it.
  Reload: RELOADING=1 + MONOTONIC_USEC, validate, rebuild logging, stop the
  generation (each device restores and shuts down), fresh `Variables`,
  rediscover, retain only still-matched locks, restart. Idle foreground
  exits 4 (0 on a clean quit); `service_mode` (detached or NOTIFY_SOCKET)
  waits with a STATUS line.
- Child processes: stdin `/dev/null` for exec kinds, `$(cmd)` and action
  commands; exec stderr drained concurrently (previously piped and never
  read, so a chatty program could block until the 5 s timeout), first 512
  bytes quoted in the failure.
- Packaging: cargo-deb assets for the unit, the udev example and
  `dak.desktop` and `examples/service.json`; release.yaml stages
  `dak.desktop`, the devd example and service.json, and asserts them in the `.pkg`/`.deb`s.
- Docs: dak(1) gains RUNNING IN THE BACKGROUND, SIGNALS, full EXIT STATUS,
  NOTIFY_SOCKET/JOURNAL_STREAM/DAK_LOCK_DIR/XDG_STATE_HOME, lock/pid/unit/
  autostart/hook FILES and rewritten NOTES; dak-config(5) gains LOGGING; README
  Logging, Running in the background, Signals, One dak per keypad; INSTALL.md
  Running as a service; NOTES.md sections 10-11. The README's stated
  version (stuck at v0.10.1) is fixed and now checked by a test.
- Tests: new `tests/exit_status.rs`, `tests/logging.rs`,
  `tests/device_lock.rs` (re-runs itself as a second lock-holding process
  for `--replace`), `tests/daemon.rs` (detach life cycle, service-mode
  reload/rescan, log reopen after rotation); packaging tests for the
  service files; unit tests throughout. Flaky
  `wait_until_stops_when_cancelled` no longer depends on a fixed 30 ms.
- Not verified on real hardware yet (the dev container sees the keypad in
  sysfs but has no `/dev/hidraw*`): a live device session across
  SIGHUP/SIGUSR1/parking, and autostart on a FreeBSD desktop. An rc.d script
  was considered and dropped: rc.d cannot start a service in a user's session.

## v0.13.0 — Styled button text, emoji and custom fonts

### User-facing changes
- Button text (`text`, `text_value`, `text_exec`) now understands tmux-style
  markup: `#[bold]`, `#[italics]`, `#[fg=red]`, `#[bg=blue]` (highlight),
  `#[align=left|centre|right]`, `#[default]` and friends, with `##` for a
  literal `#`. Styles carry over to the next lines until changed. A tag dak
  cannot parse is shown as written and logged as a warning (for a literal
  `text_value`, already when the config loads).
- New, non-tmux `#[u=1F600]` inserts any Unicode character by its code
  point; `#[u=1F44D,1F3FD]` and `#[u=1F44D,u=1F3FD]` insert several.
- Emoji and other symbols are drawn with an embedded monochrome Noto Emoji
  font (in the text colour) instead of a box. A line holds 6 columns; emoji
  and other wide characters take two, and characters are no longer cut in
  half. Skin tones, joined emoji and flags show only their first part.
- Real bold, italic and bold-italic faces of DejaVu Sans Mono are embedded,
  all the same width, so mixed styles stay monospace.
- New `markup` setting, `"tmux"` (default) or `"none"`, in `defaults` and per
  text button. **Behaviour change:** text that happens to contain `#[` or `##`
  now renders differently; set `"markup": "none"` to keep the old output.
- New `defaults.fonts` lets you draw text with your own font files
  (`regular`, `bold`, `italic`, `bold_italic`, `emoji`, `extra`; `~`, `$variables` and
  `.ttc#N` faces supported, up to 256 MiB). Characters a font lacks fall back
  to the embedded fonts. A missing or broken font file stops dak from
  starting. Fonts are loaded once; `$defaults.markup` is readable,
  `markup`/`fonts` are not assignable.
- Colour bitmap emoji fonts (CBDT/sbix, e.g. Debian/Ubuntu's
  `fonts-noto-color-emoji`) are drawn in full colour. COLR and SVG colour
  fonts cannot be drawn: one with no plain outlines at all stops dak from
  starting, one that also has outlines is drawn in monochrome with a warning.
- Configured fonts are checked at startup; if some characters cannot be
  drawn you get one warning with the count and the embedded font they fall
  back to.
- New debug mode `-d fonts` (only active when `defaults.fonts` names a
  font): lists every font in lookup order, embedded ones included, with
  each configured font's character counts and its undrawable characters as
  ranges (`U+1F1E6-1F1FF,1F3FB`) grouped by reason - COLR layers, SVG
  picture, unsupported bitmap, probably unsupported sbix image, empty glyph
  - at most 20 lines per font.
- Chinese/Japanese/Korean work through a new `defaults.fonts.extra` font
  (e.g. Noto Sans CJK), tried after the emoji fonts; Latin stays in DejaVu
  and CJK characters take two of the six columns, sized to fill them.
  Bold/italic text now falls back to your configured `regular` font before
  giving up, so a CJK `regular` font no longer shows boxes in bold.
- Not supported yet: right-to-left scripts (Hebrew, Arabic), emoji
  sequences (skin tones, joined emoji, flags) and COLR/SVG colour fonts.
  Formatting tags past the visible 6x3 area still take effect.
- The `.deb` packages now ship a complete `/usr/share/doc/dak/copyright`
  with the full AGPL text (before, it only named the licence) plus the
  embedded fonts' licences; the FreeBSD package installs the same file.
- The release binary is about 3.7 MB larger (the embedded fonts, plus PNG decoding for colour emoji).

### Details
- New `src/markup.rs`: `Markup::{None, Tmux}` (`MARKUP_VALUES`), `Align`,
  `Style { bold, italic, fg, bg }`, `Span`, `Line { spans, align }`, and
  `parse(text, markup) -> Parsed { lines, warnings }`. Tag bodies split on
  commas and whitespace; each tag is fully validated into `Op`s before any is
  applied, so a bad attribute leaves the whole tag literal. `u=` starts a
  code-point list continued by bare hex tokens (hex-only attribute names do
  not exist, so this is unambiguous); a bare hex token without a preceding
  `u=`, surrogates and values above U+10FFFF are errors. An unterminated
  `#[` is literal to the end of its line.
- `src/text.rs` rewritten around `render_lines(&[Line], background,
  text_color, &FontSet, ImageFormat)`. `FontSet` holds per-style lookup
  chains and an emoji chain of `FontArc`s; `FontSet::embedded()` is parsed
  once (`OnceLock`), where the old code parsed the font on every render.
  Glyph lookup skips glyphs with id 0 or without an outline (colour-only
  emoji glyphs). Emoji-chain glyphs are fitted into their cells (never
  enlarged) and vertically centred on the line; text-face glyphs advance by
  their own width, so proportional configured fonts keep their spacing. The
  scale now comes from the widest laid-out line instead of
  `char_count * advance('M')`. Line cutting uses grapheme clusters and
  `unicode-width` (new dependencies `unicode-segmentation`,
  `unicode-width`); U+FE0E/FE0F/200D are dropped. `bg` highlights fill the
  line box behind their clusters, and glyphs now blend over the actual
  pixel rather than the canvas colour. `render_text`/`render_text_colored`/
  `render_error_image`/`button_text` keep their signatures.
- Colour bitmaps and the scan: `drawable_glyph` also accepts glyphs whose
  largest raster image is PNG or premultiplied BGRA; `decode_bitmap` decodes
  them (BGRA un-premultiplied by hand) into a per-`FontSet` cache keyed by
  font data address and glyph id, and `render_lines` fits the picture into
  its cells and the line height, keeping its aspect, then alpha-blends it.
  `resolve` returns a `Resolved { font, id, fitted, bitmap }`. New
  `scan_font` (direct `ttf-parser` 0.25 dependency, the version ab_glyph
  already used) walks all Unicode cmap subtables and classifies each mapped
  character (outline / bitmap / undrawable), skipping `is_blank_by_design`
  characters, and notes COLR/SVG tables. `load_font_file` now returns
  `(FontArc, FontScan)` and refuses fonts with nothing drawable;
  `FONT_KEYS`/`FontPaths` gain `extra`; `FontSet` gains `regular` (tried for
  bold/italic after the style chain) and `extra` (after the emoji chain,
  fitted into cells like emoji); the extra slot's gap warning says the
  characters are shown as a missing-glyph box; fitted glyphs are sized by
  the font's em box (OS/2 typographic metrics when they span exactly one em,
  as CJK fonts' do, else centred in the line box) to `FITTED_EM_FILL` = 93%
  of the line height, capped by their cells' width, and centred on the line
  by that em box - measured with Noto Sans CJK: 日本語 lights 44-48 of 60
  pixel columns (31-36 before), with 3 blank rows between three stacked
  lines (1 at 100%, which looked cramped on the keypad);
  `FontSet::load` returns `(FontSet, FontReport { warnings, details })`;
  `LoadedConfig::font_details` carries the code-point lists, printed by
  `main.rs` as `fonts` debug output (new `Subsystem::Fonts`, `-d fonts`/
  `font`). `FontScan` records outlines and, per undrawable character, an
  `Undrawable` reason (`classify_undrawable`: COLR via `is_color_glyph`, SVG
  via `glyph_svg_image`, other raster formats, an `sbix` table without a
  readable image, else empty); `format_ranges` merges code points into
  Cisco-VLAN-style ranges, wraps at 100 columns with labelled `(cont.)`
  lines and caps them at `FONT_DEBUG_MAX_LINES` = 20 per font plus one
  "… N more ranges (M characters) not shown" line. `MAX_FONT_FILE_BYTES` is 256 MiB (was
  32). Scan timings on real fonts are in `NOTES.md` section 9.
- Fonts added under `fonts/` unmodified: `DejaVuSansMono-{Bold,Oblique,
  BoldOblique}.ttf` (2.37, same release as the existing regular face) and
  `NotoEmoji-VariableFont_wght.ttf` (google/fonts `ofl/notoemoji`, upstream
  googlefonts/emoji-bw v3.000, ab_glyph uses its default instance), plus
  `fonts/OFL.txt`.
- Config: `DEFAULTS_KEYS` gains `markup`/`fonts`; new `SETUP_ENTRY_FIELDS`
  constant replaces the hard-coded field list (the unknown-field message now
  lists all six). `check_markup_field` allows `markup` on text types only.
  `check_font_paths` validates the `defaults.fonts` shape; `load_fonts`
  expands `$` (initial variable values) and `~` then calls `FontSet::load`,
  whose per-slot errors (missing, not a regular file, >32 MiB, not a font,
  no such collection face) become config errors. `LoadedConfig` gains
  `fonts: Arc<FontSet>` (the shared embedded set when none is configured).
  `Defaults` gains `markup` and `fonts: FontPaths`. `RawSceneOp` and the
  three text `SceneOp`s carry `markup: Option<Markup>`.
- `SceneRunner::set_text_settings(markup, fonts)` (called from `run_device`)
  and a shared `render_button_text` used by the `text`, `text_value` and
  `text_exec` paths; `active_markup` mirrors `active_background` for exec
  results. `classify_target` marks `defaults.markup`, `defaults.fonts` and
  `defaults.fonts.*` read-only; `Variables::read` serves `$defaults.markup`.
- Packaging: new hand-written DEP-5 `debian/copyright` (full AGPL-3.0-or-later,
  Bitstream-Vera, Arev and OFL-1.1 texts; none is in
  `/usr/share/common-licenses` on trixie or Ubuntu 26.04), installed via an
  explicit cargo-deb asset, which stops cargo-deb generating its name-only
  file. `[package.metadata.deb] section = "utils"`. Both `.deb` CI jobs now
  compare the packaged copyright with the repository file, check all four
  `License:` paragraphs, and run `lintian --info` report-only (locally the
  only finding is `no-changelog`). The FreeBSD job stages the file as
  `share/doc/dak/copyright` and asserts it is in the `.pkg`;
  `scripts/build-freebsd-pkg.py` takes a repeatable `--license` defaulting to
  `AGPL3 AREV BITSTREAM OFL11` with `licenselogic: multi`. See `NOTES.md`
  section 8.
- Tests: parser (`src/markup.rs`), rendering (bold is heavier, italic is
  slanted, the four faces share one advance, fg/bg colours, alignment,
  emoji drawn, width cutting), new `tests/text_markup.rs` (config
  validation, font loading/errors, `~`/`$` expansion, read-only targets),
  new `SceneRunner` tests for markup in all three text types and custom
  fonts, new `tests/colour_fonts.rs` with in-memory test fonts from
  `tests/common/font_builder.rs` (CBDT drawn in own colours/aspect/over
  highlights, COLR-only/SVG-only/empty fonts refused, COLR+outline and
  partly-drawable warnings, 256 MiB limit), new `tests/cjk_fonts.rs`
  (`extra` draws CJK in two columns, emoji fonts win over it, bold/italic
  fall back to the configured regular font), `embedded_fonts_scan_clean`, new `tests/packaging.rs` (copyright matches the licence files,
  covers every font, is installed by both packaging paths), and
  `tests/man_pages.rs` now also checks `SETUP_ENTRY_FIELDS`, `MARKUP_VALUES`
  and `FONT_KEYS` are documented. New `examples/styled-text.json`.

## v0.12.0 — Survive sleep, unplug and USB resets

### User-facing changes
- dak no longer dies when the computer goes to sleep or the keypad is
  unplugged or reset. It prints `device #N disconnected (...); waiting for it
  to come back`, looks for the same device again, and once it is back prints
  `device #N reconnected (...)`, reapplies the current brightness and repaints
  exactly what the buttons showed before: current scene, buttons inherited
  from earlier scenes, variables, refreshing buttons and `*_exec` programs.
  A key held down during the disconnect counts as released. Ctrl-C still
  exits while waiting.
- New settings `device_reconnect_interval` (seconds between attempts,
  default 15, minimum 1; first attempt is immediate) and
  `device_reconnect_max_attempts` (default 0 = unlimited), in `defaults` or
  per device. When the attempts run out, dak reports
  `device #N did not come back after M attempts; giving up on it` and stops
  driving that device; once no device is left it exits non-zero. Both are
  readable (not writable) as `$defaults.*`.
- While a device is away, the errors from failed draws are no longer printed
  (only with `-d device`).
- One device failing no longer stops the other configured devices.
- FreeBSD: reconnect may be flaky and needs more troubleshooting (see the
  README); it has only been tested in a VM with USB passthrough.

### Details
- Cause of the crash: the input loop `break`s on any read error, the
  cleanup then wrote to the gone device, `device.shutdown().await?` failed
  and `main` returned the first device task's error, ending the process.
- New `src/reconnect.rs`: `SwappableDevice<D>` implements `ButtonDevice`
  over an `RwLock<Option<Arc<D>>>` plus a `watch` connection flag. Calls
  fail fast with `SwapError::Disconnected` while no connection is attached;
  a call failing with a disconnect error detaches the connection itself
  (only if it is still the current one, via `Arc::ptr_eq`) and wakes
  `disconnected()` waiters, so a write can notice a loss before the reader.
  `is_disconnect_error` recognizes async-hid `Disconnected`/`NotConnected`,
  OS errors ENODEV/ENXIO/EIO and timeouts, including the FreeBSD backend's
  `nix` errno values matched by name. `ReconnectPolicy::resolve` combines
  per-device and `defaults` settings; `wait_until` polls with a 1-based
  attempt number, is cancellable, and returns `Found`/`Cancelled`/`GaveUp`.
- `ButtonDevice` gained a default `is_connected()`; `SceneRunner` routes
  device-write failures through `device_error`, which demotes them to a
  `device` debug line while disconnected. New `SceneRunner::redraw_all`
  re-resolves and re-applies every button in `active_setup`, leaving
  still-running `*_exec` tasks alone and restarting finished ones with a new
  generation; `ExecTracker::is_running` added.
- `main.rs`: connection setup moved into `connect_device`; `run_device`
  wraps the connection in `SwappableDevice` and runs a `'connection` loop
  whose input loop ends in `SessionEnd::Quit` or `Disconnected`. On
  disconnect the reader is dropped, press-tracking state is reset and
  `await_reconnect` rediscovers via `list_devices` +
  `discovered_device_matches`, reconnects with the current runtime
  brightness (`current_brightness`), swaps the connection in and calls
  `redraw_all`. Cleanup/shutdown are skipped when the device is gone.
  `main` now waits for all device tasks and returns the first error last.
- Config: `DEFAULTS_KEYS` gains both keys, `Defaults` gains
  `device_reconnect_interval`/`device_reconnect_max_attempts`, `Mapping`
  gains optional overrides (`skip_serializing_if`, never written by
  `--map`); `check_reconnect_value` validates both places, removing device
  keys before serde so errors are reported once. Both are read-only
  `$defaults` targets.
- Tests: unit tests for `SwappableDevice`, error classification, policy
  resolution, `wait_until` (retry, cancel, give-up, last-attempt success),
  messages and `current_brightness`; scene-runner tests for `redraw_all`
  (inherited buttons, exec restart/leave-alone, swapped connection);
  validation tests for the new keys; `--map` output unchanged.
- Verified on FreeBSD 15.1 in a VM against a real AKP03E: `usbconfig`
  power off/on and reset, `devctl detach` and hypervisor unplug/replug all
  detected with one warning, reader thread exits cleanly, 0% CPU while
  waiting, Ctrl-C while waiting exits promptly. One hypervisor replug left
  the keypad un-enumerable by the kernel (`USB_ERR_TIMEOUT`); recorded in
  `NOTES.md` section 7. `TODO.md` item 9 extended with SIGHUP device rescan
  and clean SIGTERM shutdown.
- Version bumped to `0.12.0`.

## v0.11.1 — No more false "program not found" warnings for programs in PATH

### User-facing changes
- A config that runs a program by bare name (e.g. `date` instead of
  `/usr/bin/date`) no longer prints a spurious "program not found" warning at
  startup. The name is now looked up in `$PATH`, exactly as it is when the
  program is actually run, so the warning only appears when the program really
  cannot be started. This applies everywhere a program can be named: `launch`,
  the `*_exec` setup types, command actions and `$(...)` substitutions.
- When a bare name genuinely is not found, the warning now reads
  `program not found in PATH: "<name>"`, making it clear where dak looked.
- `Cargo.lock` is now committed, so builds from source use the same dependency
  versions as the release packages.
- Version bumped to `0.11.1`.

### Details
- Cause: `check_executable` (`src/actions.rs`) ran `Path::exists()` on the
  program string, which for a bare name resolves against the working
  directory, while the program is launched via `Command::new` (`execvp`
  semantics), which searches `$PATH`.
- `check_executable` now branches on whether the `~`-expanded name contains a
  `/`: paths (absolute or relative) keep the old existence and execute-bit
  checks; bare names go through the new `find_in_path`/`find_in_path_list`
  helpers, which return the first `dir/name` across `$PATH` that is a regular
  file with an execute bit. Non-executable matches and directories are skipped,
  as `execvp` skips them. Empty `PATH` components are skipped rather than
  treated as the working directory; the worst outcome of that is a warning.
- `find_in_path_list` takes the `PATH` value as a parameter, so its unit tests
  do not touch the process environment.
- Tests: unit tests for `find_in_path_list` (first executable match wins;
  non-executable files, directories, empty components, empty names and an
  unset `PATH` all miss) and for `check_executable`'s bare-name path;
  integration tests in `tests/validation.rs` that drive all four
  program-taking config spots with a bare name under a temporary `PATH`
  (found: no warning; missing: one warning per use; non-executable: warned).
  New `SetPath` guard in `tests/common/mod.rs`, mirroring `SetHome`.
- `Cargo.lock` removed from `.gitignore` and committed.

## v0.11.0 — Configurable button background/text colours (transparent icons no longer turn white)

### User-facing changes
- Transparent button images (icons/PNGs with an alpha channel) no longer
  render with a white background. The transparent pixels are now composited
  onto a configurable colour, black by default, which matches the device's own
  black screen and the text rendering. This is a visible change for any config
  whose icons have transparent areas: those areas are now black unless you say
  otherwise.
- New `defaults.background` (default `#000000`) and `defaults.text_color`
  (default `#ffffff`) settings. `background` is composited under transparent
  image pixels and is the canvas button text is drawn on; `text_color` is the
  colour button text is drawn in, so a light theme is
  `"background": "#ffffff", "text_color": "#000000"`.
- An individual `setup` entry may override either colour for its own button
  with a `background`/`text_color` key. The override belongs to the button, not
  the scene: like the rest of a button's content it is kept until a later scene
  explicitly redefines that button.
- Both colours are writable at runtime, like brightness:
  `$defaults.background := "red"` and `$defaults.text_color := "#000000"`.
  They are also readable (`$defaults.background` expands to the string it was
  set from, name or hex). A colour change affects the next draw; buttons
  already on screen are not repainted.
- Colour values accept a `#RRGGBB` literal or a CSS basic colour name
  (`black`, `silver`, `gray`/`grey`, `white`, `maroon`, `red`, `purple`,
  `fuchsia`/`magenta`, `green`, `lime`, `olive`, `yellow`, `navy`, `blue`,
  `teal`, `aqua`/`cyan`, plus `orange`). The `#RGB` shorthand and alpha are not
  accepted. A bad colour in the `defaults` section or in a literal per-button
  `background`/`text_color` is a config-load error.
- The red "Error" label is deliberately unaffected: it stays red on black.
- Version bumped to `0.11.0`.

### Details
- New `src/color.rs`: `Color { rgb, text }` keeps the parsed channels plus the
  exact source text, so `$defaults.background`/`text_color` reads round-trip
  (`Color::parse`, `Color::channels`, `Color::text`; equality compares
  channels, so `red == #ff0000`). `flatten(image, background)` alpha-composites
  an image with an alpha channel onto an opaque background layer
  (`imageops::overlay`) and returns an RGB image; an image without alpha is
  returned untouched.
- The fix for the white background: mirajazz encodes button images with
  `DynamicImage::into_rgb8()`, which merely drops the alpha channel and keeps
  the hidden RGB (usually white). `flatten` runs before the image reaches the
  device in every draw path - `SceneOp::SetImage`, `image_exec` output, and the
  test-only `set_image_from_file` - so the pixels are already the intended
  colour.
- `Defaults` gained `background`/`text_color` and lost `Copy` (a `Color`
  contains a `String`); consumers now borrow or clone (`ClickDetector::new`
  takes `&Defaults`, `run_pressable_edge` takes `&Defaults`, `run_device`
  clones once per device).
- `src/text.rs`: new `render_text_colored(lines, background, text_color,
  format)`; the shared `render_image` fills the canvas with the background and
  alpha-blends glyph coverage over it (`fg*a + bg*(1-a)`) instead of replacing
  pixels, so anti-aliased edges are correct on a non-black background.
  `render_text` stays a white-on-black wrapper (used by `--map` and the
  hardware tests) and `render_error_image` stays red-on-black.
- `src/actions.rs`: `DEFAULTS_KEYS` and `check_defaults` accept the two colour
  keys; `check_button_op` gains a `check_colour_field` helper that allows
  `background` on `image`/`image_exec`/`text`/`text_value`/`text_exec` and
  `text_color` on the three text types only, parses literal colours at load,
  and defers `$`-referenced colours to runtime. `RawSceneOp`/`SceneOp` carry the
  colours as expanded `Option<String>`; the runner parses them at draw time and
  falls back to the global default with a warning when a `$` reference resolves
  to a non-colour (`SceneRunner::draw_colour`/`active_background`/
  `active_text_color`), rather than failing the scene. `SceneRunner` gained
  `set_background`/`set_text_color`.
- Runtime mutability reuses the existing assignment machinery:
  `SettableDefault` gained `Background`/`TextColor`, `Constraint` gained
  `Color`, `classify_target`/`classify_assign_target_syntax` recognise the two
  paths, and `check_default_assignment` type-checks them (a colour target takes
  a string RHS that parses as a colour). A `Color` has no range to clamp into,
  so an invalid value is discarded in favour of the configured default instead:
  a literal is a load error under `=`, a warning under `:=` and silent under
  `~=`; a value from a variable or command is only known at runtime and is
  always lenient (`=` behaves like `:=`). `apply_assignment` now returns a
  `DefaultEffect` (`Brightness`/`Color`), and command substitution gained
  `Conversion::Color` (its `default_value` is the configured colour's text,
  re-parsed by `apply_completed_assignment`).
- `src/variables.rs`: `Variables` stores the two colours, reads them back as
  their source text, reports them as `str` (`kind_of`), and exposes
  `background`/`text_color` getters and setters.
- `src/main.rs`: `run_device` passes the configured colours to the runner;
  assignment side effects push a colour with `set_background`/`set_text_color`.
- Docs: `man/dak-config.5` gained a `COLOURS` section and documents the two
  defaults, the per-button overrides and the assignment/read behaviour;
  `man/dak.1` was regenerated for the version bump; `README.markdown` and
  `config.json.example` describe the new keys.
- Tests: `src/color.rs` unit tests (parse/aliases/rejects, source text,
  `flatten` opaque/transparent/partial-alpha), `src/text.rs` colour rendering,
  `src/actions.rs` assignment/validation units, plus the existing
  `tests/scene_operations.rs`/`tests/scene_runner.rs` literal updates and new
  runner tests for a composited transparent image and a runtime colour
  assignment.

## v0.10.1 — Man pages, richer `--help`, stricter event validation, and worked examples

### User-facing changes
- New `dak(1)` and `dak-config(5)` man pages, shipped in the Debian/Ubuntu
  `.deb` and the FreeBSD `.pkg` packages: the command line (options, config
  search order, environment, exit status) and the complete `config.json`
  format (defaults, variables, scenes, devices). `man dak` and
  `man dak-config` work after a package install; a source checkout has them
  in `man/`.
- `dak --help` now shows the full descriptions (with `dak -h` keeping the
  short summary), because the rich text also feeds the generated man page.
- An event name a control does not support (e.g. a typo like `short_pres`, or
  a rotation event on a button) is now a config-load error instead of a
  binding that silently never fires.
- Seven new worked example configs, each illustrating one feature area (scene
  carry-over, media control, scene navigation, push-to-talk, launcher with
  icons, counters/modes, and a press scene preview), indexed in
  `examples/EXAMPLES.md`.
- The README and INSTALL documents now point at the man pages.
- Version bumped to `0.10.1`.

### Details
- `man/dak.1` is **generated** from the clap definition in the new
  `src/cli.rs` (moved out of `src/main.rs`) with `clap_mangen`, so its
  NAME/SYNOPSIS/DESCRIPTION/OPTIONS cannot drift from the real flags. The
  sections clap_mangen has no field for (config search order, environment,
  files, exit status, examples, notes, see-also) are a roff appendix in
  `tests/man_pages.rs`. Regenerate with
  `cargo test --test man_pages -- --ignored regenerate_dak_1`.
- The `Cli` help text was split into short `help` and full `long_help`
  (plus a `long_about`), which is what `dak --help` and the man page show;
  `dak -h` keeps the one-line summary.
- `man/dak-config.5` stays hand-written but is now guarded against the code's
  vocabulary: `TOP_LEVEL_KEYS`, `DEFAULTS_KEYS`, `SETUP_KINDS`,
  `CONTROL_EVENTS` and `ENCODER_EVENTS` (`src/actions.rs`) and
  `VARIABLE_KEYS`/`RESERVED_NAMES` (`src/variables.rs`) are public consts the
  loader uses, and `tests/man_pages.rs` requires the page to name every entry.
- `check_actions` now rejects an event outside the reference's set
  (`CONTROL_EVENTS` for buttons, `ENCODER_EVENTS` for encoders, their knob
  push included) instead of ignoring it; setup-type validation is now gated on
  `SETUP_KINDS`.
- `tests/man_pages.rs` was extended: it compares the committed `dak.1` to a
  fresh render semantically (normalized token multiset, so `clap_mangen`/`roff`
  need no version pinning), checks every CLI argument appears, and checks the
  `dak-config.5` vocabulary. `clap_mangen` is a dev-dependency only.
- `Cargo.toml` gained a `[package.metadata.deb]` section whose `assets` list
  keeps cargo-deb's implicit `"$auto"` assets and adds both pages under
  `usr/share/man/man1/` and `usr/share/man/man5/`; cargo-deb compresses
  anything under `usr/share/man/` itself, per Debian policy.
- The FreeBSD `.pkg` step and both `.deb` steps in
  `.woodpecker/release.yaml` now also assert the pages are present in the
  built artifact, so a package that silently drops them fails the release.
- README/INSTALL updated to advertise the pages.
- Added seven complete example configs under `examples/`
  (`scene-carry-over.json`, `media-control.json`, `scene-navigation.json`,
  `push-to-talk.json`, `launcher-with-icons.json`, `counter-and-modes.json`,
  `press-scene-preview.json`), indexed by `examples/EXAMPLES.md`; the existing
  `example_configs_load` test in `tests/validation.rs` keeps every file
  loadable.

## v0.10.0 — Config variables: declared values, assignment, and command substitution in actions and scene params

### User-facing changes
- New optional top-level `variables` section: declare global, typed variables
  (`int` or `str`), each with an optional range (int) or maximum length (str)
  and an initial value. Every variable must be declared; referencing an
  undeclared one is a config-load error.
- `$name` (or `$var.name`) reads a variable, and `$defaults.<name>` reads a
  `defaults` value, anywhere an action string or setup `params` is used and in
  a timer's seconds key. Values are resolved when they are used, so they always
  reflect the current state. Escape the next character with `\` to end a name
  (`$name\-kun`, `$name\ kun`); `\$` is a literal dollar sign. Breaking change:
  a literal `$` in a command or path must now be written `\$`.
- New assignment actions `$<target> <op> <value>`:
  - the target is a declared variable or a writable `defaults` parameter
    (`button_brightness`, `encoder_brightness`; the timing constants stay
    read-only);
  - `:=` clamps/truncates and warns, `~=` clamps/truncates silently, and `=`
    rejects an out-of-range or over-long value (both operators were previously
    rejected as "not implemented");
  - the value is an integer literal, a quoted string, another variable, or a
    `$(command)` substitution whose output is converted to the target's type.
    A result that cannot be converted/exited cleanly leaves the variable
    unchanged for `=`, while `:=`/`~=` fall back to the target's default.
- Commands now use a shell only when they need one: a command containing an
  unquoted shell operator (`|`, redirection, `;`, `&`, parentheses, ...) runs
  through `sh -c`, so pipelines work in action commands, `image_exec`/
  `text_exec`/`launch` params and `$(...)`; anything else runs directly with no
  shell.
- New `text_value` setup type: render text directly on a button, with `$`
  references expanded, without reading a file or shelling out to `echo`. Useful
  for showing a variable's value, and supports `refresh`.
- Scene `setup` params and timer seconds are re-resolved from the current
  variables every time they are used (on scene entry and on every refresh
  tick), so a refreshing button follows variable changes.
- A `variables` sample was added to `config.json.example`, and a new
  `examples/` folder holds complete, copyable configs indexed by
  `examples/EXAMPLES.md` (starting with an encoder that changes screen
  brightness using `bc`).
- Version bumped to `0.10.0`.

### Details
Added `src/variables.rs`:
- `VarType`/`VarDef`/`VarValue`/`VariableStore`, `Variables` (the global
  runtime state: the user store plus the current `defaults` values plus the
  loaded `Defaults` for failure fallbacks).
- `check_variables`/`check_variable`: name grammar (`^[A-Za-z][A-Za-z0-9_]*$`),
  mandatory `type`, only type-appropriate keys, `min <= max`, `1..=65535`
  `max_length` (default 255), and an in-range initial `value`; unknown keys,
  reserved names (`var`/`defaults`/`version`/`scenes`/`devices`) and
  wrong-type declarations are hard errors.
- `expand_with`/`references_in`/`parse_lone_reference`: the `$` grammar
  (`$name`, `$scope.name` only when the prefix is a known scope keyword so
  `$name.png` stays a path, greedy names, `\$`/`\\`/post-reference escapes,
  unknown scopes and undefined refs).
- The `defaults` scope is readable as `button_brightness`,
  `encoder_brightness`, `short_press_duration` and `double_click_gap` (all
  int), with the first two writable.

`actions.rs` assignment model:
- Replaced `Action::SetConfig`/`AssignedValue`/`ParamClass`/
  `classify_config_path`/`parse_set_config` with `AssignTarget`
  (`Variable`/`Default`), `AssignRhs` (`Int`/`Str`/`Variable`/`Command`),
  `AssignOp` and `Action::Assign`, plus `parse_assignment`/`parse_rhs`/
  `classify_target`/`classify_assign_target_syntax`.
- `apply_assignment` clamps ints and truncates strings per operator, applying
  defaults-side effects on the device; `clamp_int`/`truncate_str` hold the
  policy.
- `start_command_assignment`/`prepare_command_assignment`/`convert_output`/
  `conversion_failure`/`default_value`: `$(...)` runs on its own task, takes
  the first non-empty trimmed line for an int or the whole output with trailing
  newlines stripped for a str, and reports through a new
  `ExecEvent::Assignment`/`CompletedAssign` (applied by the input loop, which
  owns the device). `resolve_action` expands ordinary values but never an
  assignment target.
- `build_command`/`command_needs_shell`: quote-aware shell-operator detection,
  used by action commands, `params_command` (exec/launch) and command
  substitution.

Runtime wiring:
- One `Arc<Mutex<Variables>>` created in `main`, shared by every device and
  held by `SceneRunner` via `set_variables`; `run_action`/`run_actions`/
  `run_bound_action`/`run_pressable_edge` thread it through, and timer
  arm/rearm uses `timer_for_scene_with`.
- `scene_operations` split into `raw_scene_operations` + `resolve_scene_op`
  (and `scene_operations_with`); `SceneRunner` keeps each button's raw entry in
  `refresh_sources` and `refresh_button` re-resolves it, so refresh ticks pick
  up variable changes.
- `SceneOp::TextValue` added and handled alongside `Text` (screenless skip,
  accessors, validation accepting `text_value` and rejecting empty params).

Tests: unit coverage for declaration validation, expansion/escapes/scopes,
the reference scanner, assignment parse/apply/clamp/truncate, conversion and
its failure policy, shell detection, scene-op resolution/re-resolution, timer
seconds, and renderer accessors; integration coverage in `tests/` for loading
valid/invalid variable sections, references in scenes and timers, assignment
validation, command substitution, and that every example config loads.

Still to come (README TODO): per-scene variables, arithmetic/expression
right-hand sides (calculations are delegated to external tools such as `bc`),
explicit `str(...)`/`int(...)` conversions, an `env.` scope, and a per-scene
"compute" section.

## v0.9.1 — Recognizes the wider Ajazz/Mirabox device family; configurable per-device protocol version; documents the AKP03E rev.2 protocol/image-format investigation

### User-facing changes
- `dak` and `dak --map` now recognize twelve more USB vendor/product IDs
  beyond the one Ajazz AKP03E (rev. 2) unit this project has hardware to
  test against: the rest of the Ajazz AKP03 line (AKP03, AKP03E, AKP03R,
  AKP03R rev. 2) and several Mirabox-branded/rebranded equivalents (Mirabox
  N3 variants, Soomfon Stream Controller SE, Mars Gaming MSD-TWO, TreasLin
  N3, Redragon Skyrider SS-551), taken from the `mirajazz` author's own
  reference `opendeck-akp03` plugin. None of these twelve are verified by
  this project - see the README's "Help me support more devices" section
  for the full table and how to report success or failure with one of them.
- `dak --map`'s device picker now shows a human-readable name (e.g. "Ajazz
  AKP03R (rev. 2)") for every recognized device, with a note when picking an
  unverified one. It also now prints a short reference list of what
  `mirajazz`'s protocol versions 0-3 mean before asking which one to
  connect with - press Enter to keep the recognized kind's default, or type
  a different number.
- New optional `protocol_version` config key on each `devices` entry,
  overriding the recognized device kind's own default (which `dak --map`
  now also writes into its JSON output). Lets you override the connection
  protocol version for a specific unit by hand - e.g. for one of the twelve
  newly-recognized-but-unverified kinds above, if a different value turns
  out to work better than the one currently wired up for it.
- Normal startup no longer prints a single "N device(s) present: 1, 2, ..."
  summary line before connecting; instead each device prints its own
  "Connected to <name> s/n <serial> as device #<n> using protocol version
  <version>" line once it has actually connected (the old line was printed
  before connecting even started, so it claimed less than it looked like).
  A config device definition that has no matching hardware now also names
  what it was looking for ("device #<n> (<name> s/n <serial>, expecting
  <vid:pid>) defined in config was not found") instead of just its number.

### Details
Added:
- `hardware::Kind`: an enum for every recognized device, with
  `from_vid_pid`/`human_name`/`protocol_version`/`image_format`, plus
  `hardware::QUERIES` (13 `DeviceQuery` entries, replacing the single
  `hardware::QUERY`/private `main.rs`/`map.rs` copies of it). `hardware.rs`
  is now the single source of these identifiers - `main.rs` and `map.rs` had
  each kept their own private copy of one `QUERY`/`PROTOCOL_VERSION`/
  `IMAGE_FORMAT` "by convention"; with the table now at 13 entries that
  convention was dropped in favor of both importing directly from
  `hardware.rs`.
- `main.rs::run_device` and `map.rs::run_map_wizard` now resolve the
  connected device's `Kind` from its vendor/product ID and use its
  `protocol_version`/`image_format` instead of a single flat constant used
  for every device.
- `Mapping::protocol_version: Option<usize>` (`#[serde(default)]`, so it's
  absent-safe for older/hand-written configs): when set, `run_device`
  connects with it instead of the recognized `Kind`'s own default;
  `run_map_wizard` always fills it in with the value it actually connected
  with (`Some(kind.protocol_version())`) so the emitted config documents
  what was used, and prints the same value to the console as it connects.
  `map.rs`'s hand-rolled `mapping_json` pretty-printer (not `serde_json`
  directly, to keep its compact one-entry-per-line array formatting) gained
  a matching `"protocol_version": <value>|null` line.
- Investigated a discrepancy between this project's shipped, hardware-tested
  settings for the one owned device (`0300:3002`: `protocol_version = 2`,
  60x60 image, `Rot90`) and `opendeck-akp03`'s own table for that same exact
  ID (`protocol_version = 3`, 64x64 image). Built both configurations and
  ran them against the real unit. Protocol version 2 completed every test
  (connect, `set_brightness`, `set_button_image`/`flush`/`clear`, extended
  raw-input reads with real button presses and encoder turns) across the
  whole investigation with zero instability, matching its existing shipped
  track record. Protocol version 3 rendered images correctly and captured
  raw input correctly when it worked, but on two separate extended
  (~45s) raw-input reads with real button/encoder activity, the device
  dropped off the USB bus entirely partway through (blank screen, gone
  from `lsusb`); one needed a physical unplug/replug to recover, the other
  auto-recovered on its own. Both failures correlated with bursts of
  encoder-related activity. `Kind::Akp03ERev2` keeps protocol version 2 as
  authoritative: not merely "less verified" than the upstream table's
  claimed protocol version 3 for this ID, but demonstrated unsafe under
  sustained real use, documented on `Kind::protocol_version`'s doc comment.
  Every other `Kind` still uses `opendeck-akp03`'s table values as-is,
  explicitly marked unverified.
- `tests/hardware.rs`'s `discovers_only_ajazz_devices` now asserts every
  discovered device resolves to some `Kind` instead of hardcoding the one
  vendor/product ID pair; added unit tests in `hardware.rs` covering every
  `Kind`'s `from_vid_pid`/`human_name`/`protocol_version`/`image_format`,
  that `QUERIES`/the enum stay in sync, and that `Kind::Akp03ERev2` keeps
  its verified values. Added unit tests in `map.rs` covering
  `Mapping::protocol_version`'s JSON round-trip (present and absent/`null`).
- `map.rs`'s protocol-version prompt: replaced the initial yes/no `confirm`
  step with `ask_number_with_default` (new, alongside its pure
  `parse_number_or_default` helper, unit-tested like the existing
  `ask_number`/`parse_number` pair) - pressing Enter keeps the recognized
  kind's default, typing a number overrides it, matching the already
  Enter-friendly feel of the rest of the wizard. Printed alongside it: a new
  `PROTOCOL_VERSION_DESCRIPTIONS` reference table (one line per protocol
  version 0-3). Deliberately does not use the upstream `mirajazz` README's
  own "(aka long press, PTT)" phrasing for the "supports both keypress
  states" capability some versions lack: dak's own long-press/short-press/
  double-click detection (`press.rs`) is entirely software, timed off raw
  press/release edges, and works identically regardless of protocol version
  - `run_device`/`run_map_wizard` even unconditionally request
  `with_supports_both_keypress_states(true)` on every connection - so
  describing that capability in terms of dak's own long-press feature would
  have been misleading.
- `main.rs::main`'s single `"N device(s) present: ..."` summary line
  (printed before any device had actually connected) is gone; the
  now-otherwise-unused `Baseplane::from_present`/`baseplane` local (its
  only call site) went with it. `run_device` prints its own
  `"Connected to <name> s/n <serial> as device #<n> using protocol version
  <version>"` line (`log.info`, so still on by default) once it has
  actually connected, alongside the existing `log.debug(Subsystem::Device,
  ...)` breadcrumbs for `-d device` users. The unmatched-config-device
  warning also names what it was looking for now, instead of just its
  logical device id.

## v0.9.0 — Breaking: `~` no longer means "stay"; configurable brightness, `$`-actions, home-dir expansion

### User-facing changes
- **Breaking change:** a bare `~` action value no longer means "stay on the
  current scene" - use a bare `@` instead. There is no migration warning:
  an old config's `"~"` action now just becomes a literal (and almost
  certainly failing) attempt to run `~` as a command, so update any `"~"`
  action to `"@"` by hand.
- New optional `defaults` config keys `button_brightness`/
  `encoder_brightness` (both default `50`, range `0`-`100`), applied to
  every device's screen/encoder-LED brightness when it connects.
  `encoder_brightness` is unverified against real hardware: no Ajazz
  AKP03E/AKP03R unit with functioning encoder LEDs was available during
  development.
- Paths and commands (`image`/`text`/`image_exec`/`text_exec`/`launch`
  params, and plain command actions) now expand a leading `~` to your home
  directory, same as a shell: `~` becomes `$HOME`, `~/rest` becomes
  `$HOME/rest`.
- New `$path <op> value` action for changing
  `defaults.button_brightness`/`defaults.encoder_brightness` at runtime,
  immediately, without touching `config.json` or persisting across a
  reconnect, e.g. `"short_press": "$defaults.button_brightness := 100"`.
  Only `:=` is implemented: it clamps an out-of-range number into `0`-`100`
  and warns when it had to (`=`/`~=` are reserved syntax for a future
  release). Trying to set anything else - the rest of `defaults`, anything
  under `devices`/`scenes`, `version`, or a path that isn't a real config
  field at all - is a config-load-time error.

### Details
Added:
- `defaults.button_brightness`/`defaults.encoder_brightness`: `press::
  PressDefaults` renamed to `press::Defaults` (its name no longer matched
  what it held) and given the two new `u8` fields; `check_defaults`
  extended to validate them (`0`-`100`, with `0` explicitly valid, unlike
  the duration keys which still forbid it); `run_device` now calls
  `device.set_brightness`/`set_led_brightness` from the config instead of
  a hardcoded `50`.
- `Action::SetConfig` variant, and a `$`-action parsing/validation
  pipeline: `parse_set_config` (splits `$path <op> value`; the three
  operators - `:=`, `~=`, `=` - are checked longest-first so `:=`'s own
  `=` character is never mis-split as the bare `=` operator), `AssignOp`,
  `AssignedValue` (`Number(i64)`/`Text(String)` kept deliberately distinct,
  so a quoted `"123"` is never coerced into the number `123`),
  `classify_config_path` (settable vs. read-only vs. unknown - `devices.*`/
  `scenes.*` are read-only wholesale, since both sections are dynamically
  shaped with no fixed field list to check deeper than the section name),
  and `Constraint` (`NumberRange` used today, `MaxLength` reserved for a
  future string-typed settable parameter). The parsed numeric literal is
  a signed `i64`, specifically so a negative literal (`-10`) clamps up to
  the minimum instead of being rejected as unparsable.
- `ButtonDevice` trait gained `set_brightness`/`set_led_brightness`
  (implemented for the real `Device` and all 3 existing test mocks) and
  `SceneRunner` gained `set_button_brightness`/`set_encoder_brightness`
  passthroughs, so the new action reaches the device through the same
  testable seam as every other scene operation - no new shared/mutable
  state needed, since it's an immediate device call, never persisted or
  reapplied by a later `Stay`/scene switch.
- `expand_tilde` helper, applied at both config-load-time validation
  (`check_file_exists`/`check_executable`) and at the point paths/commands
  are actually built for runtime (`scene_operations`, `parse_command_line`
  - the latter covers `image_exec`/`text_exec`/`launch` and
  `Action::Command` uniformly, since they all funnel through it).
- A new `AGENTS.md` convention documenting the `X.Y.Z` version-bump policy
  itself: `X` only on explicit user request, `Y` for new features, `Z` for
  fixes/changes that add no new functionality.

Changed:
- `parse_action`/`check_action_value`/`check_action_values`: a bare `@`
  (empty scene reference) is now valid ("stay"), removing the old "empty
  scene reference" error for that case; the "at most one scene-changing
  action per event" counter simplifies to `item.starts_with('@')`,
  dropping the separate `~` check.

Testing:
- ~60 new/updated tests across `src/actions.rs`, `src/main.rs`,
  `tests/scene_runner.rs`, `tests/validation.rs`, `tests/scene_operations.rs`,
  `tests/action_types.rs`, plus a new `SetHome`/`ENV_LOCK` guard in
  `tests/common/mod.rs` (mirroring the one already private to
  `src/actions.rs`'s own unit tests) for deterministic `$HOME`-dependent
  integration tests.
- Verified end-to-end against real Ajazz AKP03E/AKP03R hardware (a Linux
  test VM): `cargo build`/`fmt --check`/`clippy`/`test` all clean, plus a
  live run demonstrating the clamp-and-warn behavior
  (`$defaults.button_brightness := 500` clamps to `100` with the expected
  warning) and confirming the shipped example config still runs correctly
  against the real device with the new `@`/tilde-expansion behavior.

## v0.8.2 — Prebuilt packages now available for every release

### User-facing changes
- No changes to `dak` itself since v0.8.1.
- Tagged releases now come with ready-to-install packages attached to the
  GitHub Releases page (github.com/theholm/dak/releases): a Debian trixie
  `.deb`, an Ubuntu 26.04 LTS `.deb`, and a FreeBSD 15.1-RELEASE `.pkg` (all
  amd64/x86_64), alongside GitHub's own automatically generated source
  archive.

### Details
The repo is developed on an on-prem Gitea instance (not internet-facing)
using Woodpecker CI, but releases needed to land on a public GitHub mirror.
Since Woodpecker can't run inside GitHub Actions and the on-prem host isn't
reachable from the internet, the release pipeline instead runs entirely on
the on-prem Woodpecker agent and pushes finished artifacts *out* to GitHub's
REST API (outbound-only, works even though nothing can reach in) - code
itself continues reaching GitHub via Gitea's own push-mirror feature,
independently of CI.

Added:
- `.woodpecker/release.yaml` - the only tag-triggered workflow
  (`event: tag`, `ref: refs/tags/v*`, never runs on branch pushes or PRs).
  Three independent steps (`freebsd-pkg`, `deb-ubuntu2604`, `deb-trixie`,
  in that order - `freebsd-pkg` first since it's the slowest, so it isn't
  left queued behind the others if agent concurrency is limited) run in
  parallel via `depends_on: []`, each producing one artifact into a shared
  `dist/`; `publish-github-release` depends on all three and runs
  `gh release create` once they're done. No separate source-tarball step -
  GitHub already auto-generates one from the tag, so building/uploading a
  redundant one ourselves was dropped. Every step uses a plain official
  base image (`rust:1.92-trixie`, `ubuntu:26.04`) and installs whatever it
  needs inline (apt-get/`cargo install`/`rustup`/the FreeBSD sysroot
  download) - an earlier version of this instead used prebuilt custom
  images to avoid redoing those installs on every release, but that
  required bind-mounting the Woodpecker agent's Docker socket, which needs
  the repo marked "Trusted" (an admin-only setting not available here), so
  that approach was dropped in favor of this simpler, slower-per-release
  one. Tags are rare (real releases only), so the extra download time per
  release is an acceptable trade-off.
- `cargo deb --deb-revision "1~trixie"` / `"1~ubuntu2604"` on the two `.deb`
  steps - cargo-deb's default naming (`dak_<version>-1_amd64.deb`) doesn't
  encode which distro a package was built for, so both steps produced an
  identically-named file into the same shared `dist/`, and the second one
  silently overwrote the first (only one `.deb` ever actually made it into
  a real GitHub release, with no indication which). The `~`-prefixed
  suffix matches Debian's version syntax for the revision component (which
  disallows hyphens - only digits/letters/`.`/`+`/`~` are permitted there),
  same convention Ubuntu PPAs use for the same purpose (e.g. `~ubuntu20.04`).
- `freebsd-pkg` references `${CI_COMMIT_TAG#v}` directly instead of an
  intermediate `VERSION=` shell variable assigned once at the top of the
  step - the variable came out empty in a real run's uploaded artifact
  (`dak--freebsd-amd64.pkg`, empty version) despite the identical pattern
  working fine in the since-removed, much shorter `src-tarball` step; exact
  mechanism not conclusively identified, but referencing the real
  environment variable at the point of use sidesteps the whole class of bug.
- `scripts/build-freebsd-pkg.py` - promotes the throwaway `.pkg`-building
  recipe from `NOTES.md` section 2.3 into a real, parametrized script (it
  discovers files by walking a staged install root instead of a hardcoded
  file list, so it isn't tied to `dak`'s current file set). Its `tar`
  invocation originally chained a relative `-C stage_root` after an
  absolute `-C manifest_dir` in the same command - GNU tar's `-C` is
  positional/cumulative, not reset per use, so the second `-C` resolved
  *inside* the first one's target and failed with
  `tar: stage-root: Cannot open: No such file or directory`. Fixed by
  resolving `stage_root` to an absolute path first (also fixed the same
  latent bug in `NOTES.md`'s original recipe, which apparently never
  actually hit it when first hand-validated).
- The FreeBSD sysroot extraction step originally carried over tar member
  paths from `NOTES.md`'s FreeBSD 14.5 `rsync`-based recipe unchanged, and
  failed against a real FreeBSD 15.x `base.txz` with "Not found in
  archive" for every single member. Root cause (found by actually
  downloading and inspecting a real `base.txz` with `tar -tvJf`): every
  member needs a leading `./` when extracting via `tar -x <member> ...`
  (GNU tar doesn't normalize that away for explicitly named members,
  unlike for `rsync`), and `libutil.so.9` was bumped to `libutil.so.10`
  between FreeBSD 14.5 and 15.x. Documented both findings in `NOTES.md`
  section 1.4a. Also caught (while fixing this) that FreeBSD 15.1-RELEASE
  had already superseded the originally-pinned 15.0-RELEASE - bumped the
  pin after confirming the sysroot file list is identical between the two
  (same major ABI version, as expected).
- `scripts/extract-release-notes.sh` - pulls just one tag's section out of
  `RELEASE_NOTES.md` (which holds the full history) for use as the GitHub
  Release body. Originally extracted the whole `## vX.Y.Z` section
  including this Details narrative, dumping all of it into real release
  bodies where actual users would see it - not what `AGENTS.md`'s release
  convention intends (merge/release descriptions are meant to be
  user-facing only). Fixed to stop at the `### Details` heading instead of
  the next `## v` heading.
- `Cargo.toml` gained `description`/`license`/`repository`/`authors` fields,
  which `cargo-deb` requires (or at least wants) to build a package at all
  (it previously had only `name`/`version`/`edition`).
- `scripts/check-target-freshness.sh` + `.woodpecker/check-target-freshness.yaml`
  - a monthly cron job that checks whether the OS versions pinned above
  (Debian trixie, Ubuntu 26.04 LTS, FreeBSD 15.1-RELEASE) have gone stale
  (trixie demoted to oldstable, a newer Ubuntu LTS or FreeBSD release
  published), so that's caught by a scheduled job rather than an actual
  tagged release suddenly failing months from now.

## v0.8.1 — Resilient scene setup: one bad operation no longer blocks the rest

### User-facing changes
- A scene with several buttons no longer stops applying entirely just
  because one `image`/`text` setup entry's file is missing or bad -
  every other button in the scene still draws and reaches the display.
  The failing button now shows the red "Error" label instead, matching
  how `text_exec`/`image_exec` failures already behaved.
- A `text` setup entry reading from an unusually large or infinite
  source (e.g. `/dev/zero`) no longer hangs the program or grows memory
  without bound - the read is capped.
- `text_exec`/`image_exec` programs producing more output than fits in
  one OS pipe buffer now actually complete instead of always being
  killed after the timeout - this was a real, previously silent bug
  affecting any moderately large `image_exec` output.

### Details
Closes three issues found while investigating why a missing image file
blocked an entire scene from applying:
- One failing setup operation no longer blocks its siblings.
  `apply_one_operation` now returns `()` instead of `Result`, catching
  every content-acquisition/processing failure internally
  (missing/unreadable file, undecodable image, unrenderable text)
  instead of propagating it via `?`. Previously the for loop in
  `apply_scene_operations`/`refresh_button` bailed on the first error,
  skipping every operation after it in that scene's setup (processed
  in ascending key order, since `serde_json`'s default `Map` has no
  `preserve_order` feature enabled) and even skipping the batch's own
  trailing flush, so operations that succeeded *before* the failure
  never reached the LCD either.
- Failed image/text draws now consistently show the red "Error" label,
  matching `text_exec`/`image_exec` failures (which already did, via
  `handle_exec_event`). A new `fail_button` helper logs and calls the
  existing `draw_error_label`. The rule is consistent throughout:
  content-acquisition/processing failures (missing file, bad decode,
  bad render) draw "Error"; device-I/O failures (the write/clear call
  itself) are logged only, since attempting to also draw an "Error"
  label would hit the same failing device call and likely just fail
  too - this applies to `Clear` (its only operation is a device write)
  and to the device-write step of `SetImage`/`Text`.
- A `text` setup entry reading from an infinite or huge source (e.g.
  `/dev/zero`) no longer hangs and grows memory without bound. A new
  `read_text_file_bounded` uses `tokio::fs` with a hard
  `MAX_TEXT_FILE_BYTES` (64 KiB) cap instead of unbounded
  `std::fs::read_to_string`; `image::open` also moved into
  `spawn_blocking` (`load_image_file`) for the same "don't block a
  tokio worker thread with sync I/O/decoding" reasoning (`Cargo.toml`
  gains tokio's `"fs"` feature for this).
- A related bug in `text_exec`/`image_exec`'s output capture was fixed
  alongside: `run_command_with_timeout` previously waited for the
  child to exit *before* draining stdout, so any program producing
  more than one OS pipe buffer's worth of output would block on its
  own `write()` (nothing reads it until later) and never exit until
  the timeout killed it - even output that would otherwise finish
  instantly always timed out. Now stdout is drained first, capped at a
  new `MAX_EXEC_OUTPUT_BYTES` (10 MiB) with a distinct "output
  exceeded" error and immediate kill on overflow instead of silently
  deadlocking into the generic timeout.
- A `Send`-related fix was needed along the way: `apply_one_operation`'s
  future is spawned by `run_device` (`main.rs`), which requires it to
  be `Send`. `crate::text::render_text`'s error type is not `Send`, and
  merely calling `drop()` on it before a sibling `.await` in a nested
  `match` was not sufficient to satisfy the compiler's liveness
  analysis. Fixed by converting every fallible result to an owned
  `String` immediately via `.map_err(|e| e.to_string())`, before any
  match/await, sidestepping the question entirely.
- Tests (+12/updated): inverted the two "fails the whole scene" tests
  to assert the error label is drawn and the batch still succeeds;
  added a zero-size-format test asserting graceful degradation
  (neither the real nor fallback render can succeed, nothing is
  staged, no crash); added a three-button test proving a sibling with
  a valid file still draws when another button's file is missing;
  added a `/dev/zero` text test asserting completion well under a
  bounded timeout; added two `run_command_with_timeout` tests (output
  between the pipe buffer size and the cap now succeeds, output past
  the cap is killed immediately with the new distinct error); added a
  test proving two exec entries in one scene do not block each other.
  Two `src/main.rs` tests updated for the new
  draws-error-label-and-continues behavior instead of "stages nothing".
- Verified: `cargo test` passes identically in debug and release (292
  tests), `cargo fmt --check` and `cargo clippy --all-targets` are
  clean.

## v0.8.0 — Multi-action lists and a top-level config version key

### User-facing changes
- Any action value (`short_press`, `long_press`, `double_click`,
  `pressed`, `released`, `turn_cw`, `turn_ccw`, and the scene `timer`)
  can now be either a single string, as before, or an array of them, to
  trigger more than one action from a single event - e.g.
  `"short_press": ["/usr/bin/notify-send hi", "@Main"]`. Every entry
  runs without waiting on the others to finish; an array may contain at
  most one scene-changing entry (`~` or `@scene`), enforced when the
  config loads. `[]` is the array form's way to spell "bound but no
  action" (matching `""` for the plain-string form). A control listed
  in `actions` with no events at all (e.g. `"1b01": {}`) is now warned
  about, though it is not an error. Every existing config keeps working
  unchanged - the plain-string form was not removed.
- The config gains an optional top-level `"version"` string, defaulting
  to `"1.0"` when absent and printed on startup
  (`Loaded config version X from /path/to/config.json`). Not currently
  interpreted; it exists so future schema changes have somewhere to
  record which shape a file was written for.

### Details
Multi-action lists (both string and array forms accepted, per the
smaller-blast-radius design: a `oneOf [string, array-of-string]` union
is exactly as rigid/validatable as a single type, and this way every
existing config, README example, and the large majority of test
fixtures keep working untouched)
- `src/actions.rs`: new `check_action_values` validates either a single
  string (unchanged, via the existing `check_action_value`) or an array
  of non-empty strings - rejecting non-string/empty elements with their
  index, and rejecting more than one scene-changing entry (`~` or
  `@scene`) per array, enforced at config-load time so the runtime
  never has to guard against two competing scene transitions in one
  list. New warning when a per-reference `actions` object has zero
  event keys at all (e.g. `"1b01": {}`) - almost certainly a mistake,
  but not an error.
- `action_for_event`'s return type simplifies from `Option<&str>` to a
  plain `Vec<&str>`: an absent binding and an explicit empty value
  (`[]` or `""`) already behaved identically to every caller (do
  nothing), so collapsing them removes a distinction nothing used
  rather than adding one. `timer_for_scene` mirrors this with
  `Option<(u64, Vec<&str>)>`.
- `main.rs`: new `run_actions` helper loops a resolved list through the
  existing single-action `run_action`, shared by `run_bound_action` and
  the timer branch of `run_device`'s select loop (the only two places
  an action value ever resolves to more than one action). The timer
  channel's item type changed from `String` to `Vec<String>` to carry
  a fired timer's whole action list through.
- Verified actions run without waiting on each other: a new test
  proves a list with a slow command (`sleep 5`) followed by a scene
  switch completes in well under 500ms via `tokio::time::timeout` - the
  slow command's own `Action::Command` handling already spawns and
  never awaits completion, and validation caps a list to at most one
  scene-changing entry, so there is never a competing synchronous
  `enter_scene` call to serialize against.

Top-level config version key
- New optional `"version"` string (default `"1.0"` when absent),
  validated in `validate()` and carried through in `LoadedConfig`. Not
  currently interpreted - just printed on startup so future schema
  changes have somewhere to record which shape a file was written for.
- `config.json.example` and the real local `config.json` both gained
  `"version": "1.0"` and were reordered to version, defaults (where
  present), scenes, devices.

Tests (+30 net): validation (array acceptance, non-string/empty
element rejection with index, multi-scene-change rejection, empty-
object warning, version accept/default/reject), updates to every
existing `tests/action_types.rs` test for the `Vec<&str>` signature
change, and the new non-blocking multi-action dispatch test in
`main.rs`.

Docs: README documents the array form (now "four forms") and the
version key; the `Test` scene's example now demonstrates one
`short_press` both playing a sound and switching scenes in a single
list (replacing what previously needed two separate buttons) - applied
consistently to `README.markdown`, `config.json.example`, and the real
local `config.json`.

Verified: `cargo build --release` is clean, and the full test suite
(301 tests) passes identically in both debug and release profiles.

## v0.7.0 — Per-button setup refresh interval

### User-facing changes
- A `setup` entry (`image`, `text`, `image_exec` or `text_exec`) can now
  set an optional `"refresh"` (seconds) to redraw itself on its own
  schedule, without re-applying the rest of the scene. A clock button no
  longer needs the whole-scene `"timer": {"1": "~"}` trick to update
  every second - see the updated example in README.markdown and
  `config.json.example`. The refresh keeps running across a scene switch
  that doesn't redefine that button, just like its content already does;
  a later scene that does redefine the button replaces both. `refresh`
  is not allowed on `clear` or `launch` (nothing to redraw there) and
  defaults to `0` (never), so every existing config keeps working
  unchanged.

### Details
Version bump
- Cargo.toml, README version badge and AGENTS.md now declare 0.7.0.

Add per-button setup refresh interval (closes the second TODO item:
"Support refreshing individual setup entries without re-applying the
whole scene")
- Schema (`src/actions.rs`, `check_button_op`): `"refresh"` is optional
  on `image`/`text`/`image_exec`/`text_exec` entries; `0` or absent means
  "apply once on scene entry, never again" (today's behavior,
  unchanged). A nonzero `refresh` on `"clear"` or `"launch"` is a config
  error.
- Data model (`SceneOp`): `SetImage`/`Text`/`TextExec`/`ImageExec` each
  gained a `refresh_seconds` field (`SceneOp` now derives `Clone`);
  `scene_operations()` reads the field with the same config-load-time-
  only validation split every other setup field already has.
- Runtime (`SceneRunner`): refresh is tied to a button's currently
  active setup entry, not to whichever scene happens to be current - so
  it survives a scene switch that doesn't redefine the button, exactly
  like action inheritance already works. `apply_scene_operations`'s per-
  operation body was refactored into a shared `apply_one_operation`,
  used by both the existing batch path and a new `refresh_button(key)`,
  so a refresh tick reuses the exact same validity checks, drawing
  logic, and generation-based exec cancellation as a normal scene
  application - just for one button instead of a whole scene, followed
  by its own flush. Two new per-runner maps track this: `active_setup`
  (the operation currently in effect per button, so a tick knows what to
  redraw) and `refresh_handles` (the pending next-tick task per button,
  aborted and replaced every time that button is explicitly
  re-applied). Scheduling mirrors the existing scene-level timer's
  one-shot-respawn style (`arm_scene_timer`/`rearm_scene_timer` in
  `main.rs`) rather than a repeating `tokio::interval`: each tick, once
  handled, reschedules the next one itself as a side effect of re-
  running `apply_one_operation`.
- `main.rs`: a new `refresh_tx`/`refresh_rx` channel is wired into
  `run_device`'s `tokio::select!` loop alongside the existing
  exec/click/timer channels.
- Tests (+22): validation (accepted on the 4 redrawable types, rejected
  on clear/launch, rejected non-numbers, absent defaults to 0);
  `scene_operations` (field threading into the built operations); four
  new `SceneRunner`-level tests using real short sleeps (matching the
  existing 1s-sleep precedent in `main.rs`'s own timer tests): no tick
  when absent, redraw-after-interval, survival across a scene switch
  that doesn't redefine the button, and cancellation on redefinition.
- Docs: README.markdown documents the new field, including the exec-
  restart caveat (a tick restarts `image_exec`/`text_exec` the same way
  reassignment does); both README.markdown's and `config.json.example`'s
  `Main` scene now use `refresh` on the clock button instead of the old
  whole-scene `"timer": {"1": "~"}` trick, demonstrating the feature's
  motivating use case directly.

## v0.6.0 — FreeBSD support via vendored async-hid/mirajazz forks

### User-facing changes
- dak now builds and runs on FreeBSD (previously Linux-only); behavior,
  config format, and Linux builds are unchanged.

### Details
Version bump
- Cargo.toml, README version badge and AGENTS.md now declare 0.6.0.

Add FreeBSD support via vendored async-hid/mirajazz forks
- Makes dak build and run on FreeBSD, where the real async-hid crate
  (pulled in via mirajazz) has no HID backend at all - with zero impact
  on every other platform. dak's Cargo.toml only references the
  vendored path dependencies from a
  `[target.'cfg(target_os = "freebsd")'.dependencies]` table; every
  other target (including Linux) keeps resolving the real, unmodified
  mirajazz/async-hid releases straight from crates.io. Building for
  Linux never resolves, downloads, or compiles anything under vendor/.
- Architecture (see vendor/README.md for full detail): vendor/async-hid-
  freebsd/ is a fork of async-hid 0.5.3 adding a hidraw(4)-based
  backend (src/backend/hidraw_bsd/), with every other platform's
  existing file untouched except one shared-code promotion (the HID
  report descriptor parser moved from Linux-private to crate-shared).
  vendor/mirajazz-freebsd/ is mirajazz 0.16.0, byte-for-byte identical
  to the crates.io release - only its Cargo.toml differs, pointing
  async-hid at the local fork. dak's own source needs only two tiny,
  cfg-gated `extern crate ... as ...;` bridges (src/lib.rs, src/main.rs,
  tests/scene_runner.rs) - Cargo requires a single dependency name to
  resolve to one source kind across all targets, so the FreeBSD path
  dependencies use different manifest keys, and a dependency key (not
  `package =`) is what Rust code imports it as. Every other line of
  dak's own logic (main.rs/actions.rs/map.rs) is unchanged.
- Real hardware investigation and fixes, all confirmed against a real
  Ajazz AKP03E (VID:PID 0300:3002) on a FreeBSD 14.5 VM:
  - uhid(4) vs hidraw(4): a first attempt targeted uhid(4) (attaches by
    default, no extra kernel config) but hit two hardware-confirmed
    bugs - its write(2) doesn't use Linux's leading-report-id-byte
    convention (silently corrupted every command/image write, with no
    error - the device just never drew anything), and its fixed-struct
    USB_GET_REPORT returned ENXIO for feature reports. Switching to
    hidraw(4) (needs hw.usb.usbhid.enable=1 and the hidraw module, both
    off by default) fixed both: write(2) matches Linux exactly, and its
    Linux-compatible HIDIOCGFEATURE ioctl successfully reads the real
    firmware version string.
  - Read-path redesign: hidraw's fd fails tokio::io::unix::AsyncFd
    registration with EINVAL on this FreeBSD (no kqueue support for
    this driver), so writes/feature reports run as blocking syscalls on
    spawn_blocking threads (fine, they always complete on their own).
    Reads needed a different design: dak's tokio::select! input loop
    routinely abandons a pending read whenever any other branch (a
    timer, a click confirmation) resolves first - free on Linux
    (AsyncFd), but confirmed via procstat -t to leak a permanently-
    stuck thread per abandoned read here (60+ within seconds with a
    1-second scene timer) and hang the whole process on Ctrl-C (tokio's
    runtime teardown waits for outstanding blocking tasks). Fixed with
    one dedicated, plain std::thread per opened-for-reading handle (not
    tracked by tokio's blocking pool), started lazily on first actual
    read - eager start also caused a separate EBUSY-on-reopen bug via a
    captured fd clone that never let an unused handle's fd close.
  - Verified via procstat -t (60+ stuck threads before the fix, exactly
    one after) and 5 repeated run/Ctrl-C cycles, all clean; verified
    end-to-end against real hardware: enumeration, connect handshake
    with the firmware feature report, image writes (all 6 screened
    buttons showed correct colors, visually confirmed), and
    button/encoder input reads (correct framing and codes).
- Test suite portability fixes: several tests hardcoded Linux-only
  assumptions harmless there (merged /bin+/usr/bin, /proc always
  mounted) but broken on FreeBSD - /bin/true, /bin/false,
  /usr/bin/sleep switched to bare PATH-resolved names; /proc/<pid>
  existence checks replaced with a portable `kill -0` helper; a
  /proc/<pid>/stat parse replaced with portable `ps -o pgid=`.
- Documentation: README.markdown gained a FreeBSD device-install
  subsection (hidraw/sysctl/devfs.rules one-time setup) and a TODO
  section (CI should check for newer vendored mirajazz/async-hid
  releases); AGENTS.md's Layout section now mentions vendor/;
  vendor/README.md documents the full architecture and investigation
  for future maintainers.

271 tests pass on both Linux and FreeBSD, stable across repeated runs;
clippy and rustfmt clean on both.

## v0.5.1 — dead non-unix fallback removal

### User-facing changes
- None; internal cleanup only (removed dead code paths for platforms
  dak doesn't support).

### Details
Version bump
- Cargo.toml, README version badge and AGENTS.md now declare 0.5.1.

Remove dead non-unix fallbacks from is_executable and spawn_detached
- The project's only supported platform family is unix (Linux and
  FreeBSD, per AGENTS.md); the #[cfg(not(unix))] stubs in
  is_executable (treated any existing file as executable) and
  spawn_detached (logged an error and never ran the command) were only
  ever reachable on an unsupported OS. Made the real unix
  implementations unconditional and dropped the now-unneeded
  #[cfg(unix)] on the CommandExt import.
- Also removed a stray doc comment above spawn_detached that actually
  described a different (command-line parsing) function, left over
  from an earlier edit.
- Investigated but left alone: four unreachable!() calls in actions.rs
  are provably unreachable given exhaustive prior matches/filters, not
  removable dead branches; map.rs's device_path wildcard arm is
  required by the compiler because the upstream async_hid::DeviceId
  enum is #[non_exhaustive], even though it can't currently be reached
  at runtime. No unused pub items, fields or variants were found.
- Verified this doesn't affect FreeBSD support: dak already fails to
  build for x86_64-unknown-freebsd before and after this change, due
  to async-hid 0.5.3 (pulled in via mirajazz) having no FreeBSD HID
  backend at all - a pre-existing dependency gap unrelated to this
  cleanup, flagged for follow-up but not fixed here.

271 tests pass; clippy and rustfmt clean.

## v0.5.0 — encoder turn/push events, testable dispatch layer, coverage fixes

### User-facing changes
- Encoders (knobs) now support `turn_cw`/`turn_ccw` actions, and
  pushing the knob itself acts like a button press, supporting the
  same pressed/released/short/long/double-click events.
- No other user-visible change; the rest of this release is internal
  testability and coverage work.

### Details
Version bump
- Cargo.toml, README version badge and AGENTS.md now declare 0.5.0.

Encoder turn and push events
- Encoders now bind turn_cw / turn_ccw actions per rotation notch, and the
  knob itself acts as a button: pushing it addresses the same pressed /
  released / short_press / long_press / double_click events as a keypad
  button, detected by the shared ClickDetector.
- map.rs: EncoderMapping gains press/release push codes, defaulting to 0
  via serde so configs written before knob capture still load and their
  pushes stay inert; new TwistDirection and ControlEvent enums;
  Mapping::control_event resolves a raw code to a button edge, encoder
  push or encoder turn (buttons win collisions; pushes are only
  recognized once push codes were captured, keeping a raw code-0
  "nothing pressed" report inert); the --map wizard Step 5 now prompts
  the user to push each knob and captures its press/release codes;
  mapping_json emits them.
- main.rs: the input loop routes every report through control_event
  instead of button_number, with per-kind bounds checks; new
  run_pressable_edge helper feeds button and encoder-push edges through
  the shared logic (down-state tracking via HashSet<Reference> replaces
  the button Vec, edge actions and the complex-press detector); pending
  short-press confirmations and the click channel are now keyed by
  Reference, so encoder pushes participate in double-click detection
  exactly like buttons; encoder turns dispatch run_bound_action with
  turn_cw / turn_ccw.
- Tests: unit tests for control_event (button edges, encoder
  turns/pushes, unmapped codes, no-push back-compat); tests/devices.rs
  covers push codes loading and older-format defaulting to 0;
  tests/action_types.rs covers turn_cw / turn_ccw and knob-push actions
  resolving on encoder references.
- Docs: README covers encoder actions and the setup restriction for
  encoders; config.json.example gains encoder push codes and a 1e01
  action block.

Testable dispatch layer, a racy test fix, and coverage gap closure
- run_action, run_bound_action and run_pressable_edge are now generic
  over actions::ButtonDevice instead of hardcoded to mirajazz::Device, so
  the scene-dispatch logic (scene switching, press/release/click
  routing, timer re-arming) can run against a mock device instead of
  requiring physical hardware.
- New test infrastructure in main.rs: a MockButtonDevice recording
  set/clear/flush calls, an EdgeState + press_edge helper mirroring
  run_device's loop state, and scene/binding fixtures for the five press
  events.
- New/expanded unit tests: scene timers (arm/rearm), run_action's stay
  and switch-scene paths including their previously untested failure
  branches, a spawned command's completion now actually runs to exercise
  both its success and failure log branches, run_bound_action
  (bound/unbound refs, encoder turn events), and run_pressable_edge
  (short press, encoder push, duplicate/unmatched edges, long press,
  double-click cancellation).
- map.rs: mapping_json_uses_compact_one_line_entries now covers two
  encoders, exercising the comma-joining branch between multiple encoder
  entries.
- tests/scene_runner.rs: fixed a race where two tests wrote their
  subprocess's pid to the same hardcoded path
  (/tmp/dak_runner_pid_<process id>); since cargo runs a test binary's
  tests concurrently on threads sharing one pid, they intermittently
  read each other's pid and failed their liveness assertions (~1 in 5-10
  runs under cargo llvm-cov) - both now use a per-test-unique path. Also
  added text_op_unrenderable_text_fails_scene and
  text_exec_unrenderable_output_is_logged_and_skipped, covering render
  failures other than a missing file.
- Coverage (via cargo llvm-cov): main.rs region coverage 70.72% ->
  75.15%, map.rs 64.12% -> 64.24%; other modules were already 96-100%.
  Remaining gaps are main()/run_device() and the --map wizard's I/O
  helpers, which need physical hardware and/or an interactive TTY (the
  known, documented gap in AGENTS.md).

271 tests pass, verified stable across repeated runs after the race
fix; clippy and rustfmt clean.

## v0.4.0 — released actions, complex press events, raw-code resolution, --map compact output

### User-facing changes
- Buttons can now bind a `released` action (previously only press was
  actionable).
- New `short_press` / `long_press` / `double_click` bindings, with
  configurable timing via a new `defaults` section - recommended over
  raw `pressed`/`released` for most configs.
- Fixed: buttons without a display could be missed entirely due to
  incorrect raw-code-to-button-number mapping; all buttons now work
  correctly.
- `dak --map` output is now compact (one line per button/encoder),
  ready to paste into a config.

### Details
Released button actions
- action_for_key generalized to action_for_event: the release edge now runs
  the button's "released" binding through a new run_bound_action helper,
  with pressed/released/lookup tests converted and three new tests added.

Complex press events and config defaults
- New src/press.rs detects short_press, long_press and double_click per
  button: a press held past short_press_duration is a long press; a second
  press within double_click_gap of the previous release is a double click
  (firing on that release no matter how long it is held); everything else
  is a short press, confirmed only once the gap passes without a second
  press. Built-in knobs: short_press_duration 300 ms, double_click_gap 300
  ms. Optional top-level "defaults" section tunes both; absent keys fall
  back to the built-ins and unknown/zero/non-numeric values are errors.
- main.rs feeds the detector, fires long/double inline on release, and
  schedules a cancellable short-press confirmation via a click channel
  (double-click cancellation via flag + task abort); -d device logs each
  detection. 16 new unit/validation tests.

Raw-code resolution and config polish
- Buttons without a display report raw codes far above their number
  (37/48/49), so reading data[9] as the button number dropped all their
  events; Mapping::button_number now resolves every report through the
  captured press/release codes and buttons_down indexes by number - 1.
- dak --map prints the compact example-config form (one line per button
  and encoder) so capture output drops straight into a config file.
- short_press_duration default restored to 300 ms; README/config examples
  move ordinary actions to short_press, reorder action keys, and document
  short/long/double press as the recommended bindings over the low-level
  pressed/released edge events; example config takes the real captured
  device codes.

242 tests pass; clippy and rustfmt clean.

## v0.3 — multi-device config, --map wizard, config comments, first release

### User-facing changes
- First tagged release.
- New `dak --map` interactive wizard generates device definitions
  instead of hand-writing them.
- Config can now drive multiple physical devices at once from one
  shared set of scenes (previously a single hard-wired device).
- Config files can contain `//` and `/* */` comments.
- Verbose `-d` device logging now shows full device identity (vendor/
  product ids, usage page/usage, interface).
- Assigning an image to an encoder, or an image to a screenless
  button, is now rejected/skipped instead of silently misbehaving.

### Details
This merged the whole v0.3 development line into a single release
point on top of the v0.2 baseline. Summary of everything that changed:

Device identity and logging
- Verbose -d mode now prints the full identity of every discovered device
  (vendor/product ids, usage page/usage, interface), not just names.
- AGENTS.md documents the project conventions: version-bump workflow,
  per-function/per-test doc comments, and merge-description summaries.

Interactive mapping wizard (dak --map)
- New binary mode that walks the user through picking a USB device and
  capturing each button (and optionally encoder) with its press/release
  state values, then prints a ready-to-paste device definition as JSON.

Multi-device support
- New baseplane module: Reference/Baseplane address model (device N,
  button B, encoder E) that scene configs use; validation now reports
  precise per-entry errors referencing it.
- Config restructured to top-level "scenes" and "devices" sections: the
  scenes dictionary is shared across every physical device, and each
  logical device id (1-9) maps to a definition (keys/encoders counts,
  button press/release values, screens, draw ids) obtained via --map.
- The runtime matches config definitions against discovered HID devices
  and drives every present device concurrently: on_start is applied on
  each, its own buttons/timers run the shared scenes, and each has its
  own spawn executor, event stream and SceneRunner. Absent devices and
  unmatched discovered devices are reported with warnings. This replaces
  the previous single hard-wired device.
- Integration tests migrated/extended around the new model with shared
  helpers in tests/common; devices tests added.

Config comments
- Config loader strips // and /* */ comments (outside strings, positions
  preserved) so config.json can carry notes.

Test coverage
- Coverage audited with cargo llvm-cov and closed: validation for
  non-object setup, backslash parsing in command-line splitting, failed
  spawn_detached start, log info/debug output, and device write-failure
  branches in the scene runner.

Screen/encoder edge cases (drawing safety)
- Assigning an image to an encoder is now a config error (text/image/
  image_exec/text_exec on an "e" reference) and the program refuses to
  start; other encoder entries stay valid and are skipped at runtime.
- Image ops targeting screenless buttons (screen: false) now warn and are
  skipped by the SceneRunner before any file read or USB transfer.

Version
- Bumped to v0.3.0 (was 0.3.0-dev) in Cargo.toml, README and AGENTS.md,
  tagging this merge as the v0.3 release.
