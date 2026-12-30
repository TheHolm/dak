//! Tests for log timestamps in specific time zones. They change the process-wide `TZ`
//! variable, so they live in their own test binary and run as a single test: no other
//! thread can be reading the environment while it is modified.

use dak::log::{format_timestamp, timestamp};

/// 2001-09-09T01:46:40Z, a round number of seconds since the epoch.
const BILLION: i64 = 1_000_000_000;

/// Sets `TZ` to the POSIX zone `zone` and makes libc notice.
fn use_zone(zone: &str) {
    std::env::set_var("TZ", zone);
    // SAFETY: tzset(3) takes no arguments and only rereads TZ.
    unsafe { libc::tzset() };
}

/// `format_timestamp` renders the same instant in UTC, a positive whole-hour zone, a
/// negative half-hour zone and a positive half-hour zone, and `timestamp()` has the
/// shape of the current time.
#[test]
fn timestamps_follow_the_time_zone() {
    let saved = std::env::var_os("TZ");

    use_zone("UTC0");
    assert_eq!(
        format_timestamp(BILLION, 123),
        "2001-09-09T01:46:40.123+00:00"
    );
    // POSIX TZ offsets are written west-positive: "AEST-10" is UTC+10.
    use_zone("AEST-10");
    assert_eq!(
        format_timestamp(BILLION, 0),
        "2001-09-09T11:46:40.000+10:00"
    );
    use_zone("NST3:30");
    assert_eq!(
        format_timestamp(BILLION, 999),
        "2001-09-08T22:16:40.999-03:30"
    );
    use_zone("IST-5:30");
    assert_eq!(
        format_timestamp(BILLION, 1),
        "2001-09-09T07:16:40.001+05:30"
    );
    // Before 1970 still converts.
    use_zone("UTC0");
    assert_eq!(format_timestamp(-1, 0), "1969-12-31T23:59:59.000+00:00");

    // The live clock, in UTC here, has the same shape.
    let now = timestamp();
    assert_eq!(now.len(), 29, "{now}");
    assert!(now.ends_with("+00:00"), "{now}");
    assert!(now.starts_with("20"), "{now}");

    match saved {
        Some(zone) => std::env::set_var("TZ", zone),
        None => std::env::remove_var("TZ"),
    }
    // SAFETY: as in `use_zone`.
    unsafe { libc::tzset() };
}
