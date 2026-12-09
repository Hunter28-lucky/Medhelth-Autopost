import sqlite3
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from backend import cli_shield
from backend.services.wp_client import WordPressClient


def _create_test_db(db_path: Path) -> None:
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
            (1, "MedHealth Times", "medhealthtimes", "https://medhealthtimes.com", "key_med_123", 1),
            (2, "The HR Review", "thehrreview", "https://thehrreview.com", "key_hr_456", 1),
            (3, "CIOtechinsight", "ciotechinsight", "https://ciotechinsight.com", "key_cio_789", 1),
        ],
    )
    conn.commit()
    conn.close()


def test_wp_client_get_shield_status_fallback_and_headers():
    client = WordPressClient(base_url="https://example.com/", api_key="secret_key")

    resp_404 = MagicMock(status_code=404, text="Not Found")
    resp_200 = MagicMock(status_code=200)
    resp_200.json.return_value = {
        "success": True,
        "site_name": "Example Site",
        "prevented_count": 7,
        "critical_saved": 2,
        "estimated_minutes_saved": 45,
        "events": [],
    }

    with patch("backend.services.wp_client.requests.get", side_effect=[resp_404, resp_200]) as mock_get:
        res = client.get_shield_status(shield_write_key="op_token")

    assert res["success"] is True
    assert res["prevented_count"] == 7
    assert res["endpoint_used"] == "https://example.com/?rest_route=/pulse-sync/v1/shield"
    assert mock_get.call_count == 2
    sent_headers = mock_get.call_args_list[0].kwargs["headers"]
    assert sent_headers["X-Pulse-Sync-Key"] == "secret_key"
    assert sent_headers["X-Pulse-Shield-Key"] == "op_token"


def test_wp_client_update_shield_preserves_post_on_301_redirect():
    client = WordPressClient(base_url="http://example.com", api_key="secret_key")

    redirect_resp = MagicMock(status_code=301, headers={"Location": "https://example.com/wp-json/pulse-sync/v1/shield"})
    ok_resp = MagicMock(status_code=200)
    ok_resp.json.return_value = {
        "success": True,
        "site_name": "Example Site",
        "prevented_count": 4,
        "critical_saved": 1,
        "estimated_minutes_saved": 20,
    }

    with patch("backend.services.wp_client.requests.post", side_effect=[redirect_resp, ok_resp]) as mock_post:
        res = client.update_shield({"action": "increment", "delta": 1, "title": "502 Blocked"})

    assert res["success"] is True
    assert res["prevented_count"] == 4
    assert mock_post.call_count == 2
    assert mock_post.call_args_list[0].args[0] == "http://example.com/wp-json/pulse-sync/v1/shield"
    assert mock_post.call_args_list[1].args[0] == "https://example.com/wp-json/pulse-sync/v1/shield"
    assert mock_post.call_args_list[1].kwargs["allow_redirects"] is False


def test_cli_site_resolution_and_prevent_command(tmp_path, monkeypatch, capsys):
    db_file = tmp_path / "test_publisher.db"
    _create_test_db(db_file)
    monkeypatch.setenv("PULSE_DB_PATH", str(db_file))

    site_by_id = cli_shield.resolve_target_site("2")
    assert site_by_id["slug"] == "thehrreview"

    site_by_partial = cli_shield.resolve_target_site("cio")
    assert site_by_partial["id"] == 3

    with pytest.raises(ValueError, match="not found"):
        cli_shield.resolve_target_site("nonexistent")

    with patch.object(WordPressClient, "update_shield", return_value={
        "success": True,
        "site_name": "MedHealth Times",
        "site_url": "https://medhealthtimes.com",
        "prevented_count": 9,
        "critical_saved": 3,
        "estimated_minutes_saved": 60,
        "status_label": "Protected & Active",
        "last_updated": "2026-12-07 13:10:00",
        "latest_event": {
            "title": "Origin Timeout Guard",
            "severity": "critical",
            "description": "Blocked upstream 504 spike",
            "occurred_at": "2026-12-07 13:10:00",
        },
    }) as mock_update:
        rc = cli_shield.main([
            "prevent",
            "--site", "medhealthtimes",
            "--count", "2",
            "--type", "Origin Timeout Guard",
            "--severity", "critical",
            "--minutes", "30",
            "--note", "Blocked upstream 504 spike",
        ])

    assert rc == 0
    payload = mock_update.call_args.args[0]
    assert payload["action"] == "increment"
    assert payload["delta"] == 2
    assert payload["severity"] == "critical"
    assert payload["minutes_saved"] == 30
    out = capsys.readouterr().out
    assert "Errors Prevented  : 9" in out
    assert "Origin Timeout Guard" in out


