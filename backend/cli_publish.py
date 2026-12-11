#!/usr/bin/env python3
"""
PulsePublish Terminal CLI (Fast Concurrent Multi-Site Generator & Publisher)

Runs the full high-quality PulsePublish pipeline (Live Research -> Site-Scoped
TF-IDF Dedup -> AI/Procedural Generation -> Yoast 100% Green Auto-Fix ->
WordPress Draft Push) concurrently across one or all managed websites from the
terminal in seconds.
"""

import argparse
import asyncio
import os
import re
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from sqlalchemy import select

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend import cli_shield
from backend.config import settings
from backend.database import AsyncSessionLocal, init_db
from backend.models import GeneratedPost, ManagedSite, Topic
from backend.services.generator_engine import clean_semantic_post_html
from backend.services.openrouter_client import OpenRouterClient
from backend.services.pipeline import PublishingPipeline
from backend.services.wp_client import WordPressClient

DEFAULT_RENDER_URL = os.environ.get("PULSE_RENDER_URL", "https://anaya-web-post-ting-agent.onrender.com").rstrip("/")


def _load_target_sites(site_selector: str) -> List[Dict[str, Any]]:
    sites = cli_shield.load_managed_sites()
    if not sites:
        raise ValueError(f"No websites found in {cli_shield.get_db_path()}.")
    if site_selector.strip().lower() == "all":
        return [s for s in sites if s.get("is_active", 1)]
    return [cli_shield.resolve_target_site(site_selector=site_selector)]


def cmd_test(site_selector: str = "all") -> int:
    sites = _load_target_sites(site_selector)
    print(f"\nChecking WordPress connectivity across {len(sites)} site(s)...")

    def _check(s: Dict[str, Any]) -> Dict[str, Any]:
        res = WordPressClient(base_url=s["wp_url"], api_key=s["wp_api_key"]).check_connection()
        return {"site": s, "res": res}

    rows = []
    with ThreadPoolExecutor(max_workers=min(8, len(sites) or 1)) as pool:
        futures = [pool.submit(_check, s) for s in sites]
        for fut in as_completed(futures):
            rows.append(fut.result())

    rows.sort(key=lambda r: r["site"]["id"])
    ok_count = 0
    print("-" * 86)
    for row in rows:
        s = row["site"]
        r = row["res"]
        ok = bool(r.get("connected"))
        if ok:
            ok_count += 1
        ver = r.get("plugin_version") or "-"
        status_str = "CONNECTED" if ok else "FAILED"
        print(f"#{s['id']:<2} {s['slug']:<16} {status_str:<10} v{ver:<6} {s['wp_url']} | {r.get('message', '')}")
    print("-" * 86)
    print(f"{ok_count}/{len(rows)} site(s) connected.\n")
    return 0 if ok_count == len(rows) else 1


def cmd_sync(render_url: str = DEFAULT_RENDER_URL) -> int:
    from backend.main import import_workspace_backup

    print(f"Syncing live workspace from {render_url} into {cli_shield.get_db_path()}...")
    login = requests.post(
        f"{render_url}/api/auth/login",
        json={"password": settings.DEVELOPER_PASSWORD},
        timeout=25,
    )
    login.raise_for_status()
    token = login.json()["token"]

    backup = requests.get(
        f"{render_url}/api/system/export-backup",
        headers={"Authorization": f"Bearer {token}"},
        timeout=45,
    )
    backup.raise_for_status()
    payload = backup.json()

    async def _import() -> Dict[str, Any]:
        await init_db()
        async with AsyncSessionLocal() as db:
            return await import_workspace_backup(payload=payload, db=db)

    res = asyncio.run(_import())
    conn = sqlite3.connect(str(cli_shield.get_db_path()))
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.close()

    print(
        f"Synced {res.get('sites_synced', 0)} sites, "
        f"{res.get('rules_synced', 0)} rules, "
        f"{res.get('topics_synced', 0)} topics."
    )
    cli_shield.print_sites(cli_shield.load_managed_sites())
    return 0


