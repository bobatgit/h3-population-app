#!/usr/bin/env python3
"""Issue tracking CLI for the H3 Population Explorer.

Every unit of work starts as a GitHub issue. This tool is the single entry point
for creating, inspecting and closing those issues so the Product Owner and AI
agents follow one protocol.

Kinds:
    bug      Something does not work at all, or breaks when being used.
    defect   Works, but not as intended by the needs, spec or criteria.
    feature  Something that does not exist yet. Grilling required before work.

Authentication:
    Set GITHUB_TOKEN (or GH_TOKEN) to a token with ``repo`` scope, or place it in a
    gitignored ``.env`` file as ``GITHUB_TOKEN=...``. The token is never committed
    and is never printed by this tool.

Examples:
    python tools/issues.py labels sync
    python tools/issues.py create --kind bug --title "R6 map stays blank" \\
        --severity S2 --area frontend --body-file bug.md
    python tools/issues.py list --kind bug
    python tools/issues.py grill 15 --body-file decisions.md
    python tools/issues.py close 15 --comment "Fixed in 3f9a2c1"
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API_ROOT = "https://api.github.com"
DEFAULT_REPO = "bobatgit/h3-population-app"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
LABELS_FILE = PROJECT_ROOT / ".github" / "labels.json"
ENV_FILE = PROJECT_ROOT / ".env"

KINDS = {
    "bug": {"label": "kind:bug", "prefix": "[BUG]"},
    "defect": {"label": "kind:defect", "prefix": "[DEFECT]"},
    "feature": {"label": "kind:feature", "prefix": "[FEATURE]"},
}
AREAS = ("backend", "frontend", "data", "design", "deploy", "docs")
SEVERITIES = ("S1", "S2", "S3", "S4")
GRILL_LABEL = "needs-grilling"
KIND_ORDER = {"bug": 0, "defect": 1, "feature": 2}

SECTION_RE = re.compile(r"^### (?P<name>.+?)\s*$", re.MULTILINE)
SEVERITY_RE = re.compile(r"\bS([1-4])\b")


# ---------------------------------------------------------------------------
# Plumbing
# ---------------------------------------------------------------------------

def configure_stdout():
    """Force UTF-8 so em dashes and non-ASCII titles do not crash cp1252 consoles."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass


def fail(message):
    """Print an error and exit non-zero."""
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def load_env_file():
    """Load KEY=VALUE pairs from a gitignored .env file without overriding real env vars."""
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def get_token(required=True):
    """Return the GitHub token from the environment, never from a file."""
    for name in ("GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(name)
        if value and value.strip():
            return value.strip()
    if required:
        fail("no token found. Set GITHUB_TOKEN to a token with 'repo' scope.")
    return None


def detect_repo(explicit):
    """Resolve owner/name from the flag, then the git remote, then the default."""
    if explicit:
        return explicit.strip()
    try:
        result = subprocess.run(
            ["git", "-C", str(PROJECT_ROOT), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            match = re.search(
                r"github\.com[:/](?P<owner>[\w.-]+)/(?P<repo>[\w.-]+?)(?:\.git)?$",
                result.stdout.strip(),
            )
            if match:
                return f"{match['owner']}/{match['repo']}"
    except (OSError, subprocess.SubprocessError):
        pass
    return DEFAULT_REPO


def api(method, path, token, payload=None):
    """Call the GitHub REST API and return decoded JSON."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(f"{API_ROOT}{path}", data=data, method=method)
    request.add_header("Accept", "application/vnd.github+json")
    request.add_header("X-GitHub-Api-Version", "2022-11-28")
    request.add_header("User-Agent", "h3-population-issue-cli")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        request.add_header("Content-Type", "application/json")

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        try:
            message = json.loads(detail).get("message", detail)
        except json.JSONDecodeError:
            message = detail
        hints = {
            401: " Check that GITHUB_TOKEN is valid and not expired.",
            403: " The token may lack 'repo' scope, or the rate limit was hit.",
            404: " Repo not found, or the token cannot see it.",
            422: " GitHub rejected the payload - check the field values.",
        }
        fail(f"{method} {path} -> {exc.code}: {message}.{hints.get(exc.code, '')}")
    except urllib.error.URLError as exc:
        fail(f"cannot reach api.github.com: {exc.reason}")


def paginate(path, token):
    """Yield every item across pages of 100."""
    page = 1
    while True:
        separator = "&" if "?" in path else "?"
        batch = api("GET", f"{path}{separator}per_page=100&page={page}", token)
        if not batch:
            return
        yield from batch
        if len(batch) < 100:
            return
        page += 1


def read_body(args):
    """Read an issue or comment body from --body-file or --body."""
    if getattr(args, "body_file", None):
        path = Path(args.body_file)
        if not path.exists():
            fail(f"body file not found: {path}")
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            fail(f"body file is empty: {path}")
        return text
    if getattr(args, "body", None):
        text = args.body.strip()
        if not text:
            fail("--body is empty.")
        return text
    fail("provide --body-file or --body.")


def parse_sections(body):
    """Split an Issue Form body into {lowercased heading: text}."""
    if not body:
        return {}
    matches = list(SECTION_RE.finditer(body))
    sections = {}
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        sections[match.group("name").strip().lower()] = body[start:end].strip()
    return sections


def severity_from(sections):
    """Extract S1-S4 from the form's Severity field."""
    match = SEVERITY_RE.search(sections.get("severity", ""))
    return f"S{match.group(1)}" if match else None


def area_from(sections):
    """Extract the area from the form's Area or Likely area field."""
    for key in ("area", "likely area"):
        value = sections.get(key, "").strip().lower()
        if value in AREAS:
            return value
    return None


def kind_from_title(title):
    """Infer the kind from the title prefix the forms apply."""
    upper = title.upper()
    for kind, meta in KINDS.items():
        if upper.startswith(meta["prefix"]):
            return kind
    return None


def label_names(issue):
    """Return the set of label names on an issue."""
    return {label["name"] for label in issue.get("labels", [])}


def severity_of(issue):
    """Return the S-label of an issue, or None."""
    for name in label_names(issue):
        if name.startswith("sev:"):
            return name.split(":", 1)[1]
    return None


def area_of(issue):
    """Return the area of an issue, or None."""
    for name in label_names(issue):
        if name.startswith("area:"):
            return name.split(":", 1)[1]
    return None


def today():
    """Return the local date as YYYY-MM-DD."""
    return datetime.datetime.now().astimezone().date().isoformat()


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_whoami(args, repo, token):
    """Verify the token, the repository and its permissions."""
    user = api("GET", "/user", token)
    repository = api("GET", f"/repos/{repo}", token)
    permissions = repository.get("permissions", {})
    print(f"user:   {user['login']}")
    print(f"repo:   {repository['full_name']} (private={repository['private']})")
    print(f"push:   {permissions.get('push', False)}")
    print("token can read this repo. Run 'labels sync' to confirm write access.")


def cmd_create(args, repo, token):
    """Open a new issue with the labels its kind requires."""
    meta = KINDS[args.kind]
    title = args.title.strip()
    if not title.upper().startswith(meta["prefix"]):
        title = f"{meta['prefix']} {title}"

    labels = [meta["label"]]
    if args.kind == "feature":
        labels.append(GRILL_LABEL)
    if args.severity:
        if args.severity not in SEVERITIES:
            fail(f"severity must be one of {', '.join(SEVERITIES)}")
        labels.append(f"sev:{args.severity}")
    if args.area:
        if args.area not in AREAS:
            fail(f"area must be one of {', '.join(AREAS)}")
        labels.append(f"area:{args.area}")
    labels.extend(args.label)

    payload = {"title": title, "body": read_body(args), "labels": labels}

    if args.dry_run:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    issue = api("POST", f"/repos/{repo}/issues", token, payload)
    print(f"created #{issue['number']} [{args.kind}] {issue['title']}")
    print(issue["html_url"])


def cmd_list(args, repo, token):
    """List issues, filtered and ordered by kind then severity."""
    if args.state not in ("open", "closed", "all"):
        fail("--state must be open, closed or all")

    kind_label = KINDS[args.kind]["label"] if args.kind else ""
    combined = ",".join(filter(None, [kind_label, args.label]))
    path = f"/repos/{repo}/issues?state={args.state}"
    if combined:
        path += f"&labels={urllib.parse.quote(combined, safe='')}"

    issues = [issue for issue in paginate(path, token) if "pull_request" not in issue]

    def sort_key(issue):
        kind = kind_from_title(issue["title"])
        return (
            KIND_ORDER.get(kind, 9),
            severity_of(issue) or "S9",
            issue["number"],
        )

    issues.sort(key=sort_key)
    issues = issues[: args.limit]

    if args.json:
        print(json.dumps(issues, indent=2, ensure_ascii=False))
        return

    if not issues:
        print("no matching issues.")
        return

    print(f"{'#':<6}{'KIND':<9}{'SEV':<6}{'AREA':<11}{'TITLE'}")
    for issue in issues:
        kind = kind_from_title(issue["title"]) or "-"
        marker = " *grill" if GRILL_LABEL in label_names(issue) else ""
        print(
            f"{'#' + str(issue['number']):<6}"
            f"{kind:<9}"
            f"{(severity_of(issue) or '-'):<6}"
            f"{(area_of(issue) or '-'):<11}"
            f"{issue['title']}{marker}"
        )


def cmd_show(args, repo, token):
    """Print one issue with its comments."""
    issue = api("GET", f"/repos/{repo}/issues/{args.number}", token)
    labels = ", ".join(sorted(label_names(issue))) or "(none)"
    print(f"#{issue['number']}  {issue['title']}")
    print(f"state:  {issue['state']}")
    print(f"labels: {labels}")
    print(f"url:    {issue['html_url']}")
    print("-" * 72)
    print(issue.get("body") or "(empty body)")

    comments = list(paginate(f"/repos/{repo}/issues/{args.number}/comments", token))
    for comment in comments:
        print("-" * 72)
        print(f"@{comment['user']['login']}  {comment['created_at']}")
        print(comment["body"])


def cmd_comment(args, repo, token):
    """Add a comment to an issue."""
    body = read_body(args)
    if args.dry_run:
        print(f"would comment on #{args.number}:\n\n{body}")
        return
    comment = api("POST", f"/repos/{repo}/issues/{args.number}/comments", token, {"body": body})
    print(f"commented on #{args.number}: {comment['html_url']}")


def cmd_close(args, repo, token):
    """Close an issue, optionally with a closing comment."""
    payload = {"state": "closed", "state_reason": args.reason}
    if args.dry_run:
        print(f"would close #{args.number} as {args.reason}")
        return
    if args.body or args.body_file:
        api("POST", f"/repos/{repo}/issues/{args.number}/comments", token, {"body": read_body(args)})
    issue = api("PATCH", f"/repos/{repo}/issues/{args.number}", token, payload)
    print(f"closed #{issue['number']} as {args.reason}")


def cmd_label(args, repo, token):
    """Add or remove labels on an issue."""
    if not args.add and not args.remove:
        fail("provide --add and/or --remove")
    if args.add:
        api("POST", f"/repos/{repo}/issues/{args.number}/labels", token, {"labels": args.add})
        print(f"#{args.number}: added {', '.join(args.add)}")
    for name in args.remove:
        path = f"/repos/{repo}/issues/{args.number}/labels/{urllib.parse.quote(name, safe='')}"
        api("DELETE", path, token)
        print(f"#{args.number}: removed {name}")


def cmd_grill(args, repo, token):
    """Record the grilling decisions and release the needs-grilling gate."""
    body = read_body(args)
    issue = api("GET", f"/repos/{repo}/issues/{args.number}", token)
    if GRILL_LABEL not in label_names(issue):
        fail(f"#{args.number} does not carry '{GRILL_LABEL}' - nothing to release.")

    record = (
        f"## Grilling record - {today()}\n\n"
        "Agreed by: Product Owner and AI Lead Developer.\n\n"
        f"{body}"
    )
    if args.dry_run:
        print(f"would post to #{args.number} and remove '{GRILL_LABEL}':\n\n{record}")
        return

    api("POST", f"/repos/{repo}/issues/{args.number}/comments", token, {"body": record})
    path = f"/repos/{repo}/issues/{args.number}/labels/{urllib.parse.quote(GRILL_LABEL, safe='')}"
    api("DELETE", path, token)
    print(f"#{args.number}: grilling record posted, '{GRILL_LABEL}' removed.")


def cmd_triage(args, repo, token):
    """Apply sev/area/kind labels by reading each issue form body."""
    changed = 0
    for issue in paginate(f"/repos/{repo}/issues?state=open", token):
        if "pull_request" in issue:
            continue
        sections = parse_sections(issue.get("body") or "")
        wanted = set()
        severity = severity_from(sections)
        if severity:
            wanted.add(f"sev:{severity}")
        area = area_from(sections)
        if area:
            wanted.add(f"area:{area}")
        kind = kind_from_title(issue["title"])
        if kind:
            wanted.add(KINDS[kind]["label"])

        missing = sorted(wanted - label_names(issue))
        if not missing:
            continue
        changed += 1
        print(f"#{issue['number']}: add {', '.join(missing)}")
        if not args.dry_run:
            api("POST", f"/repos/{repo}/issues/{issue['number']}/labels", token, {"labels": missing})

    if not changed:
        print("every open issue already carries the labels its form declares.")


def cmd_labels_show(args, repo, token):
    """Print the local label taxonomy without touching GitHub."""
    for spec in load_labels():
        print(f"{spec['name']:<18}{spec['color']}  {spec['description']}")


def cmd_labels_sync(args, repo, token):
    """Create or update every label from .github/labels.json."""
    wanted = load_labels()
    existing = {label["name"]: label for label in paginate(f"/repos/{repo}/labels", token)}
    created = updated = 0

    for spec in wanted:
        name = spec["name"]
        payload = {
            "name": name,
            "color": spec["color"],
            "description": spec["description"],
        }
        if name not in existing:
            created += 1
            print(f"create {name}")
            if not args.dry_run:
                api("POST", f"/repos/{repo}/labels", token, payload)
            continue

        current = existing[name]
        if (
            current["color"].lower() != spec["color"].lower()
            or (current.get("description") or "") != spec["description"]
        ):
            updated += 1
            print(f"update {name}")
            if not args.dry_run:
                api("PATCH", f"/repos/{repo}/labels/{urllib.parse.quote(name, safe='')}", token, payload)

    print(f"{created} created, {updated} updated, {len(wanted)} defined.")


def load_labels():
    """Read and validate the local label taxonomy."""
    if not LABELS_FILE.exists():
        fail(f"label file not found: {LABELS_FILE}")
    data = json.loads(LABELS_FILE.read_text(encoding="utf-8"))
    labels = data.get("labels", [])
    for spec in labels:
        for key in ("name", "color", "description"):
            if key not in spec:
                fail(f"{LABELS_FILE.name}: label missing '{key}': {spec}")
    return labels


# ---------------------------------------------------------------------------
# Argparse wiring
# ---------------------------------------------------------------------------

def build_parser():
    """Build the command-line parser."""
    parser = argparse.ArgumentParser(
        prog="issues.py",
        description="GitHub issue tracking for the H3 Population Explorer.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Every unit of work starts as an issue. See AGENTS.md.",
    )
    parser.add_argument("--repo", help=f"owner/name (default: {DEFAULT_REPO})")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create = subparsers.add_parser("create", help="open a new issue")
    create.add_argument("--kind", required=True, choices=sorted(KINDS))
    create.add_argument("--title", required=True)
    create.add_argument("--body")
    create.add_argument("--body-file")
    create.add_argument("--severity", choices=SEVERITIES)
    create.add_argument("--area", choices=AREAS)
    create.add_argument("--label", action="append", default=[], metavar="LABEL")
    create.add_argument("--dry-run", action="store_true")
    create.set_defaults(func=cmd_create, no_token=False)

    listing = subparsers.add_parser("list", help="list issues")
    listing.add_argument("--kind", choices=sorted(KINDS))
    listing.add_argument("--label")
    listing.add_argument("--state", default="open")
    listing.add_argument("--limit", type=int, default=30)
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(func=cmd_list)

    whoami = subparsers.add_parser("whoami", help="check the token and repo access")
    whoami.set_defaults(func=cmd_whoami)

    show = subparsers.add_parser("show", help="show one issue and its comments")
    show.add_argument("number", type=int)
    show.set_defaults(func=cmd_show)

    comment = subparsers.add_parser("comment", help="comment on an issue")
    comment.add_argument("number", type=int)
    comment.add_argument("--body")
    comment.add_argument("--body-file")
    comment.add_argument("--dry-run", action="store_true")
    comment.set_defaults(func=cmd_comment)

    close = subparsers.add_parser("close", help="close an issue")
    close.add_argument("number", type=int)
    close.add_argument("--reason", default="completed", choices=["completed", "not_planned"])
    close.add_argument("--body")
    close.add_argument("--body-file")
    close.add_argument("--dry-run", action="store_true")
    close.set_defaults(func=cmd_close)

    label = subparsers.add_parser("label", help="add or remove labels on an issue")
    label.add_argument("number", type=int)
    label.add_argument("--add", action="append", default=[], metavar="LABEL")
    label.add_argument("--remove", action="append", default=[], metavar="LABEL")
    label.set_defaults(func=cmd_label)

    grill = subparsers.add_parser("grill", help="record grilling decisions and release the gate")
    grill.add_argument("number", type=int)
    grill.add_argument("--body")
    grill.add_argument("--body-file")
    grill.add_argument("--dry-run", action="store_true")
    grill.set_defaults(func=cmd_grill)

    triage = subparsers.add_parser("triage", help="apply labels declared inside issue forms")
    triage.add_argument("--dry-run", action="store_true")
    triage.set_defaults(func=cmd_triage)

    labels = subparsers.add_parser("labels", help="manage the label taxonomy")
    labels_sub = labels.add_subparsers(dest="labels_command", required=True)
    labels_show = labels_sub.add_parser("show", help="print the local taxonomy")
    labels_show.set_defaults(func=cmd_labels_show, no_token=True)
    labels_sync = labels_sub.add_parser("sync", help="create or update labels on GitHub")
    labels_sync.add_argument("--dry-run", action="store_true")
    labels_sync.set_defaults(func=cmd_labels_sync)

    return parser


def main(argv=None):
    """Entry point."""
    configure_stdout()
    load_env_file()
    parser = build_parser()
    args = parser.parse_args(argv)
    repo = detect_repo(args.repo)
    needs_token = not getattr(args, "no_token", False) and not getattr(args, "dry_run", False)
    token = get_token(required=needs_token)
    args.func(args, repo, token)
    return 0


if __name__ == "__main__":
    sys.exit(main())
