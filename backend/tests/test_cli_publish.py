import sqlite3
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from backend import cli_publish


def _seed_test_db(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE managed_sites (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            slug TEXT NOT NULL,
            wp_url TEXT NOT NULL,
            wp_api_key TEXT NOT NULL,
            is_active INTEGER NOT NULL
        )
        """
    )
    conn.executemany(
        "INSERT INTO managed_sites (id, name, slug, wp_url, wp_api_key, is_active) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (1, "MedHealth Times", "medhealthtimes", "https://medhealthtimes.com", "k1", 1),
            (4, "GRC", "grc", "https://grctechinsight.com", "k4", 1),
        ],
    )
    conn.commit()
    conn.close()


def test_cmd_test_concurrent_sites(tmp_path, monkeypatch, capsys):
    db_file = tmp_path / "pub.db"
    _seed_test_db(db_file)
    monkeypatch.setenv("PULSE_DB_PATH", str(db_file))

    with patch("backend.cli_publish.WordPressClient.check_connection", return_value={
        "connected": True,
        "plugin_version": "2.9.0",
        "message": "Connection and API key verified successfully.",
    }):
        rc = cli_publish.cmd_test("all")

    assert rc == 0
    out = capsys.readouterr().out
    assert "2/2 site(s) connected." in out
    assert "medhealthtimes" in out
    assert "grc" in out


def test_openrouter_preflight_skips_cascade_on_401(capsys):
    mock_client = MagicMock()
    mock_client.is_configured.return_value = True
    mock_client.check_connection.return_value = {
        "connected": False,
        "message": "HTTP 401: User not found",
    }

    with patch("backend.cli_publish.OpenRouterClient", return_value=mock_client):
        usable = cli_publish._check_openrouter_preflight()

    assert usable is False
    out = capsys.readouterr().out
    assert "OpenRouter unavailable" in out


def test_cmd_run_concurrent_all_sites(tmp_path, monkeypatch, capsys):
    db_file = tmp_path / "pub.db"
    _seed_test_db(db_file)
    monkeypatch.setenv("PULSE_DB_PATH", str(db_file))

    async def fake_run_single(site_info, topic_selector, push_to_wp, openrouter_usable):
        return {
            "site_id": site_info["id"],
            "site": site_info["name"],
            "wp_url": site_info["wp_url"],
            "draft_id": 100 + site_info["id"],
            "title": f"Sample Post for {site_info['name']}",
            "yoast_seo": 95,
            "yoast_readability": 92,
            "status": "SENT_TO_WP" if push_to_wp else "PENDING_REVIEW",
            "wp_post_id": 5000 + site_info["id"] if push_to_wp else None,
            "edit_url": f"{site_info['wp_url']}/wp-admin/post.php?post={5000 + site_info['id']}&action=edit",
            "success": True,
        }

    with patch("backend.cli_publish.init_db", new=AsyncMock()), \
         patch("backend.cli_publish._check_openrouter_preflight", return_value=False), \
         patch("backend.cli_publish._run_single_site", side_effect=fake_run_single):
        rc = cli_publish.cmd_run(site_selector="all", push_to_wp=True)

    assert rc == 0
    out = capsys.readouterr().out
    assert "Completed: 2/2 succeeded." in out
    assert "WP Post #5001" in out
    assert "WP Post #5004" in out
