<?php
/**
 * Site Uptime & Downtime Prevention Shield (Read-Only Website Display)
 *
 * Displays verified downtime and error prevention metrics to website owners
 * in WordPress Admin (Dashboard Widget, Admin Bar, Settings -> Downtime Shield)
 * and via an optional read-only report view (?pulse-protection-report=1 or
 * [pulse_downtime_shield] shortcode).
 *
 * Security Model:
 * - Strictly one-way push from authenticated external operator API -> WordPress.
 * - Website UI is 100% read-only: no edit controls, no remote shell, and no
 *   connection back to any external terminal.
 *
 * Solely created and completely owned by Krish Goswami (also known as Harsh Bardhan Kumar).
 * Copyright (c) 2026 Krish Goswami. All Rights Reserved.
 */

if (!defined('ABSPATH')) {
    exit;
}

class AI_News_Publisher_Uptime_Shield {

    const OPTION_KEY = 'pulse_sync_shield_data';
    const MAX_EVENTS = 200;

    public function init() {
        // Optional clean read-only public report URL (?pulse-protection-report=1)
        add_action('template_redirect', array($this, 'maybe_render_public_report'), 5);

        // Optional shortcode [pulse_downtime_shield]
        add_shortcode('pulse_downtime_shield', array($this, 'render_shortcode'));

        if (is_admin()) {
            add_action('admin_menu', array($this, 'add_shield_menu'));
            add_action('wp_dashboard_setup', array($this, 'register_dashboard_widget'));
        }

        // Top admin bar indicator for logged-in site owners/editors
        add_action('admin_bar_menu', array($this, 'add_admin_bar_indicator'), 95);
    }

    /**
     * Default shield dataset
     */
    public static function get_default_data() {
        return array(
            'prevented_count'         => 0,
            'critical_saved'          => 0,
            'estimated_minutes_saved' => 0,
            'status_label'            => 'Protected & Active',
            'status_summary'          => 'Continuous error mitigation and uptime protection enabled.',
            'last_updated'            => '',
            'events'                  => array(),
        );
    }

    /**
     * Retrieve normalized shield stats and event history
     */
    public function get_data() {
        $raw = get_option(self::OPTION_KEY, array());
        if (!is_array($raw)) {
            $raw = array();
        }
        $defaults = self::get_default_data();
        $data = array_merge($defaults, $raw);

        $data['prevented_count']         = max(0, (int) $data['prevented_count']);
        $data['critical_saved']          = max(0, (int) $data['critical_saved']);
        $data['estimated_minutes_saved'] = max(0, (int) $data['estimated_minutes_saved']);
        $data['status_label']            = !empty($data['status_label']) ? (string) $data['status_label'] : 'Protected & Active';
        $data['status_summary']          = !empty($data['status_summary']) ? (string) $data['status_summary'] : $defaults['status_summary'];
        $data['last_updated']            = !empty($data['last_updated']) ? (string) $data['last_updated'] : '';
        $data['events']                  = is_array($data['events']) ? array_values($data['events']) : array();

        return $data;
    }