def test_php_uptime_shield_behavior_and_readonly_ui():
    repo_root = Path(__file__).resolve().parents[2]
    shield_php = repo_root / "wp-plugin" / "ai-news-publisher" / "includes" / "class-uptime-shield.php"

    php_script = f"""
    <?php
    define('ABSPATH', '/tmp/');
    $GLOBALS['wp_options'] = array();
    function add_action($h, $cb, $p = 10) {{}}
    function add_shortcode($t, $cb) {{}}
    function add_options_page($pt, $mt, $cap, $slug, $cb) {{}}
    function wp_add_dashboard_widget($id, $t, $cb) {{}}
    function get_option($k, $d = false) {{ return isset($GLOBALS['wp_options'][$k]) ? $GLOBALS['wp_options'][$k] : $d; }}
    function update_option($k, $v, $autoload = null) {{ $GLOBALS['wp_options'][$k] = $v; return true; }}
    function current_time($t) {{ return '2026-12-07 13:15:00'; }}
    function sanitize_key($k) {{ return preg_replace('/[^a-z0-9_\\-]/', '', strtolower((string)$k)); }}
    function sanitize_text_field($s) {{ return trim(strip_tags((string)$s)); }}
    function sanitize_textarea_field($s) {{ return trim(strip_tags((string)$s)); }}
    function wp_rand() {{ return 4242; }}
    function esc_html($s) {{ return htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8'); }}
    function esc_attr($s) {{ return htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8'); }}
    function esc_url($s) {{ return htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8'); }}
    function __($s, $d = '') {{ return $s; }}
    function number_format_i18n($n) {{ return number_format((float)$n); }}
    function current_user_can($cap) {{ return true; }}
    function get_bloginfo($k) {{ return $k === 'name' ? 'MedHealth Times' : ''; }}
    function home_url($p = '/') {{ return 'https://medhealthtimes.com' . $p; }}
    function admin_url($p = '') {{ return 'https://medhealthtimes.com/wp-admin/' . $p; }}
    function add_query_arg($k, $v, $u) {{ return $u . '?' . $k . '=' . $v; }}
    function is_admin() {{ return true; }}
    function is_wp_error($x) {{ return $x instanceof WP_Error; }}
    class WP_Error {{
        public $code; public $msg; public $data;
        public function __construct($c, $m, $d = array()) {{ $this->code = $c; $this->msg = $m; $this->data = $d; }}
    }}

    require_once {repr(str(shield_php))};
    $shield = new AI_News_Publisher_Uptime_Shield();

    $r1 = $shield->update_from_payload(array(
        'action' => 'increment',
        'delta' => 3,
        'title' => '<script>alert(1)</script>Internal Server Error (500)',
        'severity' => 'critical',
        'minutes_saved' => 25,
        'description' => 'Stopped fatal plugin crash before 500 error',
        'cause' => 'Corrupted rewrite rule and PHP memory spike',
        'prevention' => 'Isolated fault from operator terminal and verified 200 OK',
    ));
    assert($r1['prevented_count'] === 3);
    assert($r1['critical_saved'] === 3);
    assert($r1['estimated_minutes_saved'] === 25);
    assert(strpos($r1['events'][0]['title'], '<script>') === false);

    $r2 = $shield->update_from_payload(array(
        'action' => 'set',
        'prevented_count' => 12,
        'critical_saved' => 4,
        'estimated_minutes_saved' => 90,
    ));
    assert($r2['prevented_count'] === 12);
    assert($r2['critical_saved'] === 4);

    ob_start();
    $shield->render_admin_shield_page();
    $admin_html = ob_get_clean();
    assert(strpos($admin_html, '12') !== false);
    assert(strpos($admin_html, 'Internal Server Error (500)') !== false);
    assert(strpos($admin_html, 'Download Full PDF Report') !== false);
    assert(strpos($admin_html, 'Executive Site Protection') !== false);
    assert(strpos($admin_html, 'Corrupted rewrite rule and PHP memory spike') !== false);
    assert(strpos($admin_html, 'Isolated fault from operator terminal and verified 200 OK') !== false);
    assert(stripos($admin_html, '<form') === false);
    assert(stripos($admin_html, '<input') === false);

    $shortcode_html = $shield->render_shortcode();
    assert(strpos($shortcode_html, '12') !== false);
    assert(stripos($shortcode_html, '<form') === false);
    echo "PHP_SHIELD_OK";
    """

    proc = subprocess.run(
        ["php", "-r", php_script.strip().removeprefix("<?php")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"PHP failed: {proc.stderr}\n{proc.stdout}"
    assert "PHP_SHIELD_OK" in proc.stdout
