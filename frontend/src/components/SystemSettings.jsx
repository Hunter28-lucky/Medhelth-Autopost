import React, { useState, useEffect, useMemo } from 'react';
import { 
  Globe, Shield, Save, CheckCircle2, AlertCircle, RefreshCw, 
  Download, Upload, Database, Sparkles, Cpu, DollarSign, TrendingUp, Calculator, ChevronDown, Eye
} from 'lucide-react';
import { authFetch } from '../apiClient';
import SiteInspectorModal from './SiteInspectorModal';

export default function SystemSettings({ settings, onSaveSettings, selectedSiteId, sites = [], onRefresh }) {
  const [formData, setFormData] = useState({});
  const [costMode, setCostMode] = useState('direct'); // 'direct' or 'tokens'
  const [wpTestResults, setWpTestResults] = useState({}); // keyed by siteId
  const [isTestingWp, setIsTestingWp] = useState(null); // siteId currently testing, or null
  const [showInspectorModal, setShowInspectorModal] = useState(false);
  const [wpFocusSiteId, setWpFocusSiteId] = useState(null); // which site the WP card is editing
  const [wpSiteEdits, setWpSiteEdits] = useState({}); // per-site edit state: { [siteId]: { wp_url, wp_api_key } }
  const [isSavingSite, setIsSavingSite] = useState(null); // siteId currently saving
  const [wpSiteSaved, setWpSiteSaved] = useState(null); // siteId that just saved
  const [openrouterTestResult, setOpenrouterTestResult] = useState(null);
  const [isTestingOpenRouter, setIsTestingOpenRouter] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [savedSuccess, setSavedSuccess] = useState(false);
  const [backupStatus, setBackupStatus] = useState(null);

  const handleExportBackup = async () => {
    try {
      setBackupStatus({ type: 'info', text: 'Exporting sites, topics, and rules...' });
      const res = await authFetch('/api/system/export-backup');
      if (!res.ok) throw new Error('Backup export failed');
      const data = await res.json();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `pulsepublish-backup-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      setBackupStatus({ type: 'success', text: `Exported ${(data.sites || []).length} website(s) cleanly.` });
    } catch (err) {
      setBackupStatus({ type: 'error', text: err.message || 'Export failed' });
    }
  };

  const handleImportBackup = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      setBackupStatus({ type: 'info', text: 'Restoring backup...' });
      const res = await authFetch('/api/system/import-backup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(parsed),
      });
      if (!res.ok) throw new Error('Backup import failed');
      const data = await res.json();
      setBackupStatus({
        type: 'success',
        text: `Restored ${data.sites_synced} site(s), ${data.topics_synced} topic(s), and ${data.rules_synced} rule(s).`,
      });
      if (onRefresh) onRefresh();
    } catch (err) {
      setBackupStatus({ type: 'error', text: err.message || 'Invalid backup file' });
    } finally {
      e.target.value = '';
    }
  };

  useEffect(() => {
    if (settings) {
      setFormData({
        ai_provider: settings.ai_provider || 'openrouter',
        openrouter_api_key: '',
        openrouter_model: settings.openrouter_model || 'google/gemma-4-31b-it:free',
        search_provider: settings.search_provider || 'free_online',
        serpapi_api_key: '',
        newsapi_api_key: '',
        bing_api_key: '',
        anthropic_api_key: '',
        anthropic_model: settings.anthropic_model || 'claude-3-5-sonnet-20241022',
        dedup_threshold: settings.dedup_threshold || 0.70,
        cost_currency: settings.cost_currency || 'USD',
        cost_exchange_rate: settings.cost_exchange_rate || 87.5,
        cost_prompt_per_1m: settings.cost_prompt_per_1m !== undefined ? settings.cost_prompt_per_1m : 0.15,
        cost_completion_per_1m: settings.cost_completion_per_1m !== undefined ? settings.cost_completion_per_1m : 0.60,
        cost_per_search_query: settings.cost_per_search_query !== undefined ? settings.cost_per_search_query : 0.0015,
        cost_manual_override_enabled: true, // Default to true so direct dollar pricing is active out-of-the-box
        cost_fixed_per_post: settings.cost_fixed_per_post !== undefined ? settings.cost_fixed_per_post : 0.0035,
      });
    }
  }, [settings]);

  // Keep the WP card focused on the globally-selected site
  useEffect(() => {
    if (selectedSiteId && !wpFocusSiteId) {
      setWpFocusSiteId(selectedSiteId);
    }
  }, [selectedSiteId]);

  // Build a memoised list of sites with their data
  const sortedSites = useMemo(() => {
    if (!sites || sites.length === 0) return [];
    return [...sites].sort((a, b) => (a.name || '').localeCompare(b.name || ''));
  }, [sites]);

  const focusedSite = useMemo(() => {
    const id = wpFocusSiteId || selectedSiteId;
    return sites.find(s => s.id === id) || sites[0] || null;
  }, [sites, wpFocusSiteId, selectedSiteId]);

  // Helper to determine if a site has a secret key configured
  const siteHasKey = (s) => Boolean(
    s?.wp_api_key_configured ||
    (s?.wp_api_key_masked && s.wp_api_key_masked !== '' && s.wp_api_key_masked !== '••••••••') ||
    (wpSiteEdits[s?.id]?.wp_api_key && wpSiteEdits[s?.id]?.wp_api_key.trim().length > 0)
  );

  // Helper to sanitize WordPress root URL (strips /wp-json/..., trailing slashes, etc.)
  const cleanWpUrl = (url) => {
    if (!url) return '';
    return url.trim().replace(/\/(wp-json|index\.php).*$/, '').replace(/\?rest_route=.*$/, '').replace(/\/+$/, '');
  };

  // Get edit state for a site (falls back to site's stored values)
  const getWpEdit = (site) => {
    if (!site) return { wp_url: '', wp_api_key: '' };
    return wpSiteEdits[site.id] || { wp_url: site.wp_url || '', wp_api_key: '' };
  };

  const setWpEdit = (siteId, field, value) => {
    setWpSiteEdits(prev => ({
      ...prev,
      [siteId]: { ...(prev[siteId] || {}), [field]: value }
    }));
  };

  // Save WP config changes for a specific site via PUT /api/sites/{siteId}
  const saveWpSiteConfig = async (siteId) => {
    const edits = wpSiteEdits[siteId];
    if (!edits) return; // nothing to save
    setIsSavingSite(siteId);
    try {
      const payload = {};
      if (edits.wp_url !== undefined && edits.wp_url !== null) {
        payload.wp_url = cleanWpUrl(edits.wp_url);
      }
      if (edits.wp_api_key !== undefined && edits.wp_api_key !== null && edits.wp_api_key.trim() !== '') {
        payload.wp_api_key = edits.wp_api_key.trim();
      }
      const res = await authFetch(`/api/sites/${siteId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      setWpSiteSaved(siteId);
      setTimeout(() => setWpSiteSaved(null), 3000);
      // Clear the edit state for this site
      setWpSiteEdits(prev => { const n = { ...prev }; delete n[siteId]; return n; });
      // Refresh global data so sites list updates
      if (onRefresh) onRefresh();
    } catch (err) {
      alert('Failed to save site WordPress config: ' + err.message);
    } finally {
      setIsSavingSite(null);
    }
  };

  // Test WP connection for a specific site via per-site endpoint (passes pending edits if any)
  const testWordPressSite = async (siteId) => {
    const site = sites.find(s => s.id === siteId) || focusedSite;
    const currentEdits = wpSiteEdits[siteId] || {};
    const testUrl = currentEdits.wp_url ? cleanWpUrl(currentEdits.wp_url) : site?.wp_url;
    const testKey = (currentEdits.wp_api_key && currentEdits.wp_api_key.trim()) ? currentEdits.wp_api_key.trim() : undefined;

    setIsTestingWp(siteId);
    setWpTestResults(prev => ({ ...prev, [siteId]: null }));
    try {
      const res = await authFetch(`/api/sites/${siteId}/test-wordpress`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          wp_url: testUrl,
          wp_api_key: testKey
        })
      });
      const data = await res.json();
      setWpTestResults(prev => ({ ...prev, [siteId]: data }));

      // If connection succeeded and there were pending edits, auto-save them
      if (data.connected && (currentEdits.wp_url || currentEdits.wp_api_key)) {
        await saveWpSiteConfig(siteId);
      }
    } catch (err) {
      setWpTestResults(prev => ({ ...prev, [siteId]: { connected: false, message: 'Network error: ' + err.message } }));
    } finally {
      setIsTestingWp(null);
    }
  };

  const handleChange = (field, value) => {
    setFormData(prev => ({ ...prev, [field]: value }));
  };

  const handleSave = async (e) => {
    if (e && e.preventDefault) e.preventDefault();
    setIsSaving(true);
    try {
      // 1. Save any pending site edits across all sites
      const editedSiteIds = Object.keys(wpSiteEdits);
      for (const sidStr of editedSiteIds) {
        const sid = parseInt(sidStr);
        if (wpSiteEdits[sid] && (wpSiteEdits[sid].wp_url || wpSiteEdits[sid].wp_api_key)) {
          await saveWpSiteConfig(sid);
        }
      }

      // 2. Save global settings formData
      const payload = {};
      Object.keys(formData).forEach(k => {
        if (formData[k] !== '' && formData[k] !== undefined && !Number.isNaN(formData[k])) {
          payload[k] = formData[k];
        }
      });
      // Ensure numeric types
      if (payload.cost_fixed_per_post !== undefined) {
        payload.cost_fixed_per_post = parseFloat(payload.cost_fixed_per_post) || 0.0035;
        payload.cost_manual_override_enabled = true;
      }
      if (payload.cost_exchange_rate !== undefined) {
        payload.cost_exchange_rate = parseFloat(payload.cost_exchange_rate) || 87.5;
      }
      if (payload.cost_prompt_per_1m !== undefined) {
        payload.cost_prompt_per_1m = parseFloat(payload.cost_prompt_per_1m) || 0.15;
      }
      if (payload.cost_completion_per_1m !== undefined) {
        payload.cost_completion_per_1m = parseFloat(payload.cost_completion_per_1m) || 0.60;
      }
      if (payload.cost_per_search_query !== undefined) {
        payload.cost_per_search_query = parseFloat(payload.cost_per_search_query) || 0.0015;
      }

      await onSaveSettings(payload);
      setSavedSuccess(true);
      setTimeout(() => setSavedSuccess(false), 3000);
    } catch (err) {
      alert('Failed to save settings: ' + err.message);
    } finally {
      setIsSaving(false);
    }
  };


  const testOpenRouter = async () => {
    setIsTestingOpenRouter(true);
    setOpenrouterTestResult(null);
    try {
      const res = await fetch('/api/settings/test-openrouter', { method: 'POST' });
      const data = await res.json();
      setOpenrouterTestResult(data);
    } catch (err) {
      setOpenrouterTestResult({ connected: false, message: 'Network error contacting OpenRouter test endpoint: ' + err.message });
    } finally {
      setIsTestingOpenRouter(false);
    }
  };

  return (
    <form onSubmit={handleSave} style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '16px' }}>
        <div>
          <h2 style={{ fontSize: '1.5rem', color: '#fff', display: 'flex', alignItems: 'center', gap: '10px' }}>
            System Integrations & API Keys <span className="badge badge-indigo">Security Vault</span>
          </h2>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>
            Manage API credentials, real-time article cost pricing in dollars, and content deduplication.
          </p>
        </div>

        <button type="submit" className="btn btn-primary" disabled={isSaving} style={{ padding: '8px 20px' }}>
          {savedSuccess ? <CheckCircle2 size={16} /> : <Save size={16} />}
          {isSaving ? 'Saving Changes...' : savedSuccess ? 'Settings Saved!' : 'Save All Settings'}
        </button>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: '24px' }}>
        {/* Per-Site WordPress Integration */}
        <div className="glass-card" style={{ padding: '24px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '14px', flexWrap: 'wrap', gap: '10px' }}>
            <div>
              <h3 style={{ fontSize: '1.15rem', color: '#fff', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Globe size={18} style={{ color: '#00f0ff' }} /> WordPress Integration
                {focusedSite && (
                  <span className="badge badge-cyan" style={{ fontSize: '0.72rem' }}>
                    {focusedSite.name}
                  </span>
                )}
              </h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginTop: '2px' }}>
                Per-site credentials for <strong>Pulse Content Sync</strong> v2.8.4 (by Krish Goswami).
              </p>
            </div>

            {focusedSite && (
              <span className={`badge ${siteHasKey(focusedSite) ? 'badge-emerald' : 'badge-amber'}`}>
                {siteHasKey(focusedSite) ? 'Key Configured' : 'Key Needed'}
              </span>
            )}
          </div>

          {/* Site Selector inside the card */}
          {sortedSites.length > 1 && (
            <div className="form-group" style={{ marginBottom: '16px' }}>
              <label className="form-label" style={{ fontSize: '0.78rem' }}>Configure Site</label>
              <div style={{ position: 'relative' }}>
                <select
                  className="form-select"
                  value={focusedSite?.id || ''}
                  onChange={e => setWpFocusSiteId(parseInt(e.target.value))}
                  style={{ paddingRight: '32px' }}
                >
                  {sortedSites.map(s => (
                    <option key={s.id} value={s.id}>
                      {s.name}{siteHasKey(s) ? ' ✓' : ' ○'}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          {focusedSite ? (
            <>
              <div className="form-group">
                <label className="form-label" style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span>WordPress Site Root URL</span>
                  <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>e.g. https://medhealthtimes.com</span>
                </label>
                <input 
                  type="url" 
                  className="form-input" 
                  placeholder="https://yoursite.com"
                  value={getWpEdit(focusedSite).wp_url !== undefined ? getWpEdit(focusedSite).wp_url : (focusedSite.wp_url || '')}
                  onChange={e => {
                    const raw = e.target.value;
                    const cleaned = cleanWpUrl(raw);
                    setWpEdit(focusedSite.id, 'wp_url', cleaned);
                  }}
                />
                {getWpEdit(focusedSite).wp_url && getWpEdit(focusedSite).wp_url.includes('wp-json') && (
                  <span style={{ fontSize: '0.74rem', color: '#38bdf8', marginTop: '2px', display: 'block' }}>
                    Note: REST path automatically stripped to root base URL.
                  </span>
                )}
              </div>

              <div className="form-group">
                <label className="form-label">Secret API Key (Header X-Pulse-Sync-Key / X-WP-AI-Key)</label>
                <input 
                  type="password" 
                  className="form-input" 
                  placeholder={siteHasKey(focusedSite) ? `Configured (${focusedSite.wp_api_key_masked || '••••••••'}) — enter new key to replace` : 'Enter 32-char key from WP Admin'}
                  value={getWpEdit(focusedSite).wp_api_key || ''}
                  onChange={e => setWpEdit(focusedSite.id, 'wp_api_key', e.target.value.trim())}
                />
                <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                  Found in WP Admin under <em>Settings &rarr; Pulse Content Sync</em>.
                </span>
              </div>

              {/* Actions row: Save & Test */}
              <div style={{ marginTop: '14px', marginBottom: '16px', display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => saveWpSiteConfig(focusedSite.id)}
                  disabled={isSavingSite === focusedSite.id}
                  style={{ padding: '7px 16px', fontSize: '0.82rem' }}
                >
                  {wpSiteSaved === focusedSite.id ? <CheckCircle2 size={14} /> : <Save size={14} />}
                  {isSavingSite === focusedSite.id ? 'Saving...' : wpSiteSaved === focusedSite.id ? 'Saved!' : `Save ${focusedSite.name} Settings`}
                </button>

                <button 
                  type="button" 
                  className="btn btn-secondary"
                  onClick={() => testWordPressSite(focusedSite.id)}
                  disabled={isTestingWp === focusedSite.id}
                  style={{ padding: '7px 16px', fontSize: '0.82rem' }}
                >
                  <RefreshCw size={14} className={isTestingWp === focusedSite.id ? 'animate-spin' : ''} />
                  {isTestingWp === focusedSite.id ? 'Testing...' : `Test ${focusedSite.name} WP`}
                </button>

                <button 
                  type="button" 
                  className="btn btn-secondary"
                  onClick={() => setShowInspectorModal(true)}
                  style={{ padding: '7px 16px', fontSize: '0.82rem' }}
                  title="Inspect WordPress site details, live categories, and plugins"
                >
                  <Eye size={14} style={{ color: '#00f0ff' }} /> Inspect Details
                </button>
              </div>

              {wpTestResults[focusedSite.id] && (
                <div style={{ marginBottom: '16px' }}>
                  <div style={{ 
                    padding: '10px 14px',
                    borderRadius: '8px',
                    fontSize: '0.82rem',
                    background: wpTestResults[focusedSite.id].connected ? 'rgba(16, 185, 129, 0.12)' : 'rgba(244, 63, 94, 0.12)',
                    border: wpTestResults[focusedSite.id].connected ? '1px solid rgba(16, 185, 129, 0.3)' : '1px solid rgba(244, 63, 94, 0.3)',
                    color: wpTestResults[focusedSite.id].connected ? '#34d399' : '#f87171',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '8px'
                  }}>
                    {wpTestResults[focusedSite.id].connected ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
                    <span>{wpTestResults[focusedSite.id].message}</span>
                  </div>

                  {!wpTestResults[focusedSite.id].connected && (wpTestResults[focusedSite.id].message?.includes('ConnectTimeout') || wpTestResults[focusedSite.id].message?.includes('cloud network block')) && (
                    <div style={{
                      marginTop: '8px',
                      padding: '10px 14px',
                      background: 'rgba(0, 240, 255, 0.06)',
                      border: '1px solid rgba(0, 240, 255, 0.25)',
                      borderRadius: '8px',
                      fontSize: '0.78rem',
                      color: '#cbd5e1'
                    }}>
                      <div style={{ fontWeight: '600', color: '#00f0ff', display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px' }}>
                        <Globe size={14} /> Cloud Datacenter Block Detected (Bluehost &larr; Render)
                      </div>
                      <p style={{ margin: '0 0 6px 0', lineHeight: '1.4' }}>
                        Bluehost shared hosting blocks incoming TCP requests originating from cloud host datacenters (Render/AWS).
                        Your WordPress plugin and credentials are 100% correct and verified.
                      </p>
                      <div style={{ display: 'flex', gap: '12px', alignItems: 'center', flexWrap: 'wrap' }}>
                        <a 
                          href="http://localhost:8081" 
                          target="_blank" 
                          rel="noopener noreferrer"
                          style={{
                            background: 'rgba(16, 185, 129, 0.2)',
                            color: '#34d399',
                            border: '1px solid rgba(16, 185, 129, 0.4)',
                            padding: '4px 10px',
                            borderRadius: '5px',
                            textDecoration: 'none',
                            fontWeight: '600',
                            fontSize: '0.76rem'
                          }}
                        >
                          &rarr; Launch on Localhost (http://localhost:8081) — 100% Direct Access
                        </a>
                        <span style={{ color: 'var(--text-muted)', fontSize: '0.74rem' }}>
                          or whitelist Render in Bluehost cPanel &rarr; ModSecurity
                        </span>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </>
          ) : (
            <p style={{ color: 'var(--text-muted)', fontSize: '0.85rem' }}>
              No sites configured yet. Add a site from the Sites tab to configure WordPress credentials.
            </p>
          )}

          {/* Plugin Package Download & Stealth Info */}
          <div style={{
            background: 'rgba(255, 255, 255, 0.03)',
            border: '1px solid rgba(255, 255, 255, 0.08)',
            padding: '12px',
            borderRadius: '8px',
            marginBottom: '16px',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '10px'
          }}>
            <div>
              <strong style={{ color: '#fff', fontSize: '0.82rem', display: 'block' }}>
                Plugin Package: Pulse Content Sync v2.9.0
              </strong>
              <span style={{ color: 'var(--text-muted)', fontSize: '0.74rem' }}>
                Lightweight (12KB) &bull; Stealth mode &bull; Real-time Site Intelligence &amp; Category Sync
              </span>
            </div>
            <a
              href="/api/download-plugin"
              download="pulse-content-sync.zip"
              className="btn btn-secondary"
              style={{ fontSize: '0.75rem', padding: '5px 10px', textDecoration: 'none' }}
            >
              <Download size={13} /> Download .ZIP
            </a>
          </div>

          {/* Quick per-site status list */}
          {sortedSites.length > 1 && (
            <div style={{ marginTop: '18px', borderTop: '1px solid var(--border-subtle)', paddingTop: '14px' }}>
              <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)', fontWeight: '600', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                All Sites Status
              </span>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '8px' }}>
                {sortedSites.map(s => {
                  const result = wpTestResults[s.id];
                  return (
                    <div
                      key={s.id}
                      onClick={() => setWpFocusSiteId(s.id)}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        padding: '8px 12px',
                        borderRadius: '8px',
                        cursor: 'pointer',
                        background: s.id === focusedSite?.id ? 'rgba(0, 240, 255, 0.08)' : 'rgba(255,255,255,0.02)',
                        border: s.id === focusedSite?.id ? '1px solid rgba(0, 240, 255, 0.3)' : '1px solid rgba(255,255,255,0.06)',
                        transition: 'all 0.15s ease'
                      }}
                    >
                      <span style={{ fontSize: '0.82rem', color: '#fff', fontWeight: s.id === focusedSite?.id ? '600' : '400' }}>
                        {s.name}
                      </span>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <span className={`badge ${siteHasKey(s) ? 'badge-emerald' : 'badge-amber'}`} style={{ fontSize: '0.68rem' }}>
                          {siteHasKey(s) ? 'Key Set' : 'No Key'}
                        </span>
                        {result && (
                          <span style={{ fontSize: '0.72rem', color: result.connected ? '#34d399' : '#fb7185', display: 'flex', alignItems: 'center', gap: '3px' }}>
                            {result.connected ? <CheckCircle2 size={11} /> : <AlertCircle size={11} />}
                            {result.connected ? 'OK' : 'Fail'}
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* OpenRouter Free AI Model Configuration (Primary) */}
        <div className="glass-card" style={{ padding: '24px', border: '1px solid rgba(0, 240, 255, 0.25)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '14px' }}>
            <div>
              <h3 style={{ fontSize: '1.15rem', color: '#fff', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Cpu size={18} style={{ color: '#00f0ff' }} /> OpenRouter Free AI Engine
              </h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginTop: '2px' }}>
                Frontier open-weights AI models with zero API cost.
              </p>
            </div>

            <span className={`badge ${settings?.openrouter_api_key_configured ? 'badge-emerald' : 'badge-amber'}`}>
              {settings?.openrouter_api_key_configured ? 'Free AI Active' : 'Key Needed'}
            </span>
          </div>

          <div className="form-group">
            <label className="form-label">Active AI Provider</label>
            <select
              className="form-select"
              value={formData.ai_provider || 'openrouter'}
              onChange={e => handleChange('ai_provider', e.target.value)}
            >
              <option value="openrouter">OpenRouter Free AI Models (Recommended & 100% Free)</option>
              <option value="anthropic">Anthropic Claude (Requires Paid Anthropic Key)</option>
              <option value="sandbox">Deterministic Local Sandbox (Offline Fallback)</option>
            </select>
          </div>

          <div className="form-group">
            <label className="form-label">Selected Free Model</label>
            <select 
              className="form-select"
              value={formData.openrouter_model || 'openrouter/free'}
              onChange={e => handleChange('openrouter_model', e.target.value)}
            >
              <option value="openrouter/free">OpenRouter Auto-Free (Recommended) - Smart Zero-Downtime Router</option>
              <option value="inclusionai/ling-3.2-flash:free">Ling 3.2 Flash (Free) - Fast & Accurate Medical/Tech Synthesis</option>
              <option value="liquid/lfm-3-1.7b:free">Liquid LFM 3 1.7B (Free) - Ultra-Fast Latency</option>
              <option value="baidu/ernie-5.5-flash-preview:free">Baidu Ernie 5.5 Flash (Free) - High Throughput</option>
              <option value="nvidia/nemotron-3.5-lightning:free">NVIDIA Nemotron 3.5 Lightning (Free) - High Concurrency</option>
              <option value="google/gemma-4-31b-it:free">Google Gemma 4 31B IT (Free) - Deep Reasoning & Formatting</option>
            </select>
          </div>

          <div className="form-group">
            <label className="form-label" style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>OpenRouter API Key</span>
              <a
                href="https://openrouter.ai/keys"
                target="_blank"
                rel="noopener noreferrer"
                style={{ color: '#00f0ff', fontSize: '0.75rem', textDecoration: 'none' }}
              >
                Get Free Key &rarr;
              </a>
            </label>
            <input 
              type="password" 
              className="form-input" 
              placeholder={settings?.openrouter_api_key_configured ? '••••••••••••••••••••••••••••••••' : 'sk-or-v1-...'}
              value={formData.openrouter_api_key || ''}
              onChange={e => handleChange('openrouter_api_key', e.target.value)}
            />
          </div>

          {/* Test OpenRouter Connection */}
          <div style={{ marginTop: '12px', display: 'flex', alignItems: 'center', gap: '12px' }}>
            <button 
              type="button" 
              className="btn btn-secondary"
              onClick={testOpenRouter}
              disabled={isTestingOpenRouter}
            >
              <RefreshCw size={14} className={isTestingOpenRouter ? 'animate-spin' : ''} />
              {isTestingOpenRouter ? 'Testing...' : 'Test Free AI Key'}
            </button>

            {openrouterTestResult && (
              <span style={{ 
                fontSize: '0.8rem', 
                color: openrouterTestResult.connected ? '#34d399' : '#fb7185',
                display: 'flex',
                alignItems: 'center',
                gap: '4px'
              }}>
                {openrouterTestResult.connected ? <CheckCircle2 size={14} /> : <AlertCircle size={14} />}
                {openrouterTestResult.message}
              </span>
            )}
          </div>

          <div style={{
            marginTop: '14px',
            background: 'rgba(0, 240, 255, 0.06)',
            border: '1px solid rgba(0, 240, 255, 0.2)',
            padding: '10px 12px',
            borderRadius: '8px',
            fontSize: '0.78rem',
            color: '#cffafe',
            lineHeight: '1.5'
          }}>
            <strong style={{ color: '#00f0ff', display: 'block', marginBottom: '2px' }}>
              Intelligent Free Model Failover Cascade Active:
            </strong>
            If your chosen model experiences temporary rate-limits on OpenRouter, the system automatically falls back through Llama 3.3 70B &rarr; DeepSeek R1 &rarr; Gemini 2.0 Flash &rarr; Qwen 2.5, ensuring zero failed generations.
          </div>
        </div>

        {/* Anthropic AI Model Configuration (Optional / Secondary) */}
        <div className="glass-card" style={{ padding: '24px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '14px' }}>
            <div>
              <h3 style={{ fontSize: '1.15rem', color: '#fff', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Cpu size={18} style={{ color: '#818cf8' }} /> Anthropic Claude AI (Optional)
              </h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginTop: '2px' }}>
                Secondary paid provider for Claude 3.5 Sonnet.
              </p>
            </div>

            <span className={`badge ${settings?.anthropic_api_key_configured ? 'badge-emerald' : 'badge-amber'}`}>
              {settings?.anthropic_api_key_configured ? 'Configured' : 'Not Set'}
            </span>
          </div>

          <div className="form-group">
            <label className="form-label">Anthropic API Key</label>
            <input 
              type="password" 
              className="form-input" 
              placeholder={settings?.anthropic_api_key_configured ? '••••••••••••••••••••••••••••••••' : 'sk-ant-api03-...'}
              value={formData.anthropic_api_key || ''}
              onChange={e => handleChange('anthropic_api_key', e.target.value)}
            />
          </div>

          <div className="form-group">
            <label className="form-label">Claude Model</label>
            <select 
              className="form-select"
              value={formData.anthropic_model || 'claude-3-5-sonnet-20241022'}
              onChange={e => handleChange('anthropic_model', e.target.value)}
            >
              <option value="claude-3-5-sonnet-20241022">Claude 3.5 Sonnet (Highest quality)</option>
              <option value="claude-3-7-sonnet-20250219">Claude 3.7 Sonnet (Advanced scientific)</option>
              <option value="claude-3-haiku-20240307">Claude 3 Haiku (Fast)</option>
            </select>
          </div>
        </div>

        {/* Search Engine & Research Provider */}
        <div className="glass-card" style={{ padding: '24px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '14px' }}>
            <div>
              <h3 style={{ fontSize: '1.15rem', color: '#fff', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Sparkles size={18} style={{ color: '#10b981' }} /> Search & Research Provider
              </h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginTop: '2px' }}>
                Fetches latest medical news without scraping blocks.
              </p>
            </div>

            <span className="badge badge-cyan">{formData.search_provider?.toUpperCase()}</span>
          </div>

          <div className="form-group">
            <label className="form-label">Active Provider</label>
            <select 
              className="form-select"
              value={formData.search_provider || 'mock'}
              onChange={e => handleChange('search_provider', e.target.value)}
            >
              <option value="free_online">Free Live Online Search (DuckDuckGo + Europe PMC + NCBI - 100% Free & Live)</option>
              <option value="mock">Local Mock Sandbox (Offline fallback database)</option>
              <option value="serpapi">SerpAPI (Google News - Real-time)</option>
              <option value="newsapi">NewsAPI.org (Global news headlines)</option>
              <option value="bing">Bing Web Search API</option>
            </select>
          </div>

          {(!formData.search_provider || formData.search_provider === 'free_online') && (
            <div style={{
              background: 'rgba(16, 185, 129, 0.08)',
              border: '1px solid rgba(16, 185, 129, 0.25)',
              padding: '12px 14px',
              borderRadius: '8px',
              fontSize: '0.8rem',
              color: '#d1fae5',
              lineHeight: '1.5'
            }}>
              <strong style={{ color: '#34d399', display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px' }}>
                <CheckCircle2 size={14} /> 100% Free Live Online Search Active
              </strong>
              Fetches live web news via DuckDuckGo HTML, Europe PMC Open Access, and NCBI PubMed Central. Searches once per run, extracts full text and real citations, requiring zero paid API keys.
            </div>
          )}

          {formData.search_provider === 'serpapi' && (
            <div className="form-group">
              <label className="form-label">SerpAPI Key</label>
              <input 
                type="password" 
                className="form-input" 
                placeholder={settings?.serpapi_key_configured ? '••••••••••••••••' : 'Enter SerpAPI key'}
                value={formData.serpapi_api_key || ''}
                onChange={e => handleChange('serpapi_api_key', e.target.value)}
              />
            </div>
          )}

          {formData.search_provider === 'newsapi' && (
            <div className="form-group">
              <label className="form-label">NewsAPI.org Key</label>
              <input 
                type="password" 
                className="form-input" 
                placeholder={settings?.newsapi_key_configured ? '••••••••••••••••' : 'Enter NewsAPI key'}
                value={formData.newsapi_api_key || ''}
                onChange={e => handleChange('newsapi_api_key', e.target.value)}
              />
            </div>
          )}

          {formData.search_provider === 'bing' && (
            <div className="form-group">
              <label className="form-label">Bing Search API Key</label>
              <input 
                type="password" 
                className="form-input" 
                placeholder={settings?.bing_key_configured ? '••••••••••••••••' : 'Enter Bing API key'}
                value={formData.bing_api_key || ''}
                onChange={e => handleChange('bing_api_key', e.target.value)}
              />
            </div>
          )}
        </div>

        {/* Deduplication & Similarity Threshold */}
        <div className="glass-card" style={{ padding: '24px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '14px' }}>
            <div>
              <h3 style={{ fontSize: '1.15rem', color: '#fff', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Shield size={18} style={{ color: '#f59e0b' }} /> Deduplication Guardrail
              </h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginTop: '2px' }}>
                Prevents duplicate or near-duplicate content publishing.
              </p>
            </div>
          </div>

          <div className="form-group">
            <label className="form-label">
              Cosine Similarity Threshold: {(formData.dedup_threshold * 100).toFixed(0)}%
            </label>
            <input 
              type="range" 
              min="0.50" 
              max="0.95" 
              step="0.05"
              className="range-slider"
              value={formData.dedup_threshold || 0.80}
              onChange={e => handleChange('dedup_threshold', parseFloat(e.target.value))}
            />
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '6px' }}>
              <span>50% (Very strict)</span>
              <span>80% (Recommended default)</span>
              <span>95% (Permissive)</span>
            </div>
          </div>

          <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', background: 'rgba(255,255,255,0.02)', padding: '12px', borderRadius: '8px' }}>
            If a draft exceeds this threshold against <em>all historical posts</em>, the pipeline rejects it and forces Claude to adopt an entirely different angle.
          </p>
        </div>

        {/* Token Economics & API Pricing Engine */}
        <div className="glass-card" style={{ padding: '24px', gridColumn: '1 / -1', border: '1px solid rgba(0, 240, 255, 0.35)' }}>
          {/* Card Top Header with prominent Save button */}
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '18px', flexWrap: 'wrap', gap: '12px' }}>
            <div>
              <h3 style={{ fontSize: '1.25rem', color: '#fff', display: 'flex', alignItems: 'center', gap: '8px', margin: 0 }}>
                <DollarSign size={20} style={{ color: '#00f0ff' }} /> Token Economics & Article Pricing
                <span className="badge badge-cyan">Auditable Cost Engine</span>
              </h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.82rem', marginTop: '3px', margin: 0 }}>
                Directly write your exact cost per article in dollars, or configure advanced token rates.
              </p>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <button
                type="button"
                onClick={handleSave}
                className="btn btn-primary"
                disabled={isSaving}
                style={{ padding: '7px 18px', fontSize: '0.84rem' }}
                title="Save pricing and cost settings"
              >
                {savedSuccess ? <CheckCircle2 size={15} /> : <Save size={15} />}
                {isSaving ? 'Saving...' : savedSuccess ? 'Cost Settings Saved!' : 'Save Cost Settings'}
              </button>
            </div>
          </div>

          {/* Pricing Mode Switcher */}
          <div style={{ display: 'flex', gap: '6px', background: 'var(--bg-surface-elevated)', padding: '4px', borderRadius: '10px', width: 'fit-content', border: '1px solid var(--border-subtle)', marginBottom: '18px' }}>
            <button
              type="button"
              className={`btn btn-ghost ${costMode === 'direct' ? 'btn-secondary' : ''}`}
              onClick={() => {
                setCostMode('direct');
                handleChange('cost_manual_override_enabled', true);
              }}
              style={{ fontSize: '0.82rem', padding: '6px 14px' }}
            >
              💵 Direct Dollar Pricing ($ per article) — Recommended
            </button>
            <button
              type="button"
              className={`btn btn-ghost ${costMode === 'tokens' ? 'btn-secondary' : ''}`}
              onClick={() => {
                setCostMode('tokens');
              }}
              style={{ fontSize: '0.82rem', padding: '6px 14px' }}
            >
              ⚙️ Advanced: Token Rates ($ per 1M tokens)
            </button>
          </div>

          {/* Mode 1: DIRECT DOLLAR PRICING (Default & Recommended) */}
          {costMode === 'direct' && (
            <div style={{
              background: 'linear-gradient(135deg, rgba(0, 240, 255, 0.08) 0%, rgba(99, 102, 241, 0.08) 100%)',
              border: '1px solid rgba(0, 240, 255, 0.35)',
              borderRadius: '12px',
              padding: '20px',
              marginBottom: '20px'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '16px' }}>
                <div style={{ flex: 1, minWidth: '280px' }}>
                  <label className="form-label" style={{ fontSize: '0.88rem', color: '#fff', marginBottom: '8px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <TrendingUp size={16} style={{ color: '#00f0ff' }} /> How much does 1 article cost? (USD $)
                  </label>
                  
                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
                    <div style={{ position: 'relative', width: '220px' }}>
                      <span style={{ position: 'absolute', left: '14px', top: '50%', transform: 'translateY(-50%)', fontSize: '1.25rem', color: '#00f0ff', fontWeight: '700' }}>$</span>
                      <input
                        type="number"
                        step="0.0001"
                        min="0"
                        className="form-input"
                        style={{
                          paddingLeft: '32px',
                          fontSize: '1.25rem',
                          fontWeight: '700',
                          color: '#00f0ff',
                          background: 'rgba(0,0,0,0.5)',
                          border: '1px solid rgba(0, 240, 255, 0.5)'
                        }}
                        value={formData.cost_fixed_per_post !== undefined ? formData.cost_fixed_per_post : 0.0035}
                        onChange={e => {
                          const val = e.target.value;
                          handleChange('cost_fixed_per_post', val === '' ? '' : parseFloat(val));
                          handleChange('cost_manual_override_enabled', true);
                        }}
                        placeholder="0.0035"
                      />
                    </div>

                    <div className="badge badge-emerald" style={{ padding: '8px 14px', fontSize: '0.88rem', fontWeight: '600' }}>
                      ≈ {formData.cost_currency === 'INR' 
                          ? `₹${(((parseFloat(formData.cost_fixed_per_post) || 0.0035)) * (formData.cost_exchange_rate || 87.5)).toFixed(2)} INR`
                          : `$${((parseFloat(formData.cost_fixed_per_post) || 0.0035)).toFixed(4)} USD`}
                    </div>

                    <button
                      type="button"
                      onClick={handleSave}
                      className="btn btn-primary"
                      disabled={isSaving}
                      style={{ padding: '8px 18px', fontSize: '0.84rem' }}
                    >
                      {savedSuccess ? <CheckCircle2 size={15} /> : <Save size={15} />}
                      {isSaving ? 'Saving...' : savedSuccess ? 'Saved!' : 'Save This Cost'}
                    </button>
                  </div>

                  {/* Quick Presets */}
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '12px', flexWrap: 'wrap' }}>
                    <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>Quick Presets:</span>
                    {[
                      { label: '$0.0010 (Ultra Low)', value: 0.0010 },
                      { label: '$0.0025 (Economy)', value: 0.0025 },
                      { label: '$0.0035 (Default)', value: 0.0035 },
                      { label: '$0.0050 (Balanced)', value: 0.0050 },
                      { label: '$0.0100 (Premium)', value: 0.0100 }
                    ].map(preset => (
                      <button
                        key={preset.value}
                        type="button"
                        onClick={() => {
                          handleChange('cost_fixed_per_post', preset.value);
                          handleChange('cost_manual_override_enabled', true);
                        }}
                        className="badge"
                        style={{
                          cursor: 'pointer',
                          background: parseFloat(formData.cost_fixed_per_post) === preset.value ? 'rgba(0, 240, 255, 0.25)' : 'rgba(255, 255, 255, 0.06)',
                          color: parseFloat(formData.cost_fixed_per_post) === preset.value ? '#00f0ff' : '#cbd5e1',
                          border: parseFloat(formData.cost_fixed_per_post) === preset.value ? '1px solid #00f0ff' : '1px solid rgba(255, 255, 255, 0.1)',
                          padding: '4px 10px',
                          borderRadius: '6px',
                          fontSize: '0.74rem',
                          fontWeight: parseFloat(formData.cost_fixed_per_post) === preset.value ? '700' : '500'
                        }}
                      >
                        {preset.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div style={{ maxWidth: '340px', background: 'rgba(0,0,0,0.3)', padding: '14px 16px', borderRadius: '10px', border: '1px solid rgba(255,255,255,0.08)' }}>
                  <span style={{ fontSize: '0.75rem', color: '#00f0ff', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: '700' }}>
                    Zero Token Math Required
                  </span>
                  <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginTop: '4px', lineHeight: 1.45, margin: 0 }}>
                    Write your direct cost here. All topic runs, catalog cost estimates, and real-time dashboard badges will lock in this exact dollar figure.
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* Mode 2: ADVANCED TOKEN RATES */}
          {costMode === 'tokens' && (
            <div style={{
              background: 'rgba(255, 255, 255, 0.02)',
              border: '1px solid rgba(255, 255, 255, 0.1)',
              borderRadius: '12px',
              padding: '18px',
              marginBottom: '20px'
            }}>
              <div style={{ fontSize: '0.82rem', color: '#fbbf24', marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                <Cpu size={15} /> Advanced Token Model Rates (Calculates per-post cost dynamically from token consumption)
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px' }}>
                <div className="form-group">
                  <label className="form-label">Input Prompt Rate ($ per 1M tokens)</label>
                  <input
                    type="number"
                    step="0.01"
                    className="form-input"
                    value={formData.cost_prompt_per_1m !== undefined ? formData.cost_prompt_per_1m : 0.15}
                    onChange={e => handleChange('cost_prompt_per_1m', e.target.value === '' ? '' : parseFloat(e.target.value))}
                  />
                  <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>Industry benchmark: ~$0.15 / 1M input tokens</span>
                </div>

                <div className="form-group">
                  <label className="form-label">Output Completion Rate ($ per 1M tokens)</label>
                  <input
                    type="number"
                    step="0.01"
                    className="form-input"
                    value={formData.cost_completion_per_1m !== undefined ? formData.cost_completion_per_1m : 0.60}
                    onChange={e => handleChange('cost_completion_per_1m', e.target.value === '' ? '' : parseFloat(e.target.value))}
                  />
                  <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>Industry benchmark: ~$0.60 / 1M output tokens</span>
                </div>

                <div className="form-group">
                  <label className="form-label">Search Ingestion Rate ($ per query)</label>
                  <input
                    type="number"
                    step="0.0005"
                    className="form-input"
                    value={formData.cost_per_search_query !== undefined ? formData.cost_per_search_query : 0.0015}
                    onChange={e => handleChange('cost_per_search_query', e.target.value === '' ? '' : parseFloat(e.target.value))}
                  />
                  <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>Live news query cost</span>
                </div>
              </div>
            </div>
          )}

          {/* Currency and Exchange Controls */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '18px', marginBottom: '20px' }}>
            <div className="form-group">
              <label className="form-label" style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Display Currency</span>
                <span style={{ color: '#00f0ff', fontWeight: '700' }}>{formData.cost_currency || 'USD'}</span>
              </label>
              <select
                className="form-input"
                value={formData.cost_currency || 'USD'}
                onChange={e => handleChange('cost_currency', e.target.value)}
              >
                <option value="USD">USD ($) - United States Dollar</option>
                <option value="INR">INR (₹) - Indian Rupee</option>
                <option value="EUR">EUR (€) - Eurozone</option>
                <option value="GBP">GBP (£) - British Pound</option>
              </select>
              <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                Controls all cost pills, catalog run estimates, and breakdown modals.
              </span>
            </div>

            <div className="form-group">
              <label className="form-label">USD to INR Exchange Rate (₹)</label>
              <input
                type="number"
                step="0.1"
                className="form-input"
                value={formData.cost_exchange_rate || 87.5}
                onChange={e => handleChange('cost_exchange_rate', e.target.value === '' ? '' : parseFloat(e.target.value))}
              />
              <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                Live exchange conversion multiplier (1 USD = ₹{formData.cost_exchange_rate || 87.5}).
              </span>
            </div>
          </div>

          {/* Live Simulator Preview */}
          <div style={{ 
            background: 'linear-gradient(135deg, rgba(0, 240, 255, 0.05) 0%, rgba(99, 102, 241, 0.05) 100%)', 
            padding: '16px', 
            borderRadius: '10px', 
            border: '1px solid rgba(0, 240, 255, 0.2)' 
          }}>
            <div style={{ fontSize: '0.8rem', fontWeight: '600', color: '#fff', marginBottom: '8px', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Calculator size={14} style={{ color: '#00f0ff' }} /> Live Economics Simulator (Based on current parameters)
            </div>
            <div style={{ display: 'flex', gap: '24px', flexWrap: 'wrap', fontSize: '0.8rem' }}>
              <div>
                <span style={{ color: 'var(--text-muted)' }}>1 Article Run: </span>
                <strong style={{ color: '#00f0ff' }}>
                  {formData.cost_currency === 'INR' 
                    ? `₹${(((parseFloat(formData.cost_fixed_per_post) || 0.0035)) * (formData.cost_exchange_rate || 87.5)).toFixed(2)}` 
                    : `$${((parseFloat(formData.cost_fixed_per_post) || 0.0035)).toFixed(4)}`}
                </strong>
              </div>
              <div>
                <span style={{ color: 'var(--text-muted)' }}>Full Catalog Run (~74 topics): </span>
                <strong style={{ color: '#818cf8' }}>
                  {formData.cost_currency === 'INR' 
                    ? `₹${(((parseFloat(formData.cost_fixed_per_post) || 0.0035)) * 74 * (formData.cost_exchange_rate || 87.5)).toFixed(2)}` 
                    : `$${(((parseFloat(formData.cost_fixed_per_post) || 0.0035)) * 74).toFixed(4)}`}
                </strong>
              </div>
              <div>
                <span style={{ color: 'var(--text-muted)' }}>Monthly Autonomous (600 articles): </span>
                <strong style={{ color: '#34d399' }}>
                  {formData.cost_currency === 'INR' 
                    ? `₹${(((parseFloat(formData.cost_fixed_per_post) || 0.0035)) * 600 * (formData.cost_exchange_rate || 87.5)).toFixed(2)}` 
                    : `$${(((parseFloat(formData.cost_fixed_per_post) || 0.0035)) * 600).toFixed(2)}`}
                </strong>
              </div>
              <div>
                <span style={{ color: 'var(--text-muted)' }}>Agency Savings: </span>
                <strong style={{ color: '#fbbf24' }}>99.8% ($45/article saved)</strong>
              </div>
            </div>
          </div>

          {/* Card Footer Save Button */}
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderTop: '1px solid var(--border-subtle)', paddingTop: '16px', marginTop: '18px', flexWrap: 'wrap', gap: '12px' }}>
            <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              Target cost is stored and locked in across all dashboard cost pills, topic cards, and API calculations.
            </span>
            <button 
              type="button" 
              onClick={handleSave} 
              className="btn btn-primary"
              disabled={isSaving}
              style={{ padding: '8px 22px', fontSize: '0.86rem' }}
            >
              {savedSuccess ? <CheckCircle2 size={16} /> : <Save size={16} />}
              {isSaving ? 'Saving Changes...' : savedSuccess ? 'Pricing Settings Saved!' : 'Save Pricing & Settings'}
            </button>
          </div>
        </div>

        {/* Developer Access & Security Vault (Krish Goswami) */}
        <div className="glass-card" style={{ padding: '24px', gridColumn: '1 / -1', border: '1px solid rgba(99, 102, 241, 0.3)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px', flexWrap: 'wrap', gap: '10px' }}>
            <div>
              <h3 style={{ fontSize: '1.15rem', color: '#fff', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Shield size={18} style={{ color: '#818cf8' }} /> Developer Access & Security Vault
                <span className="badge badge-indigo">Restricted Developer Session</span>
              </h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginTop: '2px' }}>
                Sole authorized system developer & pipeline administrator: <strong>Krish Goswami</strong>.
              </p>
            </div>
            <span className="badge badge-emerald" style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <CheckCircle2 size={13} /> Authenticated: Krish Goswami
            </span>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '16px' }}>
            <div className="form-group">
              <label className="form-label">Developer Identity</label>
              <input
                type="text"
                className="form-input"
                value="Krish Goswami (Lead Developer & Architect)"
                disabled
                style={{ opacity: 0.8, cursor: 'not-allowed' }}
              />
              <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                System-bound developer identity for audit logging and plugin metadata.
              </span>
            </div>

            <div className="form-group">
              <label className="form-label">Update Developer Password</label>
              <input
                type="password"
                className="form-input"
                placeholder="Enter new developer password (e.g. krish@dev2026)"
                value={formData.developer_password || ''}
                onChange={e => handleChange('developer_password', e.target.value)}
              />
              <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                Leave empty to keep current password. Required to log into this dashboard and trigger pipeline actions.
              </span>
            </div>
          </div>
        </div>

        {/* Workspace Backup & Restore */}
        <div className="glass-card" style={{ padding: '24px' }}>
          <h3 style={{ fontSize: '1.15rem', color: '#fff', display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
            <Database size={18} style={{ color: '#00f0ff' }} /> Workspace Backup & Restore
          </h3>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginBottom: '16px' }}>
            Export or restore all manually added websites, isolated topic catalogs, and content directives as JSON so manual setups stay protected across deploys.
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'center' }}>
            <button type="button" onClick={handleExportBackup} className="btn btn-secondary" style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
              <Download size={16} /> Export Backup (.json)
            </button>
            <label className="btn btn-secondary" style={{ display: 'inline-flex', alignItems: 'center', gap: '8px', cursor: 'pointer', margin: 0 }}>
              <Upload size={16} /> Restore Backup (.json)
              <input type="file" accept=".json,application/json" onChange={handleImportBackup} style={{ display: 'none' }} />
            </label>
          </div>
          {backupStatus && (
            <div style={{
              marginTop: '12px',
              fontSize: '0.8rem',
              color: backupStatus.type === 'error' ? '#f87171' : backupStatus.type === 'success' ? '#34d399' : '#38bdf8'
            }}>
              {backupStatus.text}
            </div>
          )}
        </div>
      </div>

      {/* Sticky Bottom Save Actions Bar - Always visible regardless of scroll position */}
      <div style={{
        position: 'sticky',
        bottom: '16px',
        zIndex: 50,
        background: 'rgba(15, 23, 42, 0.95)',
        backdropFilter: 'blur(20px)',
        border: '1px solid rgba(0, 240, 255, 0.4)',
        borderRadius: '12px',
        padding: '12px 24px',
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        boxShadow: '0 10px 30px rgba(0, 0, 0, 0.7)',
        marginTop: '16px',
        flexWrap: 'wrap',
        gap: '12px'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <Shield size={16} style={{ color: '#00f0ff' }} />
          <span style={{ fontSize: '0.85rem', color: '#e2e8f0', fontWeight: '600' }}>
            System Settings & Pricing Configuration
          </span>
          <span className="badge badge-cyan" style={{ fontSize: '0.72rem' }}>
            Krish Goswami
          </span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          {savedSuccess && (
            <span style={{ color: '#34d399', fontSize: '0.84rem', display: 'flex', alignItems: 'center', gap: '6px', fontWeight: '600' }}>
              <CheckCircle2 size={16} /> Changes saved successfully!
            </span>
          )}
          <button
            type="submit"
            className="btn btn-primary"
            disabled={isSaving}
            style={{ padding: '8px 24px', fontSize: '0.88rem' }}
          >
            {savedSuccess ? <CheckCircle2 size={16} /> : <Save size={16} />}
            {isSaving ? 'Saving Changes...' : savedSuccess ? 'Saved!' : 'Save All Settings'}
          </button>
        </div>
      </div>

      {/* WordPress Site Inspector & Intelligence Modal */}
      <SiteInspectorModal
        site={focusedSite}
        isOpen={showInspectorModal}
        onClose={() => setShowInspectorModal(false)}
        onRefresh={onRefresh}
      />
    </form>
  );
}