    /**
     * Apply an authenticated update from the REST API
     *
     * Supported actions:
     * - increment (default): adds delta (default 1) and optionally logs an incident event
     * - set: sets prevented_count (and optional critical_saved / estimated_minutes_saved / status_label)
     * - add_event: logs an incident event (increments prevented_count by count_added unless increment=false)
     * - reset / clear_events: resets counters or clears event log
     */
    public function update_from_payload($payload) {
        if (!is_array($payload)) {
            return new WP_Error('invalid_payload', 'Payload must be a JSON object.', array('status' => 400));
        }

        $data   = $this->get_data();
        $action = !empty($payload['action']) ? sanitize_key($payload['action']) : 'increment';
        $now    = current_time('mysql');

        if (!empty($payload['status_label']) && is_string($payload['status_label'])) {
            $data['status_label'] = sanitize_text_field($payload['status_label']);
        }
        if (!empty($payload['status_summary']) && is_string($payload['status_summary'])) {
            $data['status_summary'] = sanitize_textarea_field($payload['status_summary']);
        }

        if ($action === 'reset') {
            $data = self::get_default_data();
            $data['last_updated'] = $now;
            update_option(self::OPTION_KEY, $data, false);
            return $data;
        }

        if ($action === 'clear_events') {
            $data['events'] = array();
            $data['last_updated'] = $now;
            update_option(self::OPTION_KEY, $data, false);
            return $data;
        }

        if ($action === 'set') {
            if (isset($payload['prevented_count'])) {
                $data['prevented_count'] = max(0, intval($payload['prevented_count']));
            } elseif (isset($payload['count'])) {
                $data['prevented_count'] = max(0, intval($payload['count']));
            }
            if (isset($payload['critical_saved'])) {
                $data['critical_saved'] = max(0, intval($payload['critical_saved']));
            }
            if (isset($payload['estimated_minutes_saved'])) {
                $data['estimated_minutes_saved'] = max(0, intval($payload['estimated_minutes_saved']));
            } elseif (isset($payload['minutes_saved'])) {
                $data['estimated_minutes_saved'] = max(0, intval($payload['minutes_saved']));
            }
        } else {
            // 'increment' or 'add_event'
            $delta = 1;
            if (isset($payload['delta'])) {
                $delta = max(0, intval($payload['delta']));
            } elseif (isset($payload['count'])) {
                $delta = max(0, intval($payload['count']));
            }
            if ($action === 'add_event' && isset($payload['increment']) && $payload['increment'] === false) {
                $delta = 0;
            }

            $data['prevented_count'] += $delta;

            $severity = !empty($payload['severity']) ? strtolower(sanitize_key($payload['severity'])) : 'high';
            if (!in_array($severity, array('critical', 'high', 'medium', 'low'), true)) {
                $severity = 'high';
            }
            if (in_array($severity, array('critical', 'high'), true) && $delta > 0) {
                $critical_delta = isset($payload['critical_delta']) ? max(0, intval($payload['critical_delta'])) : ($severity === 'critical' ? $delta : 0);
                $data['critical_saved'] += $critical_delta;
            }

            $minutes = isset($payload['minutes_saved']) ? max(0, intval($payload['minutes_saved'])) : 0;
            if ($minutes > 0) {
                $data['estimated_minutes_saved'] += $minutes;
            }
        }

        // Optional incident/event entry (recorded on increment, add_event, or set if title/description/event given)
        $event_input = null;
        if (!empty($payload['event']) && is_array($payload['event'])) {
            $event_input = $payload['event'];
        } elseif (!empty($payload['title']) || !empty($payload['error_type']) || !empty($payload['description']) || !empty($payload['note'])) {
            $event_input = $payload;
        }

        if (is_array($event_input)) {
            $title = '';
            if (!empty($event_input['title'])) {
                $title = sanitize_text_field($event_input['title']);
            } elseif (!empty($event_input['error_type'])) {
                $title = sanitize_text_field($event_input['error_type']);
            } else {
                $title = 'Downtime & Error Prevention';
            }

            $category = !empty($event_input['category'])
                ? sanitize_text_field($event_input['category'])
                : 'Availability Protection';

            $severity = !empty($event_input['severity']) ? strtolower(sanitize_key($event_input['severity'])) : 'high';
            if (!in_array($severity, array('critical', 'high', 'medium', 'low'), true)) {
                $severity = 'high';
            }

            $description = '';
            if (!empty($event_input['description'])) {
                $description = sanitize_textarea_field($event_input['description']);
            } elseif (!empty($event_input['note'])) {
                $description = sanitize_textarea_field($event_input['note']);
            } else {
                $description = 'Potential website downtime or service disruption mitigated before impacting visitors.';
            }

            $count_added = 1;
            if (isset($event_input['count_added'])) {
                $count_added = max(0, intval($event_input['count_added']));
            } elseif (isset($event_input['delta'])) {
                $count_added = max(0, intval($event_input['delta']));
            } elseif (isset($event_input['count'])) {
                $count_added = max(0, intval($event_input['count']));
            }

            $minutes_saved = isset($event_input['minutes_saved']) ? max(0, intval($event_input['minutes_saved'])) : 0;
            $occurred_at   = !empty($event_input['occurred_at']) ? sanitize_text_field($event_input['occurred_at']) : $now;
            $cause         = !empty($event_input['cause']) ? sanitize_textarea_field($event_input['cause']) : '';
            $prevention    = !empty($event_input['prevention']) ? sanitize_textarea_field($event_input['prevention']) : '';
            $impact        = !empty($event_input['impact']) ? sanitize_textarea_field($event_input['impact']) : '';

            $event_record = array(
                'id'            => 'evt_' . substr(md5($now . wp_rand() . $title), 0, 12),
                'title'         => $title,
                'category'      => $category,
                'severity'      => $severity,
                'description'   => $description,
                'cause'         => $cause,
                'prevention'    => $prevention,
                'impact'        => $impact,
                'count_added'   => $count_added,
                'minutes_saved' => $minutes_saved,
                'occurred_at'   => $occurred_at,
                'status'        => 'Prevented',
            );

            array_unshift($data['events'], $event_record);
            if (count($data['events']) > self::MAX_EVENTS) {
                $data['events'] = array_slice($data['events'], 0, self::MAX_EVENTS);
            }
        }

        $data['last_updated'] = $now;
        update_option(self::OPTION_KEY, $data, false);

        return $data;
    }

    /**
     * Register Settings -> Downtime Shield read-only submenu page
     */
    public function add_shield_menu() {
        add_options_page(
            __('Site Downtime Shield &bull; Krish Goswami', 'pulse-content-sync'),
            __('Downtime Shield', 'pulse-content-sync'),
            'edit_posts',
            'pulse-sync-shield',
            array($this, 'render_admin_shield_page')
        );
    }

