#!/usr/bin/env python3
"""Keep one GitHub issue in step with `cargo deny check advisories`.

Run by `.github/workflows/advisories.yml` (the weekly dependency security
check on the GitHub mirror) after `cargo deny --format json check advisories`
has written its report. The report is one JSON object per line; every
`diagnostic` of severity `error` is a finding (a security advisory, an
unsound or unmaintained crate not listed in `deny.toml`'s `ignore`, or a
yanked crate: exactly what makes the release pipeline's
`cargo deny check advisories` fail).

The issue text is built only from each finding's kind, advisory ID, title,
crate, version and suggested fix, each checked against a strict pattern or
escaped. Nothing else from the report or the CI environment (log lines,
paths, URLs, `CI_*`/`GITHUB_*` values) is ever written, because the issue is
public.

There is at most one open issue, labelled `cargo-deny`:
  - findings and no open issue: the label is created if needed and the
    issue opened;
  - findings that differ from those the issue lists (told by a hidden
    fingerprint in its body): a comment lists the new findings and the body
    is replaced;
  - the same findings: nothing is done, so a weekly run does not repeat
    itself;
  - no findings: an open issue gets a comment and is closed.

A report that cannot be trusted (no summary line, a failing cargo-deny with
no findings, e.g. when the advisory database could not be fetched, or counts
that disagree) is an error, and the issue is left untouched: a broken run
must never close it.

GitHub is reached through the `gh` CLI (`GH_TOKEN` and `GH_REPO` in the
environment), using only options of the version Debian trixie ships (2.46).

Usage:
    advisory-issue.py --deny-exit "$status" report.json
    advisory-issue.py --deny-exit 1 --dry-run report.json   # print, no gh
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys

LABEL = "cargo-deny"
TITLE = "Dependency security check: cargo deny check advisories fails on master"
MARKER = "<!-- cargo-deny-findings: "

ADVISORY_ID = re.compile(r"[A-Z]+-\d{4}-\d{4,}")
CRATE = re.compile(r"[A-Za-z0-9_-]{1,64}")
VERSION = re.compile(r"[0-9A-Za-z.+-]{1,64}")
KIND = re.compile(r"[a-z-]{1,32}")
FIX = re.compile(r"[0-9A-Za-z.,<>=^~* -]{1,200}")


def checked(value, pattern, fallback="?"):
    """Returns `value` if it fully matches `pattern`, else `fallback`."""
    if isinstance(value, str) and pattern.fullmatch(value):
        return value
    return fallback


def escape_text(text, limit=150):
    """Makes free text (an advisory title) safe for one Markdown table cell.

    Whitespace is collapsed, characters outside printable ASCII and Latin
    letters are dropped, every ASCII punctuation character is backslash
    escaped (so no link, HTML, mention or table break can be formed), and
    the text is cut at `limit` characters.
    """
    if not isinstance(text, str):
        return "?"
    text = " ".join(text.split())
    text = "".join(c for c in text if c.isprintable() and (c.isascii() or c.isalpha()))
    text = text[:limit]
    return "".join("\\" + c if c.isascii() and not c.isalnum() and c != " " else c for c in text)


def finding_from(fields):
    """Turns one error diagnostic's `fields` into a finding dict.

    The crate and version come from the first dependency graph entry; the
    fix from the `Solution:` note (without its `(try ...)` hint), or a fixed
    text for a yanked crate, or "none known".
    """
    kind = checked(fields.get("code"), KIND, "error")
    graphs = fields.get("graphs") or [{}]
    krate = (graphs[0] or {}).get("Krate") or {}
    advisory = fields.get("advisory") or {}
    fix = "none known"
    for note in fields.get("notes") or []:
        if isinstance(note, str) and note.startswith("Solution: "):
            text = re.sub(r"\s*\(try .*\)$", "", note[len("Solution: "):])
            fix = checked(text, FIX, "see the advisory")
    if kind == "yanked":
        fix = "update to a version that is not yanked"
    return {
        "kind": kind,
        "id": checked(advisory.get("id"), ADVISORY_ID, ""),
        "title": escape_text(advisory.get("title") or ""),
        "crate": checked(krate.get("name"), CRATE),
        "version": checked(krate.get("version"), VERSION),
        "fix": fix,
    }


def parse_report(text, deny_exit):
    """Returns the sorted findings of a cargo-deny JSON report.

    Raises SystemExit when the report cannot be trusted: no summary line,
    a summary error count that differs from the findings, findings with a
    passing exit status, or a failing exit status with no findings.
    """
    findings = []
    errors = None
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict):
            continue
        fields = entry.get("fields") or {}
        if entry.get("type") == "summary":
            errors = ((fields.get("advisories") or {}).get("errors"))
        elif entry.get("type") == "diagnostic" and fields.get("severity") == "error":
            findings.append(finding_from(fields))
    if errors is None:
        raise SystemExit("error: the cargo-deny report has no summary; issue left untouched")
    if errors != len(findings):
        raise SystemExit(
            f"error: the summary counts {errors} errors but {len(findings)} were read; "
            "issue left untouched"
        )
    if deny_exit != 0 and not findings:
        raise SystemExit("error: cargo deny failed without findings; issue left untouched")
    if deny_exit == 0 and findings:
        raise SystemExit("error: cargo deny passed with findings; issue left untouched")
    unique = {json.dumps(f, sort_keys=True): f for f in findings}
    order = ("crate", "version", "kind", "id", "title", "fix")
    return sorted(unique.values(), key=lambda f: tuple(sort_key(f[k]) for k in order))


def sort_key(text):
    """Orders text with its numbers compared as numbers (1.6.0 < 1.13.0)."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part)
            for part in re.split(r"(\d+)", text)]


