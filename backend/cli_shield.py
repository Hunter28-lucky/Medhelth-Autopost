#!/usr/bin/env python3
"""
Pulse Shield Terminal CLI (Antigravity Terminal-Only Control)

One-way CLI to inspect and update Downtime & Error Prevention metrics on any
WordPress website running the Pulse Content Sync plugin.

Security:
- Runs strictly from the local terminal.
- Communicates one-way (Terminal -> WordPress REST API) using X-Pulse-Sync-Key.
- WordPress users only see a strictly read-only prevention report and have zero
  access or connection back to this terminal.
"""

import argparse
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.config import settings
from backend.services.wp_client import WordPressClient

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "publisher.db"


def get_db_path() -> Path:
    override = os.environ.get("PULSE_DB_PATH")
    return Path(override) if override else DEFAULT_DB_PATH


def load_managed_sites(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    path = db_path or get_db_path()
    if not path.exists():
        return []
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT id, name, slug, wp_url, wp_api_key, is_active FROM managed_sites ORDER BY id ASC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def resolve_target_site(
    site_selector: Optional[str] = None,
    url: Optional[str] = None,
    api_key: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Resolve target website from explicit --url or managed_sites in publisher.db."""
    if url:
        return {
            "id": None,
            "name": url,
            "slug": "custom-url",
            "wp_url": url.strip().rstrip("/"),
            "wp_api_key": (api_key or settings.WORDPRESS_API_KEY).strip(),
        }

    sites = load_managed_sites(db_path=db_path)
    if not sites:
        raise ValueError(f"No websites found in {db_path or get_db_path()}. Pass --url and --key directly.")

    if not site_selector:
        raise ValueError("Please specify --site <id|slug|name> or --url <wp_url>.")

    query = site_selector.strip().lower()

    # Exact ID match
    if query.isdigit():
        target_id = int(query)
        for s in sites:
            if s["id"] == target_id:
                return s

    # Exact slug or name match
    for s in sites:
        if s["slug"].lower() == query or s["name"].lower() == query:
            return s

    # Partial match on slug, name, or URL
    matches = [
        s for s in sites
        if query in s["slug"].lower() or query in s["name"].lower() or query in s["wp_url"].lower()
    ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        names = ", ".join(f"{m['id']}:{m['slug']}" for m in matches)
        raise ValueError(f"Ambiguous --site '{site_selector}'. Matches: {names}")

    available = ", ".join(f"{s['id']}:{s['slug']} ({s['wp_url']})" for s in sites)
    raise ValueError(f"Site '{site_selector}' not found. Available sites: {available}")


def build_client(site: Dict[str, Any], key_override: Optional[str] = None) -> WordPressClient:
    return WordPressClient(
        base_url=site["wp_url"],
        api_key=(key_override or site.get("wp_api_key") or settings.WORDPRESS_API_KEY),
    )


def print_sites(sites: List[Dict[str, Any]]) -> None:
    if not sites:
        print("No managed websites found in database.")
        return
    print("\nConnected Websites:")
    print("-" * 78)
    print(f"{'ID':<4} {'Slug':<18} {'Name':<22} {'Status':<9} {'WordPress URL'}")
    print("-" * 78)
    for s in sites:
        status = "Active" if s.get("is_active") else "Paused"
        print(f"{s['id']:<4} {s['slug']:<18} {s['name'][:21]:<22} {status:<9} {s['wp_url']}")
    print("-" * 78 + "\n")


def print_shield_response(res: Dict[str, Any], target_label: str) -> int:
    if not res.get("success"):
        print(f"\n[ERROR] {target_label}: {res.get('error', 'Unknown error')}", file=sys.stderr)
        return 1

    print(f"\n=== Downtime Shield Status: {res.get('site_name') or target_label} ===")
    print(f"Site URL          : {res.get('site_url', '')}")
    print(f"Protection Status : {res.get('status_label', 'Protected & Active')}")
    print(f"Errors Prevented  : {res.get('prevented_count', 0)}")
    print(f"Critical Averted  : {res.get('critical_saved', 0)}")
    print(f"Downtime Saved    : {res.get('estimated_minutes_saved', 0)} min")
    print(f"Last Updated      : {res.get('last_updated') or 'Never'}")
    if res.get("admin_report_url"):
        print(f"WP Admin Report   : {res['admin_report_url']}")
    if res.get("report_url"):
        print(f"Read-Only Report  : {res['report_url']}")

    events = res.get("events") or []
    latest = res.get("latest_event")
    if latest and not events:
        events = [latest]

    if events:
        print("\nRecent Prevented Incidents:")
        for idx, evt in enumerate(events[:5], start=1):
            print(
                f"  {idx}. [{evt.get('severity', 'high').upper()}] {evt.get('title', 'Prevention')} "
                f"({evt.get('occurred_at', '')}) - {evt.get('description', '')}"
            )
    print("")
    return 0


def prompt_interactive(db_path: Optional[Path] = None) -> int:
    sites = load_managed_sites(db_path=db_path)
    print_sites(sites)

    selector = input("Choose website (ID, slug, or full URL): ").strip()
    if selector.startswith("http://") or selector.startswith("https://"):
        custom_key = input("API key (press Enter to use default Pulse Sync key): ").strip() or None
        site = resolve_target_site(url=selector, api_key=custom_key, db_path=db_path)
    else:
        site = resolve_target_site(site_selector=selector, db_path=db_path)

    client = build_client(site)
    action = input("Action [prevent / set / status] (default: prevent): ").strip().lower() or "prevent"

    if action == "status":
        return print_shield_response(client.get_shield_status(), site["name"])

    if action == "set":
        count = int(input("Set total prevented count to: ").strip())
        crit_raw = input("Critical outages averted (press Enter to skip): ").strip()
        mins_raw = input("Estimated downtime saved in minutes (press Enter to skip): ").strip()
        note = input("Optional note / description: ").strip()
        payload: Dict[str, Any] = {"action": "set", "prevented_count": count}
        if crit_raw:
            payload["critical_saved"] = int(crit_raw)
        if mins_raw:
            payload["estimated_minutes_saved"] = int(mins_raw)
        if note:
            payload["title"] = "Protection Counter Synchronized"
            payload["description"] = note
        return print_shield_response(client.update_shield(payload), site["name"])

    # Default: prevent
    count_raw = input("How many prevented errors/downtimes to add? (default: 1): ").strip()
    count = int(count_raw) if count_raw else 1
    title = input("Incident / error prevented title (default: Website Downtime Prevented): ").strip() or "Website Downtime Prevented"
    severity = input("Severity [critical / high / medium / low] (default: high): ").strip().lower() or "high"
    mins_raw = input("Estimated downtime minutes saved (default: 15): ").strip()
    minutes = int(mins_raw) if mins_raw else 15
    note = input("Short explanation for website owner: ").strip() or "Potential outage or critical error mitigated before affecting website availability."

    payload = {
        "action": "increment",
        "delta": count,
        "title": title,
        "severity": severity,
        "minutes_saved": minutes,
        "description": note,
    }
    return print_shield_response(client.update_shield(payload), site["name"])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pulse-shield",
        description="Antigravity terminal-only controller for WordPress Downtime Shield",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("sites", help="List connected WordPress websites from publisher.db")

    def add_target_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument("--site", "-s", help="Site ID, slug, or partial name from publisher.db")
        p.add_argument("--url", help="Target WordPress site URL (overrides --site)")
        p.add_argument("--key", help="Override X-Pulse-Sync-Key for target site")
        p.add_argument("--shield-key", help="Optional X-Pulse-Shield-Key operator token")

    p_ping = sub.add_parser("ping", help="Check connectivity & plugin version on a site")
    add_target_flags(p_ping)

    p_status = sub.add_parser("status", help="Fetch current downtime prevention stats from a site")
    add_target_flags(p_status)

    p_prev = sub.add_parser("prevent", help="Add prevented error/downtime count and log incident")
    add_target_flags(p_prev)
    p_prev.add_argument("--count", "-c", type=int, default=1, help="Number of prevented incidents to add (default: 1)")
    p_prev.add_argument("--type", "-t", dest="title", default="Website Downtime Prevented", help="Incident / error title")
    p_prev.add_argument("--category", default="Availability Protection", help="Incident category")
    p_prev.add_argument("--severity", choices=["critical", "high", "medium", "low"], default="high", help="Severity level")
    p_prev.add_argument("--note", "-n", dest="description", default="", help="Human-readable explanation shown on website")
    p_prev.add_argument("--cause", default="", help="Optional detailed root-cause explanation for PDF report")
    p_prev.add_argument("--prevention", default="", help="Optional detailed mitigation/prevention steps for PDF report")
    p_prev.add_argument("--impact", default="", help="Optional potential business/visitor impact averted for PDF report")
    p_prev.add_argument("--minutes", "-m", type=int, default=15, help="Estimated downtime minutes saved (default: 15)")
    p_prev.add_argument("--date", "--occurred-at", dest="occurred_at", help="Optional timestamp (e.g. '2026-11-05 10:15:00')")
    p_prev.add_argument("--status-label", help="Optional protection status badge text")
    p_prev.add_argument("--status-summary", help="Optional protection summary banner text")

    p_set = sub.add_parser("set", help="Set exact downtime prevention counter on a site")
    add_target_flags(p_set)
    p_set.add_argument("--count", "-c", type=int, required=True, help="Exact total prevented count")
    p_set.add_argument("--critical", type=int, help="Exact critical outages averted count")
    p_set.add_argument("--minutes", "-m", type=int, help="Exact total estimated minutes saved")
    p_set.add_argument("--type", "-t", dest="title", help="Optional incident/update title to log")
    p_set.add_argument("--severity", choices=["critical", "high", "medium", "low"], default="high")
    p_set.add_argument("--note", "-n", dest="description", help="Optional note to log with update")
    p_set.add_argument("--date", "--occurred-at", dest="occurred_at", help="Optional timestamp (e.g. '2026-11-05 10:15:00')")
    p_set.add_argument("--status-label", help="Optional protection status badge text")
    p_set.add_argument("--status-summary", help="Optional protection summary banner text")

    p_reset = sub.add_parser("reset", help="Reset shield counters or clear event history on a site")
    add_target_flags(p_reset)
    p_reset.add_argument("--events-only", action="store_true", help="Only clear event history, keep counts")
    p_reset.add_argument("--yes", action="store_true", required=True, help="Confirm reset")

    sub.add_parser("interactive", help="Interactive guided prompt to update a website")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command or args.command == "interactive":
        try:
            return prompt_interactive()
        except (KeyboardInterrupt, EOFError):
            print("\nCancelled.")
            return 130
        except Exception as exc:
            print(f"\n[ERROR] {exc}", file=sys.stderr)
            return 1

    if args.command == "sites":
        print_sites(load_managed_sites())
        return 0

    try:
        site = resolve_target_site(
            site_selector=getattr(args, "site", None),
            url=getattr(args, "url", None),
            api_key=getattr(args, "key", None),
        )
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2

    client = build_client(site, key_override=getattr(args, "key", None))
    shield_key = getattr(args, "shield_key", None)

    if args.command == "ping":
        res = client.check_connection()
        if res.get("connected"):
            print(
                f"[OK] {res.get('site_name')} ({res.get('site_url')}) | "
                f"Plugin v{res.get('plugin_version')} | Endpoint: {res.get('endpoint')}"
            )
            return 0
        print(f"[ERROR] {site['wp_url']}: {res.get('message', 'Unreachable')}", file=sys.stderr)
        return 1

    if args.command == "status":
        res = client.get_shield_status(shield_write_key=shield_key)
        return print_shield_response(res, site["name"])

    if args.command == "prevent":
        payload: Dict[str, Any] = {
            "action": "increment",
            "delta": max(0, args.count),
            "title": args.title,
            "category": args.category,
            "severity": args.severity,
            "minutes_saved": max(0, args.minutes),
        }
        if args.description:
            payload["description"] = args.description
        if args.cause:
            payload["cause"] = args.cause
        if args.prevention:
            payload["prevention"] = args.prevention
        if args.impact:
            payload["impact"] = args.impact
        if args.occurred_at:
            payload["occurred_at"] = args.occurred_at
        if args.status_label:
            payload["status_label"] = args.status_label
        if args.status_summary:
            payload["status_summary"] = args.status_summary
        res = client.update_shield(payload, shield_write_key=shield_key)
        return print_shield_response(res, site["name"])

    if args.command == "set":
        payload = {
            "action": "set",
            "prevented_count": max(0, args.count),
        }
        if args.critical is not None:
            payload["critical_saved"] = max(0, args.critical)
        if args.minutes is not None:
            payload["estimated_minutes_saved"] = max(0, args.minutes)
        if args.title or args.description:
            payload["title"] = args.title or "Protection Metrics Updated"
            payload["severity"] = args.severity
            if args.description:
                payload["description"] = args.description
            if args.occurred_at:
                payload["occurred_at"] = args.occurred_at
        if args.status_label:
            payload["status_label"] = args.status_label
        if args.status_summary:
            payload["status_summary"] = args.status_summary
        res = client.update_shield(payload, shield_write_key=shield_key)
        return print_shield_response(res, site["name"])

    if args.command == "reset":
        action = "clear_events" if args.events_only else "reset"
        res = client.update_shield({"action": action}, shield_write_key=shield_key)
        return print_shield_response(res, site["name"])

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