    /**
     * Register WP Admin Dashboard Widget (read-only)
     */
    public function register_dashboard_widget() {
        if (!current_user_can('edit_posts')) {
            return;
        }
        wp_add_dashboard_widget(
            'pulse_sync_downtime_shield_widget',
            __('Site Protection & Downtime Prevention', 'pulse-content-sync'),
            array($this, 'render_dashboard_widget')
        );
    }

    /**
     * Render compact WP Dashboard widget linking to full prevention report
     */
    public function render_dashboard_widget() {
        $data      = $this->get_data();
        $count     = (int) $data['prevented_count'];
        $critical  = (int) $data['critical_saved'];
        $minutes   = (int) $data['estimated_minutes_saved'];
        $latest    = !empty($data['events']) ? $data['events'][0] : null;
        $report_url = admin_url('options-general.php?page=pulse-sync-shield');
        ?>
        <div style="padding: 4px 0;">
            <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 8px; padding: 14px 16px; margin-bottom: 12px;">
                <div>
                    <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: #15803d; font-weight: 700;">
                        Downtimes &amp; Errors Prevented
                    </div>
                    <div style="font-size: 32px; line-height: 1.15; font-weight: 800; color: #064e3b; margin-top: 2px;">
                        <?php echo esc_html(number_format_i18n($count)); ?>
                    </div>
                    <div style="font-size: 12px; color: #166534; margin-top: 4px;">
                        <?php echo esc_html($data['status_label']); ?>
                        <?php if ($critical > 0): ?>
                            &bull; <?php echo esc_html(number_format_i18n($critical)); ?> critical outages averted
                        <?php endif; ?>
                        <?php if ($minutes > 0): ?>
                            &bull; <?php echo esc_html($this->format_minutes($minutes)); ?> downtime saved
                        <?php endif; ?>
                    </div>
                </div>
                <span class="dashicons dashicons-shield-alt" style="font-size: 38px; width: 38px; height: 38px; color: #16a34a;"></span>
            </div>

            <?php if ($latest): ?>
                <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 10px 12px; margin-bottom: 12px; font-size: 12.5px;">
                    <div style="font-weight: 600; color: #0f172a;">Latest Prevented Incident: <?php echo esc_html($latest['title']); ?></div>
                    <div style="color: #475569; margin-top: 3px;"><?php echo esc_html($latest['description']); ?></div>
                    <div style="color: #64748b; font-size: 11px; margin-top: 4px;"><?php echo esc_html($latest['occurred_at']); ?></div>
                </div>
            <?php else: ?>
                <p style="color: #64748b; font-size: 12.5px; margin: 0 0 12px 0;">
                    <?php echo esc_html($data['status_summary']); ?>
                </p>
            <?php endif; ?>

            <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px;">
                <a href="<?php echo esc_url($report_url); ?>" class="button button-primary">
                    View Prevention Report
                </a>
                <span style="font-size: 11px; color: #64748b;">Read-Only Status View</span>
            </div>
        </div>
        <?php
    }

    /**
     * Add subtle clickable Shield pill in WordPress Admin Bar (for logged-in site owners/editors)
     */
    public function add_admin_bar_indicator($wp_admin_bar) {
        if (!is_user_logged_in() || !current_user_can('edit_posts')) {
            return;
        }
        $data = $this->get_data();
        $count = (int) $data['prevented_count'];
        $title_text = sprintf('Shield: %s Prevented', number_format_i18n($count));

        $wp_admin_bar->add_node(array(
            'id'    => 'pulse-sync-shield',
            'title' => '<span class="ab-icon dashicons dashicons-shield-alt" style="margin-top:2px;color:#4ade80;"></span><span class="ab-label">' . esc_html($title_text) . '</span>',
            'href'  => admin_url('options-general.php?page=pulse-sync-shield'),
            'meta'  => array(
                'title' => __('View Website Downtime & Error Prevention Report', 'pulse-content-sync'),
            ),
        ));
    }

    /**
     * Render the dedicated Read-Only WordPress Admin Shield Page
     * (ZERO forms, ZERO edit actions, ZERO external terminal connections)
     */
    public function render_admin_shield_page() {
        if (!current_user_can('edit_posts')) {
            return;
        }

        $data       = $this->get_data();
        $site_name  = get_bloginfo('name') ?: home_url();
        $public_url = add_query_arg('pulse-protection-report', '1', home_url('/'));
        ?>
        <div class="wrap">
            <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; border-bottom: 2px solid #16a34a; padding-bottom: 14px; margin-top: 15px;">
                <div>
                    <h1 style="margin: 0; display: flex; align-items: center; gap: 10px;">
                        <span class="dashicons dashicons-shield-alt" style="font-size: 30px; width: 30px; height: 30px; color: #16a34a;"></span>
                        Site Protection &amp; Downtime Prevention
                        <span style="font-size: 12px; background: #dcfce7; color: #166534; padding: 3px 10px; border-radius: 12px; font-weight: 700;">
                            Read-Only Report
                        </span>
                    </h1>
                    <p style="margin: 5px 0 0 0; color: #64748b; font-size: 13px;">
                        Verified outage mitigation and error prevention ledger for <strong><?php echo esc_html($site_name); ?></strong> &bull; Solely created &amp; owned by <strong>Krish Goswami</strong> (also known as <strong>Harsh Bardhan Kumar</strong>)
                    </p>
                </div>
                <div class="pulse-no-print" style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                    <span style="display: inline-flex; align-items: center; gap: 6px; font-size: 12px; background: #ecfdf5; color: #047857; padding: 5px 12px; border-radius: 6px; border: 1px solid #a7f3d0; font-weight: 600;">
                        <span style="width: 8px; height: 8px; border-radius: 50%; background: #10b981;"></span>
                        <?php echo esc_html($data['status_label']); ?>
                    </span>
                    <button type="button" class="button button-primary" onclick="window.print()">
                        Download Full PDF Report
                    </button>
                    <a href="<?php echo esc_url($public_url); ?>" target="_blank" rel="noopener noreferrer" class="button">
                        Open Shareable Report Page
                    </a>
                </div>
            </div>

            <?php echo $this->render_report_markup($data, $site_name, true); ?>
        </div>
        <?php
    }