def fingerprint(findings):
    """A short stable hash of the findings, stored hidden in the issue body."""
    data = json.dumps(findings, sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()[:16]


def table(findings):
    """The findings as a Markdown table."""
    rows = ["| Kind | Advisory | Title | Crate | Version | Fix |", "|---|---|---|---|---|---|"]
    for f in findings:
        advisory = f"[{f['id']}](https://rustsec.org/advisories/{f['id']})" if f["id"] else "-"
        rows.append(
            f"| {f['kind']} | {advisory} | {f['title'] or '-'} | `{f['crate']}` "
            f"| `{f['version']}` | `{f['fix']}` |"
        )
    return "\n".join(rows)


def issue_body(findings):
    """The full issue body: explanation, table and hidden fingerprint."""
    return (
        "The weekly dependency security check (`cargo deny check advisories`, "
        "the same check the release pipeline runs before building) fails on "
        "`master`, so the next release tag would fail until this is fixed.\n\n"
        f"{table(findings)}\n\n"
        "Fix with a targeted `cargo update -p <crate>` rather than a blanket "
        "`cargo update`. This issue is updated when the findings change and "
        "closed by the first run that passes.\n\n"
        f"{MARKER}{fingerprint(findings)} -->\n"
    )


def stored_fingerprint(body):
    """The fingerprint hidden in an issue body, or None."""
    match = re.search(re.escape(MARKER) + r"([0-9a-f]+) -->", body or "")
    return match.group(1) if match else None


def decide(findings, issue):
    """Chooses what to do given the findings and the open issue (or None).

    Returns `("open", body)`, `("update", number, body, comment)`,
    `("close", number, comment)` or `("none",)`.
    """
    if findings:
        body = issue_body(findings)
        if issue is None:
            return ("open", body)
        if stored_fingerprint(issue.get("body")) == fingerprint(findings):
            return ("none",)
        comment = f"The findings changed:\n\n{table(findings)}\n"
        return ("update", issue["number"], body, comment)
    if issue is not None:
        comment = "`cargo deny check advisories` passes on `master` again; closing.\n"
        return ("close", issue["number"], comment)
    return ("none",)


def gh(args, stdin=None):
    """Runs `gh` with `args` (and `stdin`), returning its output; fails loudly."""
    result = subprocess.run(
        ["gh", *args], input=stdin, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise SystemExit(f"error: gh {args[0]} {args[1]} failed: {result.stderr.strip()}")
    return result.stdout


def open_issue():
    """The oldest open issue labelled `cargo-deny`, or None."""
    out = gh(["issue", "list", "--label", LABEL, "--state", "open",
              "--json", "number,body", "--limit", "20"])
    issues = json.loads(out or "[]")
    return min(issues, key=lambda i: i["number"]) if issues else None


def apply(action):
    """Carries out a `decide` action through `gh`."""
    if action[0] == "open":
        gh(["label", "create", LABEL, "--color", "B60205", "--force",
            "--description", "Found by the weekly cargo deny advisories check"])
        gh(["issue", "create", "--title", TITLE, "--label", LABEL, "--body-file", "-"],
           action[1])
    elif action[0] == "update":
        number = str(action[1])
        gh(["issue", "comment", number, "--body-file", "-"], action[3])
        gh(["issue", "edit", number, "--body-file", "-"], action[2])
    elif action[0] == "close":
        number = str(action[1])
        gh(["issue", "comment", number, "--body-file", "-"], action[2])
        gh(["issue", "close", number])


def main(argv):
    """Parses the report, finds the open issue and applies the decision."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("report", help="cargo deny --format json output (its stderr)")
    parser.add_argument("--deny-exit", type=int, required=True,
                        help="the exit status of cargo deny")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the findings and body; do not call gh")
    args = parser.parse_args(argv)
    with open(args.report, encoding="utf-8", errors="replace") as report:
        findings = parse_report(report.read(), args.deny_exit)
    if args.dry_run:
        print(issue_body(findings) if findings else "no findings")
        return 0
    action = decide(findings, open_issue())
    apply(action)
    print(f"cargo-deny issue: {action[0]} ({len(findings)} findings)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
