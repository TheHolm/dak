# Device lock files shared between users

How `src/lock.rs` stops two `dak`s driving one keypad, and the kernel and filesystem behaviour it had to work around.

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