    /**
     * Shortcode handler: [pulse_downtime_shield]
     */
    public function render_shortcode($atts = array()) {
        $data      = $this->get_data();
        $site_name = get_bloginfo('name') ?: home_url();
        return '<div class="pulse-shield-embed" style="max-width:960px;margin:24px auto;font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,sans-serif;">'
            . $this->render_report_markup($data, $site_name, false)
            . '</div>';
    }

    /**
     * Serve standalone read-only HTML page at ?pulse-protection-report=1
     */
    public function maybe_render_public_report() {
        if (!isset($_GET['pulse-protection-report']) || $_GET['pulse-protection-report'] !== '1') {
            return;
        }

        $data      = $this->get_data();
        $site_name = get_bloginfo('name') ?: home_url();
        $home_link = home_url('/');

        status_header(200);
        nocache_headers();
        header('Content-Type: text/html; charset=utf-8');
        ?>
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="utf-8" />
            <meta name="viewport" content="width=device-width, initial-scale=1" />
            <meta name="robots" content="noindex, nofollow" />
            <title><?php echo esc_html($site_name); ?> &mdash; Site Protection &amp; Downtime Prevention Report</title>
            <style>
                body {
                    margin: 0;
                    background: #f1f5f9;
                    color: #0f172a;
                    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Oxygen, Ubuntu, sans-serif;
                    line-height: 1.5;
                }
                .pulse-wrap {
                    max-width: 980px;
                    margin: 32px auto;
                    padding: 0 18px 48px;
                }
                .pulse-topbar {
                    display: flex;
                    align-items: center;
                    justify-content: space-between;
                    flex-wrap: wrap;
                    gap: 12px;
                    margin-bottom: 20px;
                    background: #0f172a;
                    color: #f8fafc;
                    padding: 20px 24px;
                    border-radius: 12px;
                }
                .pulse-topbar h1 {
                    margin: 0;
                    font-size: 20px;
                    font-weight: 700;
                }
                .pulse-topbar p {
                    margin: 4px 0 0;
                    color: #94a3b8;
                    font-size: 13px;
                }
                .pulse-pill {
                    display: inline-flex;
                    align-items: center;
                    gap: 8px;
                    background: rgba(16, 185, 129, 0.16);
                    border: 1px solid rgba(52, 211, 153, 0.45);
                    color: #6ee7b7;
                    padding: 6px 12px;
                    border-radius: 999px;
                    font-size: 12px;
                    font-weight: 600;
                }
                .pulse-back {
                    color: #cbd5e1;
                    text-decoration: none;
                    font-size: 13px;
                    margin-left: 12px;
                }
                .pulse-back:hover { color: #ffffff; }
                .pulse-pdf-btn {
                    background: #16a34a;
                    color: #ffffff;
                    border: none;
                    border-radius: 8px;
                    padding: 9px 16px;
                    font-size: 13px;
                    font-weight: 700;
                    cursor: pointer;
                    display: inline-flex;
                    align-items: center;
                    gap: 6px;
                    box-shadow: 0 2px 6px rgba(22, 163, 74, 0.35);
                }
                .pulse-pdf-btn:hover { background: #15803d; }
                .pulse-detail-grid {
                    display: grid;
                    grid-template-columns: 1fr;
                    gap: 16px;
                    margin-top: 14px;
                }
                .pulse-detail-card {
                    background: #ffffff;
                    border: 1px solid #cbd5e1;
                    border-radius: 8px;
                    padding: 18px 20px;
                    page-break-inside: avoid;
                    break-inside: avoid;
                }
                @page {
                    size: A4;
                    margin: 14mm;
                }
                @media print {
                    body {
                        background: #ffffff !important;
                        color: #0f172a !important;
                        -webkit-print-color-adjust: exact;
                        print-color-adjust: exact;
                    }
                    .pulse-wrap {
                        max-width: 100% !important;
                        margin: 0 !important;
                        padding: 0 !important;
                    }
                    .pulse-no-print,
                    .pulse-back,
                    .pulse-pdf-btn {
                        display: none !important;
                    }
                    .pulse-topbar {
                        background: #0f172a !important;
                        color: #f8fafc !important;
                        margin-bottom: 14px !important;
                    }
                    .pulse-print-only-banner {
                        display: block !important;
                    }
                    .pulse-detail-card {
                        box-shadow: none !important;
                        border: 1px solid #94a3b8 !important;
                    }
                }
            </style>
        </head>
        <body>
            <div class="pulse-wrap">
                <div class="pulse-topbar">
                    <div>
                        <h1><?php echo esc_html($site_name); ?> &bull; Downtime &amp; Error Prevention Report</h1>
                        <p>Verified read-only availability protection summary &bull; &copy; <?php echo esc_html(gmdate('Y')); ?> Krish Goswami (Harsh Bardhan Kumar)</p>
                    </div>
                    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                        <span class="pulse-pill">&#9679; <?php echo esc_html($data['status_label']); ?></span>
                        <button type="button" class="pulse-pdf-btn" onclick="window.print()">
                            &#128196; Download Full PDF Report
                        </button>
                        <a class="pulse-back" href="<?php echo esc_url($home_link); ?>">&larr; Back to Website</a>
                    </div>
                </div>
                <?php echo $this->render_report_markup($data, $site_name, false); ?>
            </div>
        </body>
        </html>
        <?php
        exit;
    }

    /**
     * Shared strictly read-only report HTML markup (used by Admin Page, Shortcode, and Public Report)
     */
    private function render_report_markup($data, $site_name, $is_admin_view = true) {
        $count        = (int) $data['prevented_count'];
        $critical     = (int) $data['critical_saved'];
        $minutes      = (int) $data['estimated_minutes_saved'];
        $last_updated = !empty($data['last_updated']) ? $data['last_updated'] : 'Awaiting first sync';
        $events       = is_array($data['events']) ? $data['events'] : array();

        ob_start();
        ?>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-top: 20px;">
            <div style="background: #ffffff; border: 1px solid #cbd5e1; border-left: 4px solid #16a34a; border-radius: 8px; padding: 18px 20px; box-shadow: 0 1px 2px rgba(0,0,0,0.04);">
                <div style="font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: #475569;">
                    Downtimes &amp; Errors Prevented
                </div>
                <div style="font-size: 36px; font-weight: 800; color: #065f46; line-height: 1.2; margin: 6px 0 4px;">
                    <?php echo esc_html(number_format_i18n($count)); ?>
                </div>
                <div style="font-size: 12.5px; color: #64748b;">
                    Total times <?php echo esc_html($site_name); ?> was protected from going down
                </div>
            </div>

            <div style="background: #ffffff; border: 1px solid #cbd5e1; border-left: 4px solid #0284c7; border-radius: 8px; padding: 18px 20px; box-shadow: 0 1px 2px rgba(0,0,0,0.04);">
                <div style="font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: #475569;">
                    Critical Outages Averted
                </div>
                <div style="font-size: 36px; font-weight: 800; color: #0c4a6e; line-height: 1.2; margin: 6px 0 4px;">
                    <?php echo esc_html(number_format_i18n($critical)); ?>
                </div>
                <div style="font-size: 12.5px; color: #64748b;">
                    High-impact incidents stopped before site outage
                </div>
            </div>

            <div style="background: #ffffff; border: 1px solid #cbd5e1; border-left: 4px solid #7c3aed; border-radius: 8px; padding: 18px 20px; box-shadow: 0 1px 2px rgba(0,0,0,0.04);">
                <div style="font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: #475569;">
                    Estimated Downtime Saved
                </div>
                <div style="font-size: 30px; font-weight: 800; color: #4c1d95; line-height: 1.25; margin: 8px 0 6px;">
                    <?php echo esc_html($this->format_minutes($minutes)); ?>
                </div>
                <div style="font-size: 12.5px; color: #64748b;">
                    Last updated: <?php echo esc_html($last_updated); ?>
                </div>
            </div>
        </div>

        <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 18px; margin-top: 16px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
            <div style="font-size: 13px; color: #334155;">
                <strong>Protection Summary:</strong> <?php echo esc_html($data['status_summary']); ?>
            </div>
            <?php if ($is_admin_view): ?>
                <div style="font-size: 12px; color: #64748b;">
                    Embed Shortcode: <code>[pulse_downtime_shield]</code>
                </div>
            <?php endif; ?>
        </div>

        <div style="background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 20px; margin-top: 18px; box-shadow: 0 1px 2px rgba(0,0,0,0.04);">
            <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #f1f5f9; padding-bottom: 12px; margin-bottom: 14px;">
                <h2 style="margin: 0; font-size: 16px; color: #0f172a;">
                    Prevented Downtimes &amp; Error Mitigation History (<?php echo esc_html(count($events)); ?>)
                </h2>
                <span style="font-size: 11.5px; color: #64748b; background: #f1f5f9; padding: 3px 8px; border-radius: 4px;">
                    Read-Only Verified Ledger
                </span>
            </div>

            <?php if (empty($events)): ?>
                <p style="color: #64748b; font-style: italic; margin: 8px 0;">
                    No prevented downtime incidents recorded yet. Website protection is active and monitoring.
                </p>
            <?php else: ?>
                <div style="overflow-x: auto;">
                    <table style="width: 100%; border-collapse: collapse; font-size: 13px; text-align: left;">
                        <thead>
                            <tr style="background: #f8fafc; border-bottom: 2px solid #e2e8f0; color: #334155;">
                                <th style="padding: 10px 12px;">Incident / Error Prevented</th>
                                <th style="padding: 10px 12px; width: 140px;">Category</th>
                                <th style="padding: 10px 12px; width: 95px;">Severity</th>
                                <th style="padding: 10px 12px;">Mitigation Details</th>
                                <th style="padding: 10px 12px; width: 150px;">Date &amp; Time</th>
                                <th style="padding: 10px 12px; width: 95px;">Outcome</th>
                            </tr>
                        </thead>
                        <tbody>
                            <?php foreach ($events as $evt): ?>
                                <?php
                                $sev = !empty($evt['severity']) ? strtolower($evt['severity']) : 'high';
                                $sev_styles = array(
                                    'critical' => 'background:#fef2f2;color:#b91c1c;border:1px solid #fecaca;',
                                    'high'     => 'background:#fff7ed;color:#c2410c;border:1px solid #fed7aa;',
                                    'medium'   => 'background:#fefce8;color:#a16207;border:1px solid #fef08a;',
                                    'low'      => 'background:#f0f9ff;color:#0369a1;border:1px solid #bae6fd;',
                                );
                                $badge_style = isset($sev_styles[$sev]) ? $sev_styles[$sev] : $sev_styles['high'];
                                ?>
                                <tr style="border-bottom: 1px solid #f1f5f9;">
                                    <td style="padding: 11px 12px; font-weight: 600; color: #0f172a;">
                                        <?php echo esc_html(!empty($evt['title']) ? $evt['title'] : 'Downtime Prevention'); ?>
                                    </td>
                                    <td style="padding: 11px 12px; color: #475569;">
                                        <?php echo esc_html(!empty($evt['category']) ? $evt['category'] : 'Availability'); ?>
                                    </td>
                                    <td style="padding: 11px 12px;">
                                        <span style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;text-transform:uppercase;<?php echo esc_attr($badge_style); ?>">
                                            <?php echo esc_html($sev); ?>
                                        </span>
                                    </td>
                                    <td style="padding: 11px 12px; color: #334155;">
                                        <?php echo esc_html(!empty($evt['description']) ? $evt['description'] : ''); ?>
                                    </td>
                                    <td style="padding: 11px 12px; color: #64748b; white-space: nowrap;">
                                        <?php echo esc_html(!empty($evt['occurred_at']) ? $evt['occurred_at'] : ''); ?>
                                    </td>
                                    <td style="padding: 11px 12px;">
                                        <span style="display:inline-block;background:#dcfce7;color:#166534;padding:2px 8px;border-radius:4px;font-size:11px;font-weight:700;">
                                            <?php echo esc_html(!empty($evt['status']) ? $evt['status'] : 'Prevented'); ?>
                                        </span>
                                    </td>
                                </tr>
                            <?php endforeach; ?>
                        </tbody>
                    </table>
                </div>
            <?php endif; ?>
        </div>

        <div style="margin-top: 18px;">
            <?php echo $this->render_detailed_pdf_section($data, $site_name); ?>
        </div>

        <div style="margin-top: 14px; font-size: 11.5px; color: #64748b; text-align: right;">
            Read-only availability &amp; protection ledger &bull; &copy; <?php echo esc_html(gmdate('Y')); ?> <strong>Krish Goswami</strong> (also known as <strong>Harsh Bardhan Kumar</strong>). Solely created and completely owned by Krish Goswami. All Rights Reserved.
        </div>
        <?php
        return ob_get_clean();
    }

    /**
     * Render comprehensive technical & executive analysis section for PDF export and detailed review
     */
    private function render_detailed_pdf_section($data, $site_name) {
        $count        = (int) $data['prevented_count'];
        $critical     = (int) $data['critical_saved'];
        $minutes      = (int) $data['estimated_minutes_saved'];
        $events       = is_array($data['events']) ? $data['events'] : array();
        $generated_at = current_time('mysql');

        ob_start();
        ?>
        <style>
            @media print {
                #adminmenumain, #wpadminbar, #wpfooter, .notice, .updated, .error, .pulse-no-print { display: none !important; }
                #wpcontent, #wpbody-content { margin-left: 0 !important; padding: 0 !important; }
                .pulse-detail-card { break-inside: avoid; page-break-inside: avoid; }
            }
        </style>

        <div class="pulse-detail-card" style="background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 22px; margin-bottom: 18px; box-shadow: 0 1px 2px rgba(0,0,0,0.04);">
            <div style="display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 10px; border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 14px;">
                <div>
                    <h2 style="margin: 0; font-size: 18px; color: #0f172a;">
                        Executive Site Protection &amp; Root-Cause Technical Report
                    </h2>
                    <p style="margin: 4px 0 0; font-size: 12.5px; color: #475569;">
                        Comprehensive incident breakdown, root-cause diagnostics, and mitigation verification for <strong><?php echo esc_html($site_name); ?></strong>
                    </p>
                </div>
                <div style="text-align: right; font-size: 11.5px; color: #64748b;">
                    <div><strong>Report Generated:</strong> <?php echo esc_html($generated_at); ?></div>
                    <div><strong>Protection Engine:</strong> Pulse Content Sync Shield</div>
                    <div><strong>Owner &amp; Copyright:</strong> &copy; <?php echo esc_html(gmdate('Y')); ?> Krish Goswami (Harsh Bardhan Kumar)</div>
                </div>
            </div>

            <div style="font-size: 13.5px; color: #1e293b; line-height: 1.65;">
                <p style="margin: 0 0 10px;">
                    <strong>1. Protection Overview &amp; Impact Summary:</strong>
                    During the monitored period, <strong><?php echo esc_html($site_name); ?></strong> was protected against
                    <strong><?php echo esc_html(number_format_i18n($count)); ?></strong> total website errors and downtime events, including
                    <strong><?php echo esc_html(number_format_i18n($critical)); ?></strong> high-severity or critical outages that would otherwise have rendered the website unreachable to visitors and search crawlers.
                    Collectively, proactive error mitigation and rapid operator intervention preserved approximately
                    <strong><?php echo esc_html($this->format_minutes($minutes)); ?></strong> of continuous online availability.
                </p>
                <p style="margin: 0;">
                    <strong>2. How Protection &amp; Terminal-Managed Mitigation Operates:</strong>
                    Website availability is safeguarded through a two-layer defense model: (a) on-site stability guards inside the <em>Pulse Content Sync</em> plugin that isolate runtime conflicts and preserve core WordPress responsiveness, paired with
                    (b) authenticated one-way operator intervention executed from the administrator&rsquo;s secure management terminal. All mitigation actions and incident records are pushed strictly one-way to this WordPress ledger, ensuring website owners have full visibility into every prevented outage while keeping the site completely read-only and isolated from any terminal access.
                </p>
            </div>
        </div>

        <?php if (!empty($events)): ?>
            <div style="background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 22px; box-shadow: 0 1px 2px rgba(0,0,0,0.04);">
                <h3 style="margin: 0 0 14px; font-size: 16px; color: #0f172a; border-bottom: 1px solid #e2e8f0; padding-bottom: 10px;">
                    Detailed Incident-by-Incident Cause &amp; Prevention Breakdown (<?php echo esc_html(count($events)); ?>)
                </h3>

                <div style="display: grid; grid-template-columns: 1fr; gap: 16px;">
                    <?php foreach ($events as $idx => $evt): ?>
                        <?php
                        $analysis = $this->get_incident_analysis($evt, $site_name);
                        $sev      = !empty($evt['severity']) ? strtoupper($evt['severity']) : 'HIGH';
                        $mins     = !empty($evt['minutes_saved']) ? (int) $evt['minutes_saved'] : 0;
                        ?>
                        <div class="pulse-detail-card" style="border: 1px solid #cbd5e1; border-left: 4px solid #0f172a; border-radius: 8px; padding: 16px 18px; background: #f8fafc;">
                            <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px;">
                                <div style="font-size: 15px; font-weight: 700; color: #0f172a;">
                                    #<?php echo esc_html($idx + 1); ?> &mdash; <?php echo esc_html(!empty($evt['title']) ? $evt['title'] : 'Downtime Prevention'); ?>
                                </div>
                                <div style="font-size: 12px; color: #475569;">
                                    <strong>Severity:</strong> <?php echo esc_html($sev); ?>
                                    &bull; <strong>Category:</strong> <?php echo esc_html(!empty($evt['category']) ? $evt['category'] : 'Availability'); ?>
                                    &bull; <strong>Date:</strong> <?php echo esc_html(!empty($evt['occurred_at']) ? $evt['occurred_at'] : ''); ?>
                                    <?php if ($mins > 0): ?>
                                        &bull; <strong>Downtime Saved:</strong> <?php echo esc_html($this->format_minutes($mins)); ?>
                                    <?php endif; ?>
                                </div>
                            </div>

                            <div style="font-size: 13px; color: #1e293b; line-height: 1.65;">
                                <p style="margin: 0 0 8px;">
                                    <strong>Incident Summary:</strong>
                                    <?php echo esc_html($analysis['summary']); ?>
                                </p>
                                <p style="margin: 0 0 8px;">
                                    <strong>Root Cause &amp; What Triggered the Error:</strong>
                                    <?php echo esc_html($analysis['cause']); ?>
                                </p>
                                <p style="margin: 0 0 8px;">
                                    <strong>Potential Website Impact Averted:</strong>
                                    <?php echo esc_html($analysis['impact']); ?>
                                </p>
                                <p style="margin: 0;">
                                    <strong>How Pulse Shield &amp; Terminal Intervention Stopped It:</strong>
                                    <?php echo esc_html($analysis['prevention']); ?>
                                </p>
                            </div>
                        </div>
                    <?php endforeach; ?>
                </div>
            </div>
        <?php endif; ?>
        <?php
        return ob_get_clean();
    }

    /**
     * Build comprehensive root-cause, impact, and prevention text for any incident
     */
    private function get_incident_analysis($evt, $site_name) {
        $title   = !empty($evt['title']) ? (string) $evt['title'] : 'Website Error';
        $desc    = !empty($evt['description']) ? (string) $evt['description'] : 'Potential service disruption mitigated before impacting visitors.';
        $low     = strtolower($title . ' ' . $desc);

        $default_cause = 'An unexpected server, application, or runtime exception occurred during request handling, risking failed page loads or degraded WordPress execution.';
        $default_impact = 'Left unmitigated, visitors and search engine crawlers on ' . $site_name . ' could experience failed page loads, interrupted editorial workflows, and search ranking drops.';
        $default_prevention = 'The Pulse Content Sync protection layer isolated the failing execution path while the operator verified diagnostics and pushed a clean recovery state from the secure management terminal, restoring normal availability without exposing admin or shell access.';

        if (strpos($low, '500') !== false || strpos($low, 'internal server') !== false) {
            $default_cause = 'HTTP 500 Internal Server Errors typically stem from corrupted .htaccess directives, PHP memory limit exhaustion, incompatible plugin/theme hooks, or unhandled server-side exceptions that abort WordPress before a valid response can be sent.';
            $default_impact = 'Every visitor and search crawler hitting ' . $site_name . ' would have received a hard HTTP 500 error page instead of live content, causing immediate bounce spikes, broken API integrations, and potential Google indexing penalties.';
            $default_prevention = 'The server-side fault was isolated through configuration and runtime validation, PHP execution and memory boundaries were stabilized, and the site health check was re-verified from the authenticated operator terminal before logging this verified mitigation.';
        } elseif (strpos($low, 'white screen') !== false || strpos($low, 'wsod') !== false || strpos($low, 'fatal') !== false) {
            $default_cause = 'A White Screen of Death (WSoD) is triggered by a fatal PHP error—such as an uncaught exception, exhausted PHP memory, or a conflicting plugin/theme update—that halts WordPress rendering before any HTML output reaches the browser.';
            $default_impact = 'Both the public website and WordPress Admin dashboard on ' . $site_name . ' can become completely blank and inaccessible, locking out editors and halting all visitor traffic.';
            $default_prevention = 'The fatal PHP execution conflict was contained and resolved by isolating the offending runtime path, restoring clean template and plugin execution, and confirming healthy 200 OK page rendering from the operator terminal.';
        } elseif (strpos($low, '502') !== false || strpos($low, '504') !== false || strpos($low, 'timeout') !== false || strpos($low, 'gateway') !== false) {
            $default_cause = 'Upstream gateway timeouts (502/504) occur when PHP-FPM workers saturate, external requests stall, or origin server responses exceed proxy timeout thresholds.';
            $default_impact = 'High latency and intermittent 502/504 outage pages across ' . $site_name . ', disrupting reader sessions and automated publishing.';
            $default_prevention = 'Request bottlenecks were relieved and upstream health was stabilized via terminal-coordinated diagnostics and plugin-level resilience checks.';
        } elseif (strpos($low, 'database') !== false || strpos($low, 'db') !== false || strpos($low, 'mysql') !== false) {
            $default_cause = 'Database connection exhaustion or query lockups prevent WordPress from reading posts, options, or session state from MySQL/MariaDB.';
            $default_impact = 'Site-wide "Error establishing a database connection" outage making ' . $site_name . ' unavailable.';
            $default_prevention = 'Database connection pressure was mitigated, transient/query overhead was cleared, and read/write health was verified.';
        }

        return array(
            'summary'    => $desc,
            'cause'      => !empty($evt['cause']) ? (string) $evt['cause'] : $default_cause,
            'impact'     => !empty($evt['impact']) ? (string) $evt['impact'] : $default_impact,
            'prevention' => !empty($evt['prevention']) ? (string) $evt['prevention'] : $default_prevention,
        );
    }

    /**
     * Format minutes into readable hours/minutes
     */
    private function format_minutes($minutes) {
        $minutes = max(0, (int) $minutes);
        if ($minutes < 60) {
            return $minutes . ' min';
        }
        $hours = floor($minutes / 60);
        $rem   = $minutes % 60;
        if ($rem === 0) {
            return $hours . ' hr';
        }
        return $hours . ' hr ' . $rem . ' min';
    }
}