async def _pick_candidate_topics(db, site_id: int, topic_selector: Optional[str]) -> List[Topic]:
    stmt = select(Topic).where(Topic.site_id == site_id, Topic.is_active == True)
    topics = list((await db.execute(stmt)).scalars().all())
    if not topics:
        return []

    if topic_selector:
        q = topic_selector.strip().lower()
        if q.isdigit():
            exact = [t for t in topics if t.id == int(q)]
            if exact:
                return exact
        exact_name = [t for t in topics if t.name.lower() == q]
        if exact_name:
            return exact_name
        partial = [t for t in topics if q in t.name.lower()]
        if partial:
            return partial
        raise ValueError(f"Topic '{topic_selector}' not found on site #{site_id}.")

    # Highest weight first, deterministic ordering
    topics.sort(key=lambda t: (-(t.weight or 5), t.id))
    return topics[:3]


async def _run_single_site(
    site_info: Dict[str, Any],
    topic_selector: Optional[str],
    push_to_wp: bool,
    openrouter_usable: bool,
) -> Dict[str, Any]:
    site_id = site_info["id"]
    pipeline = PublishingPipeline()
    if not openrouter_usable:
        # Avoid repeated failing OpenRouter HTTP 401 hops; keep full research + dedup + procedural + Yoast quality
        pipeline.generator.openrouter_client.api_key = ""

    async with AsyncSessionLocal() as db:
        site = await db.get(ManagedSite, site_id)
        if not site:
            return {"site_id": site_id, "site": site_info["name"], "success": False, "error": "Site missing in DB"}

        try:
            candidates = await _pick_candidate_topics(db, site_id, topic_selector)
        except ValueError as exc:
            return {"site_id": site_id, "site": site.name, "success": False, "error": str(exc)}

        if not candidates:
            return {"site_id": site_id, "site": site.name, "success": False, "error": "No active topics"}

        created: Optional[GeneratedPost] = None
        last_msg = ""
        for topic in candidates:
            res = await pipeline.execute_run_for_topic(
                db,
                topic.id,
                trigger_type="MANUAL",
                force_fresh_search=True,
            )
            last_msg = res.get("message") or res.get("error") or res.get("reason") or ""
            post_id = res.get("post_id")
            if post_id:
                created = await db.get(GeneratedPost, post_id)
                break

        if not created:
            return {
                "site_id": site_id,
                "site": site.name,
                "success": False,
                "error": last_msg or "Failed to generate draft",
            }

        out: Dict[str, Any] = {
            "site_id": site_id,
            "site": site.name,
            "wp_url": site.wp_url,
            "draft_id": created.id,
            "title": created.title,
            "yoast_seo": created.yoast_seo_score,
            "yoast_readability": created.yoast_readability_score,
            "status": created.status,
            "wp_post_id": created.wp_post_id,
            "edit_url": created.wp_edit_url,
            "success": True,
        }

        if push_to_wp and created.status != "SENT_TO_WP":
            push_res = await asyncio.to_thread(_sync_push_post_to_wp, site, created)
            if push_res.get("success"):
                created.status = "SENT_TO_WP"
                created.wp_post_id = push_res.get("wp_post_id")
                created.wp_edit_url = push_res.get("edit_url")
                await db.commit()
                out["status"] = "SENT_TO_WP"
                out["wp_post_id"] = created.wp_post_id
                out["edit_url"] = created.wp_edit_url
            else:
                out["success"] = False
                out["error"] = push_res.get("error", "WordPress push failed")

        return out


