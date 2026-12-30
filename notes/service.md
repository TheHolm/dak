# Running as a service (systemd, autostart, hooks)

Decisions behind the systemd user unit, XDG autostart and the udev/devd rescan hooks, including why there is no rc.d script.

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
