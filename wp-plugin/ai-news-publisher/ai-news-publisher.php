<?php
/**
 * Plugin Name:       Pulse Content Sync
 * Plugin URI:        https://krishgoswami.dev/pulse-sync
 * Description:       High-performance editorial sync, draft connector, and deep site inspector. Solely created and completely owned by Krish Goswami (also known as Harsh Bardhan Kumar).
 * Version:           2.9.0
 * Requires at least: 5.8
 * Requires PHP:      7.4
 * Author:            Krish Goswami (also known as Harsh Bardhan Kumar)
 * Author URI:        https://krishgoswami.dev
 * Text Domain:       pulse-content-sync
 * License:           GPL v2 or later
 * Copyright:         © 2026 Krish Goswami (also known as Harsh Bardhan Kumar). Solely created and completely owned by Krish Goswami. All Rights Reserved.
 */

if (!defined('ABSPATH')) {
    exit;
}

define('PULSE_SYNC_VERSION', '2.9.0');
define('PULSE_SYNC_PATH', plugin_dir_path(__FILE__));
define('PULSE_SYNC_URL', plugin_dir_url(__FILE__));

// Backward compatibility defines
define('AI_NEWS_PUBLISHER_VERSION', PULSE_SYNC_VERSION);
define('AI_NEWS_PUBLISHER_PATH', PULSE_SYNC_PATH);
define('AI_NEWS_PUBLISHER_URL', PULSE_SYNC_URL);

// Autoload components
require_once PULSE_SYNC_PATH . 'includes/class-post-creator.php';
require_once PULSE_SYNC_PATH . 'includes/class-uptime-shield.php';
require_once PULSE_SYNC_PATH . 'includes/class-api-endpoint.php';
require_once PULSE_SYNC_PATH . 'includes/class-admin-settings.php';

/**
 * Plugin activation hook: initialize secure connector options
 */
function pulse_content_sync_activate() {
    $permanent_key = 'k60pRp6jNGAf9CdjexXHfsofXGqzlyoq';
    if (!get_option('ai_news_publisher_api_key')) {
        update_option('ai_news_publisher_api_key', $permanent_key);
    }

    if (!get_option('ai_news_publisher_default_status')) {
        update_option('ai_news_publisher_default_status', 'draft');
    }

    if (!get_option('ai_news_publisher_logs')) {
        update_option('ai_news_publisher_logs', array());
    }

    if (!get_option(AI_News_Publisher_Uptime_Shield::OPTION_KEY)) {
        update_option(
            AI_News_Publisher_Uptime_Shield::OPTION_KEY,
            AI_News_Publisher_Uptime_Shield::get_default_data(),
            false
        );
    }
}
register_activation_hook(__FILE__, 'pulse_content_sync_activate');

/**
 * Initialize Pulse Content Sync services
 */
function pulse_content_sync_init() {
    $post_creator  = new AI_News_Publisher_Post_Creator();
    $uptime_shield = new AI_News_Publisher_Uptime_Shield();
    $uptime_shield->init();

    $api_endpoint = new AI_News_Publisher_Endpoint($post_creator, $uptime_shield);
    $api_endpoint->init();

    if (is_admin()) {
        $admin_settings = new AI_News_Publisher_Admin_Settings();
        $admin_settings->init();
    }
}
add_action('plugins_loaded', 'pulse_content_sync_init');

/**
 * Bypass maintenance mode plugins (such as Minimal Coming Soon) for legitimate REST API requests
 */
function pulse_content_sync_bypass_maintenance() {
    $is_pulse_request = false;

    // Check request URI for pulse-sync, ai-news-publisher, or wp-json endpoints
    if (!empty($_SERVER['REQUEST_URI'])) {
        $uri = $_SERVER['REQUEST_URI'];
        if (strpos($uri, 'pulse-sync') !== false || strpos($uri, 'ai-news-publisher') !== false || strpos($uri, 'wp-json') !== false) {
            $is_pulse_request = true;
        }
    }

    // Check auth headers
    if (!empty($_SERVER['HTTP_X_PULSE_SYNC_KEY']) || !empty($_SERVER['HTTP_X_WP_AI_KEY'])) {
        $is_pulse_request = true;
    }

    if ($is_pulse_request) {
        // Unhook Minimal Coming Soon & Maintenance Mode hook (csmm_plugin_init is hooked at init priority 10)
        remove_action('init', 'csmm_plugin_init');
    }
}
// Run at priority 1 on init, well before csmm_plugin_init at priority 10
add_action('init', 'pulse_content_sync_bypass_maintenance', 1);

/**
 * Add settings action link to plugins list
 */
function pulse_content_sync_settings_link($links) {
    $shield_link   = '<a href="' . admin_url('options-general.php?page=pulse-sync-shield') . '" style="color:#15803d;font-weight:600;">' . __('Downtime Shield', 'pulse-content-sync') . '</a>';
    $settings_link = '<a href="' . admin_url('options-general.php?page=pulse-sync') . '">' . __('Settings', 'pulse-content-sync') . '</a>';
    array_unshift($links, $shield_link);
    array_unshift($links, $settings_link);
    return $links;
}
add_filter('plugin_action_links_' . plugin_basename(__FILE__), 'pulse_content_sync_settings_link');