def _sync_push_post_to_wp(site: ManagedSite, post: GeneratedPost) -> Dict[str, Any]:
    clean_body = clean_semantic_post_html(post.body_html or "")
    clean_title = re.sub(r"\s+\.", ".", post.title or "").strip()
    payload = {
        "title": clean_title,
        "body_html": clean_body,
        "slug": post.slug,
        "excerpt": post.excerpt,
        "categories": post.categories or ["News"],
        "tags": post.tags or [],
        "meta_title": post.meta_title,
        "meta_description": post.meta_description,
        "sources_used": post.sources_used or [],
        "key_takeaways": post.key_takeaways or [],
        "disclaimer": post.disclaimer or "",
        "focus_keyphrase": post.focus_keyphrase or "",
        "yoast_seo_score": post.yoast_seo_score or 90,
        "yoast_readability_score": post.yoast_readability_score or 90,
        "run_id": post.run_id or f"cli-publish-{post.id}",
    }
    client = WordPressClient(
        base_url=site.wp_url,
        api_key=site.wp_api_key,
        preserve_custom_categories=(site.id not in (1, 2)),
    )
    return client.submit_draft_post(payload)


def _check_openrouter_preflight() -> bool:
    client = OpenRouterClient()
    if not client.is_configured():
        return False
    res = client.check_connection()
    if res.get("connected"):
        return True
    print(f"[Preflight] OpenRouter unavailable ({res.get('message')}); using fast high-quality procedural engine.", flush=True)
    return False


def cmd_run(
    site_selector: str = "all",
    topic_selector: Optional[str] = None,
    push_to_wp: bool = True,
    skip_preflight: bool = False,
) -> int:
    sites = _load_target_sites(site_selector)
    openrouter_usable = True if skip_preflight else _check_openrouter_preflight()

    async def _run_all() -> List[Dict[str, Any]]:
        await init_db()
        tasks = [
            _run_single_site(s, topic_selector, push_to_wp=push_to_wp, openrouter_usable=openrouter_usable)
            for s in sites
        ]
        return await asyncio.gather(*tasks)

    print(f"\nRunning concurrent pipeline across {len(sites)} website(s) (push={push_to_wp})...", flush=True)
    results = asyncio.run(_run_all())
    results.sort(key=lambda r: r.get("site_id", 0))

    print("\n=== Publish Summary ===")
    ok = 0
    for r in results:
        if r.get("success"):
            ok += 1
            print(
                f"[OK] #{r['site_id']} {r['site']} | WP Post #{r.get('wp_post_id') or '-'} | "
                f"Yoast {r.get('yoast_seo')}/{r.get('yoast_readability')} | {r.get('title')} | {r.get('edit_url') or ''}"
            )
        else:
            print(f"[FAIL] #{r['site_id']} {r['site']} | {r.get('error')}")
    print(f"Completed: {ok}/{len(results)} succeeded.\n")
    return 0 if ok == len(results) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pulse-publish",
        description="Fast concurrent terminal publisher for all connected WordPress websites",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("sites", help="List connected websites from publisher.db")

    p_sync = sub.add_parser("sync", help="Sync live Render websites, topics, and rules into local publisher.db")
    p_sync.add_argument("--render-url", default=DEFAULT_RENDER_URL)

    p_test = sub.add_parser("test", help="Concurrently test WordPress plugin connectivity across sites")
    p_test.add_argument("--site", "-s", default="all", help="Site ID, slug, name, or 'all' (default: all)")

    p_run = sub.add_parser("run", help="Generate 1 high-quality draft per site and push to WordPress concurrently")
    p_run.add_argument("--site", "-s", default="all", help="Site ID, slug, name, or 'all' (default: all)")
    p_run.add_argument("--topic", "-t", default=None, help="Optional topic ID or name substring")
    p_run.add_argument("--no-push", action="store_true", help="Generate drafts locally without pushing to WordPress")
    p_run.add_argument("--skip-preflight", action="store_true", help="Skip OpenRouter preflight check")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    try:
        if args.command == "sites":
            cli_shield.print_sites(cli_shield.load_managed_sites())
            return 0
        if args.command == "sync":
            return cmd_sync(render_url=args.render_url)
        if args.command == "test":
            return cmd_test(site_selector=args.site)
        if args.command == "run":
            return cmd_run(
                site_selector=args.site,
                topic_selector=args.topic,
                push_to_wp=not args.no_push,
                skip_preflight=args.skip_preflight,
            )
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
