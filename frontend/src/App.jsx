import React, { useState, useEffect } from 'react';
import { 
  Activity, Layers, Sliders, FileText, PlayCircle, Settings as SettingsIcon, 
  Globe, AlertCircle, ExternalLink, Sparkles,
  Shield, Lock, LogOut, Eye, EyeOff, ChevronDown, Plus,
  DollarSign, TrendingUp, RefreshCw, Zap, X
} from 'lucide-react';

import { getDeveloperToken, setDeveloperToken, removeDeveloperToken } from './apiClient';
import SiteManager from './components/SiteManager';
import TopicManager from './components/TopicManager';
import ContentRulesEditor from './components/ContentRulesEditor';
import DraftReviewQueue from './components/DraftReviewQueue';
import RunControlsAndLogs from './components/RunControlsAndLogs';
import SystemSettings from './components/SystemSettings';
import CostBreakdownModal from './components/CostBreakdownModal';

class TabErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }
  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }
  componentDidUpdate(prevProps) {
    if (prevProps.tabKey !== this.props.tabKey && this.state.hasError) {
      this.setState({ hasError: false, error: null });
    }
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="glass-card" style={{ padding: '24px', border: '1px solid rgba(244, 63, 94, 0.4)' }}>
          <h3 style={{ color: '#fda4af', margin: '0 0 8px 0' }}>View Encountered a Rendering Error</h3>
          <p style={{ color: '#cbd5e1', fontSize: '0.86rem', margin: '0 0 12px 0' }}>
            {this.state.error?.message || 'Unexpected UI error.'}
          </p>
          <button
            className="btn btn-secondary"
            onClick={() => this.setState({ hasError: false, error: null })}
          >
            Retry View
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

export default function App() {
  const [activeTab, setActiveTab] = useState('topics');
  
  // Developer Authentication state
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [isCheckingAuth, setIsCheckingAuth] = useState(true);
  const [passwordInput, setPasswordInput] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [authError, setAuthError] = useState('');
  const [isLoggingIn, setIsLoggingIn] = useState(false);
  const [developerName, setDeveloperName] = useState('Krish Goswami');

  // Multi-Site State
  const [sites, setSites] = useState([]);
  const [selectedSiteId, setSelectedSiteId] = useState(1); // Default to Site 1 (MedHealth Times)
  const [showSiteMenu, setShowSiteMenu] = useState(false);

  // Data states
  const [topics, setTopics] = useState([]);
  const [contentRules, setContentRules] = useState(null);
  const [drafts, setDrafts] = useState([]);
  const [runLogs, setRunLogs] = useState([]);
  const [settings, setSettings] = useState(null);
  const [schedulerStatus, setSchedulerStatus] = useState(null);
  const [batchStatus, setBatchStatus] = useState(null);
  const [batchToast, setBatchToast] = useState(null);

  // Check developer session on startup
  useEffect(() => {
    const checkAuth = async () => {
      const token = getDeveloperToken();
      if (!token) {
        setIsAuthenticated(false);
        setIsCheckingAuth(false);
        return;
      }
      try {
        const res = await fetch('/api/auth/verify');
        if (res.ok) {
          const data = await res.json();
          setIsAuthenticated(true);
          setDeveloperName(data.developer_name || 'Krish Goswami');
        } else {
          removeDeveloperToken();
          setIsAuthenticated(false);
        }
      } catch (_err) {
        removeDeveloperToken();
        setIsAuthenticated(false);
      } finally {
        setIsCheckingAuth(false);
      }
    };

    checkAuth();

    // Listen for auth-required events from apiClient
    const handleAuthRequired = () => {
      setIsAuthenticated(false);
      removeDeveloperToken();
    };
    window.addEventListener('pulse_auth_required', handleAuthRequired);
    return () => window.removeEventListener('pulse_auth_required', handleAuthRequired);
  }, []);

  const fetchBatchStatus = async () => {
    try {
      const res = await fetch('/api/runs/batch-status');
      if (res.ok) {
        const data = await res.json();
        setBatchStatus(data);
        return data;
      }
    } catch (_err) {
      // Ignore background status polling errors
    }
    return null;
  };

  const safeFetchJson = async (url) => {
    try {
      const res = await fetch(url);
      if (!res.ok) {
        console.warn(`Fetch returned ${res.status} for ${url}`);
        return null;
      }
      return await res.json();
    } catch (e) {
      console.warn(`Error fetching ${url}:`, e);
      return null;
    }
  };

  const fetchAllData = async () => {
    try {
      const [sitesRes, tRes, rRes, dRes, lRes, sRes, scRes] = await Promise.all([
        safeFetchJson('/api/sites'),
        safeFetchJson('/api/topics'),
        safeFetchJson(`/api/content-rules?site_id=${selectedSiteId || 1}`),
        safeFetchJson('/api/drafts'),
        safeFetchJson('/api/runs/history'),
        safeFetchJson('/api/settings'),
        safeFetchJson('/api/scheduler/status')
      ]);

      if (Array.isArray(sitesRes)) setSites(sitesRes);
      if (Array.isArray(tRes)) setTopics(tRes);
      if (rRes && typeof rRes === 'object') setContentRules(rRes);
      if (Array.isArray(dRes)) setDrafts(dRes);
      if (Array.isArray(lRes)) setRunLogs(lRes);
      if (sRes && typeof sRes === 'object') setSettings(sRes);
      if (scRes && typeof scRes === 'object') setSchedulerStatus(scRes);
      fetchBatchStatus();
    } catch (err) {
      console.error('Failed to load dashboard data:', err);
    }
  };

  // Reload content rules whenever active site changes
  useEffect(() => {
    if (!isAuthenticated || !selectedSiteId) return;
    safeFetchJson(`/api/content-rules?site_id=${selectedSiteId}`)
      .then(data => { if (data) setContentRules(data); })
      .catch(console.error);
  }, [selectedSiteId, isAuthenticated]);

  // Standard polling every 10s
  useEffect(() => {
    if (!isAuthenticated) return;
    fetchAllData();
    fetchBatchStatus();
    const interval = setInterval(() => {
      fetchAllData();
      fetchBatchStatus();
    }, 10000);
    return () => clearInterval(interval);
  }, [isAuthenticated]);

  // Fast polling (every 2.5s) when batch publishing run is active
  useEffect(() => {
    if (!isAuthenticated || !batchStatus?.is_running) return;
    const fastInterval = setInterval(async () => {
      const updated = await fetchBatchStatus();
      if (updated && !updated.is_running) {
        fetchAllData();
      }
    }, 2500);
    return () => clearInterval(fastInterval);
  }, [isAuthenticated, batchStatus?.is_running]);

  const handleDeveloperLogin = async (e) => {
    e.preventDefault();
    setIsLoggingIn(true);
    setAuthError('');

    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password: passwordInput })
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Invalid developer credentials');
      }

      setDeveloperToken(data.token);
      setDeveloperName(data.developer_name || 'Krish Goswami');
      setIsAuthenticated(true);
      setPasswordInput('');
      fetchAllData();
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setIsLoggingIn(false);
    }
  };

  const handleLogout = () => {
    removeDeveloperToken();
    setIsAuthenticated(false);
  };

  const handleTriggerRun = async (topicId = null) => {
    const targetSiteId = selectedSiteId || 1;
    try {
      const res = await fetch('/api/runs/trigger', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ 
          site_id: targetSiteId, 
          topic_id: topicId, 
          force_fresh_search: true 
        })
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Failed to trigger run');
      }

      if (topicId) {
        setActiveTab('runs');
        setTimeout(fetchAllData, 1200);
      } else {
        // Full catalog batch run triggered
        await fetchBatchStatus();
        setBatchToast({
          message: data.message || `Full batch generation initiated for ${currentSite?.name || 'MedHealth Times'}`
        });
        setTimeout(() => setBatchToast(null), 6000);
      }
    } catch (err) {
      alert('Failed to trigger run: ' + err.message);
    }
  };

  const handleCancelBatch = async () => {
    try {
      const res = await fetch('/api/runs/batch-cancel', { method: 'POST' });
      const data = await res.json();
      await fetchBatchStatus();
      setBatchToast({
        message: data.message || 'Batch cancellation requested.'
      });
      setTimeout(() => setBatchToast(null), 5000);
    } catch (err) {
      alert('Failed to cancel batch: ' + err.message);
    }
  };

  const handleSaveContentRules = async (updatedRules) => {
    const res = await fetch(`/api/content-rules?site_id=${selectedSiteId || 1}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updatedRules)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to update rules');
    setContentRules(data);
  };

  const handleSaveSettings = async (updatedSettings) => {
    const res = await fetch('/api/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updatedSettings)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to update settings');
    setSettings(data);
  };

  const handleToggleScheduler = async (enable) => {
    const res = await fetch(`/api/scheduler/toggle?enable=${enable}`, { method: 'POST' });
    const data = await res.json();
    setSchedulerStatus(data);
  };

  // Filtered views according to active site selection
  const displayTopics = selectedSiteId 
    ? topics.filter(t => t.site_id === selectedSiteId)
    : topics;

  const displayDrafts = selectedSiteId
    ? drafts.filter(d => d.site_id === selectedSiteId)
    : drafts;

  const pendingDraftsCount = displayDrafts.filter(d => d.status === 'PENDING_REVIEW').length;
  const currentSite = selectedSiteId ? (sites.find(s => s.id === selectedSiteId) || null) : null;
  const isWpConfigured = currentSite ? Boolean(currentSite.wp_api_key_configured) : Boolean(settings?.wordpress_api_key_configured);

  // Token Economics global calculations & modal state
  const costCurrency = settings?.cost_currency || 'USD';
  const costSymbols = { USD: '$', INR: '₹', EUR: '€', GBP: '£' };
  const costSymbol = costSymbols[costCurrency] || '$';
  const exchangeRate = settings?.cost_exchange_rate || 87.5;
  const isCostOverride = settings?.cost_manual_override_enabled !== false;
  const unitCostUsd = (settings?.cost_fixed_per_post !== undefined && settings.cost_fixed_per_post > 0) ? settings.cost_fixed_per_post : 0.0035;

  const formatCostGlobal = (usdAmount) => {
    let rate = 1.0;
    if (costCurrency === 'INR') rate = exchangeRate;
    else if (costCurrency === 'EUR') rate = 0.92;
    else if (costCurrency === 'GBP') rate = 0.79;

    const val = usdAmount * rate;
    if (costCurrency === 'INR') {
      return val < 0.01 ? `${costSymbol}${val.toFixed(3)}` : `${costSymbol}${val.toFixed(2)}`;
    }
    return `${costSymbol}${val.toFixed(4)}`;
  };

  const [costModalOpen, setCostModalOpen] = useState(false);
  const [costModalTopic, setCostModalTopic] = useState(null);
  const [costModalDraft, setCostModalDraft] = useState(null);

  const handleOpenCostModal = (topic = null, draft = null) => {
    setCostModalTopic(topic);
    setCostModalDraft(draft);
    setCostModalOpen(true);
  };

  // --- DEVELOPER ACCESS LOCK SCREEN ---
  if (!isAuthenticated && !isCheckingAuth) {
    return (
      <div style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '24px',
        background: 'radial-gradient(circle at 50% 20%, rgba(15, 23, 42, 0.95), #020617)'
      }}>
        <div className="glass-card" style={{
          maxWidth: '480px',
          width: '100%',
          padding: '36px',
          borderRadius: '16px',
          boxShadow: '0 20px 50px rgba(0, 0, 0, 0.7), 0 0 30px rgba(0, 240, 255, 0.15)',
          border: '1px solid rgba(0, 240, 255, 0.3)'
        }}>
          {/* Header Icon */}
          <div style={{ textAlign: 'center', marginBottom: '24px' }}>
            <div style={{
              width: '56px',
              height: '56px',
              margin: '0 auto 16px auto',
              borderRadius: '14px',
              background: 'linear-gradient(135deg, #00f0ff 0%, #6366f1 100%)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              boxShadow: '0 0 20px rgba(0, 240, 255, 0.4)'
            }}>
              <Shield size={28} color="#041019" />
            </div>
            <h2 style={{ fontSize: '1.4rem', color: '#fff', fontWeight: '700', marginBottom: '6px' }}>
              PulsePublish Portal
            </h2>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', background: 'rgba(99, 102, 241, 0.15)', padding: '4px 10px', borderRadius: '20px', border: '1px solid rgba(99, 102, 241, 0.3)' }}>
              <Lock size={12} style={{ color: '#818cf8' }} />
              <span style={{ fontSize: '0.75rem', color: '#c7d2fe', fontWeight: '500' }}>
                Restricted Developer Access: Krish Goswami
              </span>
            </div>
          </div>

          <form onSubmit={handleDeveloperLogin} style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
            {authError && (
              <div style={{
                background: 'rgba(239, 68, 68, 0.15)',
                border: '1px solid rgba(239, 68, 68, 0.3)',
                padding: '10px 14px',
                borderRadius: '8px',
                color: '#fca5a5',
                fontSize: '0.82rem',
                display: 'flex',
                alignItems: 'center',
                gap: '8px'
              }}>
                <AlertCircle size={16} />
                {authError}
              </div>
            )}

            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label" style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Developer Key</span>
                <span style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>Default: krish@dev2026</span>
              </label>
              <div style={{ position: 'relative' }}>
                <input
                  type={showPassword ? 'text' : 'password'}
                  className="form-input"
                  placeholder="Enter developer password"
                  value={passwordInput}
                  onChange={e => setPasswordInput(e.target.value)}
                  autoFocus
                  required
                  style={{ paddingRight: '40px' }}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  style={{
                    position: 'absolute',
                    right: '12px',
                    top: '50%',
                    transform: 'translateY(-50%)',
                    background: 'none',
                    border: 'none',
                    color: 'var(--text-muted)',
                    cursor: 'pointer',
                    padding: 0
                  }}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              style={{ width: '100%', padding: '10px', justifyContent: 'center', fontWeight: '600' }}
              disabled={isLoggingIn}
            >
              {isLoggingIn ? 'Authenticating...' : 'Unlock Developer Session'}
            </button>
          </form>

          <div style={{ marginTop: '24px', textAlign: 'center', borderTop: '1px solid rgba(255, 255, 255, 0.08)', paddingTop: '16px' }}>
            <p style={{ fontSize: '0.74rem', color: 'var(--text-muted)', margin: 0 }}>
              Protected by HMAC-SHA256 Cryptographic Sessions &bull; WordPress Draft Enforcement &bull; Stealth Sync
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }}>
      {/* Top Navigation Bar */}
      <header className="app-header">
        <div className="app-header-inner">
          
          {/* Brand Logo & Name */}
          <div className="app-brand-area">
            <div style={{ 
              width: '38px', 
              height: '38px', 
              borderRadius: '10px', 
              background: 'linear-gradient(135deg, #00f0ff 0%, #6366f1 100%)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              boxShadow: '0 0 16px rgba(0, 240, 255, 0.4)',
              flexShrink: 0
            }}>
              <Activity size={20} color="#041019" />
            </div>
            <div>
              <h1 className="app-brand-title">
                PulsePublish <span style={{ color: '#00f0ff', fontSize: '0.78rem', fontWeight: '500' }}>AI News Engine</span>
              </h1>
              <span className="app-brand-subtitle">Multi-Site Automation &bull; WordPress Auto-Publisher</span>
            </div>

            {/* Site Switcher Dropdown */}
            <div style={{ position: 'relative', marginLeft: '4px' }}>
              <button
                type="button"
                onClick={() => setShowSiteMenu(!showSiteMenu)}
                className="app-site-btn"
                title="Switch Target Website"
              >
                <Globe size={14} color="#00f0ff" style={{ flexShrink: 0 }} />
                <span style={{ fontWeight: '600', maxWidth: '140px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {currentSite ? currentSite.name : 'All Websites'}
                </span>
                <ChevronDown size={14} color="var(--text-muted)" style={{ flexShrink: 0 }} />
              </button>

              {showSiteMenu && (
                <div 
                  className="glass-card"
                  style={{
                    position: 'absolute',
                    top: '115%',
                    left: 0,
                    minWidth: '260px',
                    zIndex: 200,
                    padding: '8px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '4px',
                    boxShadow: '0 12px 36px rgba(0, 0, 0, 0.7)'
                  }}
                >
                  <div style={{ padding: '6px 10px', fontSize: '0.72rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                    Active Website Focus
                  </div>
                  {sites.map(s => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => {
                        setSelectedSiteId(s.id);
                        setShowSiteMenu(false);
                      }}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        padding: '8px 12px',
                        borderRadius: '6px',
                        background: selectedSiteId === s.id ? 'rgba(0, 240, 255, 0.12)' : 'transparent',
                        border: 'none',
                        color: selectedSiteId === s.id ? '#00f0ff' : '#cbd5e1',
                        cursor: 'pointer',
                        textAlign: 'left',
                        fontSize: '0.84rem'
                      }}
                    >
                      <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {s.name}
                      </span>
                      {s.id === 1 && (
                        <span className="badge badge-cyan" style={{ fontSize: '0.65rem', padding: '1px 5px' }}>
                          Primary
                        </span>
                      )}
                    </button>
                  ))}

                  <button
                    type="button"
                    onClick={() => {
                      setSelectedSiteId(null);
                      setShowSiteMenu(false);
                    }}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      padding: '8px 12px',
                      borderRadius: '6px',
                      background: selectedSiteId === null ? 'rgba(0, 240, 255, 0.12)' : 'transparent',
                      border: 'none',
                      color: selectedSiteId === null ? '#00f0ff' : '#94a3b8',
                      cursor: 'pointer',
                      textAlign: 'left',
                      fontSize: '0.84rem'
                    }}
                  >
                    🌐 View All Websites
                  </button>

                  <div style={{ borderTop: '1px solid var(--border-subtle)', margin: '4px 0' }} />

                  <button
                    type="button"
                    onClick={() => {
                      setShowSiteMenu(false);
                      setActiveTab('sites');
                    }}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '6px',
                      padding: '8px 12px',
                      borderRadius: '6px',
                      background: 'transparent',
                      border: 'none',
                      color: '#818cf8',
                      cursor: 'pointer',
                      textAlign: 'left',
                      fontSize: '0.84rem',
                      fontWeight: '600'
                    }}
                  >
                    <Plus size={14} /> Manage Websites...
                  </button>
                </div>
              )}
            </div>
          </div>

          {/* Navigation Tabs */}
          <nav className="app-nav-container">
            <button 
              className={`btn btn-ghost app-nav-tab ${activeTab === 'sites' ? 'btn-secondary' : ''}`}
              onClick={() => setActiveTab('sites')}
            >
              <Globe size={15} /> Websites ({sites.length})
            </button>

            <button 
              className={`btn btn-ghost app-nav-tab ${activeTab === 'topics' ? 'btn-secondary' : ''}`}
              onClick={() => setActiveTab('topics')}
            >
              <Layers size={15} /> Topics ({displayTopics.length})
            </button>

            <button 
              className={`btn btn-ghost app-nav-tab ${activeTab === 'rules' ? 'btn-secondary' : ''}`}
              onClick={() => setActiveTab('rules')}
            >
              <Sliders size={15} /> Content Rules
            </button>

            <button 
              className={`btn btn-ghost app-nav-tab ${activeTab === 'drafts' ? 'btn-secondary' : ''}`}
              onClick={() => setActiveTab('drafts')}
              style={{ position: 'relative' }}
            >
              <FileText size={15} /> Review Queue
              {pendingDraftsCount > 0 && (
                <span className="badge badge-amber" style={{ padding: '1px 5px', fontSize: '0.68rem', marginLeft: '3px' }}>
                  {pendingDraftsCount}
                </span>
              )}
            </button>

            <button 
              className={`btn btn-ghost app-nav-tab ${activeTab === 'runs' ? 'btn-secondary' : ''}`}
              onClick={() => setActiveTab('runs')}
            >
              <PlayCircle size={15} /> Run & Logs
            </button>

            <button 
              className={`btn btn-ghost app-nav-tab ${activeTab === 'settings' ? 'btn-secondary' : ''}`}
              onClick={() => setActiveTab('settings')}
            >
              <SettingsIcon size={15} /> Settings
            </button>
          </nav>

          {/* Status Indicators, Developer Badge & Actions */}
          <div className="app-header-actions">
            {/* Global Real-Time Run Cost Pill */}
            <button
              type="button"
              onClick={() => handleOpenCostModal(null, null)}
              className="app-cost-badge"
              title={`Estimated cost: ${formatCostGlobal(unitCostUsd)}/post. Catalog total: ${formatCostGlobal(unitCostUsd * Math.max(1, displayTopics.filter(t => t.is_active).length))} across ${displayTopics.filter(t => t.is_active).length} topics. Click for real-time Token Economics.`}
            >
              <TrendingUp size={13} style={{ color: '#00f0ff', flexShrink: 0 }} />
              <span>
                Est. Run: <strong>{formatCostGlobal(unitCostUsd)}</strong> / post
              </span>
              <span className="app-cost-catalog-text" style={{ color: 'var(--text-muted)' }}>
                &bull; {formatCostGlobal(unitCostUsd * Math.max(1, displayTopics.filter(t => t.is_active).length))} catalog
              </span>
            </button>

            <span 
              className="app-wp-status" 
              style={{ 
                background: isWpConfigured ? 'rgba(16, 185, 129, 0.12)' : 'rgba(245, 158, 11, 0.12)',
                color: isWpConfigured ? '#34d399' : '#fbbf24',
                border: isWpConfigured ? '1px solid rgba(16, 185, 129, 0.3)' : '1px solid rgba(245, 158, 11, 0.3)'
              }}
              title={isWpConfigured ? 'WordPress credentials configured' : 'WordPress API key not set yet'}
            >
              <Globe size={12} style={{ flexShrink: 0 }} /> {isWpConfigured ? 'WP Connected' : 'WP Setup Needed'}
            </span>

            {/* Developer Status Badge */}
            <div 
              className="app-dev-badge"
              title="Authenticated Developer Session"
            >
              <Shield size={13} style={{ color: '#818cf8', flexShrink: 0 }} />
              <span>{developerName}</span>
              <button
                onClick={handleLogout}
                title="Log out developer session"
                style={{
                  background: 'none',
                  border: 'none',
                  color: '#94a3b8',
                  cursor: 'pointer',
                  padding: '2px',
                  display: 'flex',
                  alignItems: 'center',
                  marginLeft: '4px'
                }}
              >
                <LogOut size={12} />
              </button>
            </div>

            <button 
              className="btn btn-primary app-run-btn"
              onClick={() => handleTriggerRun(null)}
              disabled={batchStatus?.is_running}
            >
              {batchStatus?.is_running ? (
                <>
                  <RefreshCw size={14} className="animate-spin" style={{ flexShrink: 0 }} /> Running ({batchStatus.processed_topics}/{batchStatus.total_topics})
                </>
              ) : (
                <>
                  <Sparkles size={14} style={{ flexShrink: 0 }} /> Run Pipeline
                </>
              )}
            </button>
          </div>
        </div>
      </header>

      {/* Main Content View */}
      <main style={{ flex: 1, maxWidth: '1560px', width: '100%', margin: '0 auto', padding: '28px 20px' }}>
        {/* Floating Batch Notification Toast */}
        {batchToast && (
          <div style={{
            position: 'fixed',
            top: '20px',
            right: '20px',
            zIndex: 9999,
            background: 'rgba(4, 16, 25, 0.95)',
            border: '1px solid #00f0ff',
            color: '#fff',
            padding: '12px 18px',
            borderRadius: '10px',
            boxShadow: '0 8px 30px rgba(0, 240, 255, 0.3)',
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
            fontSize: '0.88rem'
          }}>
            <Sparkles size={16} style={{ color: '#00f0ff' }} />
            <span>{batchToast.message}</span>
            <button 
              onClick={() => setBatchToast(null)} 
              style={{ background: 'none', border: 'none', color: '#94a3b8', cursor: 'pointer', padding: 0 }}
            >
              <X size={14} />
            </button>
          </div>
        )}

        {/* Live Batch Execution Banner */}
        {batchStatus?.is_running && (
          <div className="glass-card" style={{
            padding: '16px 22px',
            marginBottom: '22px',
            background: 'linear-gradient(135deg, rgba(0, 240, 255, 0.09) 0%, rgba(99, 102, 241, 0.09) 100%)',
            border: '1px solid rgba(0, 240, 255, 0.45)',
            boxShadow: '0 0 30px rgba(0, 240, 255, 0.15)',
            borderRadius: '12px'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', marginBottom: '12px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                <span className="badge badge-cyan" style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', fontSize: '0.75rem', padding: '4px 10px' }}>
                  <RefreshCw size={12} className="animate-spin" /> Batch Pipeline Active
                </span>
                <strong style={{ color: '#fff', fontSize: '0.98rem' }}>
                  {batchStatus.site_name} &bull; Generating Article {batchStatus.current_topic_index} of {batchStatus.total_topics}
                </strong>
                {batchStatus.current_topic_name && (
                  <span style={{ color: '#00f0ff', fontWeight: '700', fontSize: '0.92rem' }}>
                    [{batchStatus.current_topic_name}]
                  </span>
                )}
                {batchStatus.current_step && (
                  <span style={{ color: '#38bdf8', fontSize: '0.84rem', fontStyle: 'italic', background: 'rgba(56, 189, 248, 0.1)', padding: '2px 8px', borderRadius: '4px' }}>
                    {batchStatus.current_step}
                  </span>
                )}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <button
                  className="btn btn-secondary"
                  onClick={() => setActiveTab('drafts')}
                  style={{ fontSize: '0.78rem', padding: '5px 12px' }}
                >
                  <FileText size={13} /> View Drafts ({displayDrafts.length})
                </button>
                <button
                  className="btn btn-ghost"
                  onClick={handleCancelBatch}
                  disabled={batchStatus.status === 'CANCELLING'}
                  style={{ fontSize: '0.78rem', padding: '5px 12px', color: '#f43f5e', border: '1px solid rgba(244, 63, 94, 0.3)' }}
                  title="Halt remaining topics in this batch"
                >
                  <X size={13} /> {batchStatus.status === 'CANCELLING' ? 'Halting...' : 'Stop Batch'}
                </button>
              </div>
            </div>

            {/* Progress Bar */}
            <div style={{ width: '100%', height: '8px', background: 'rgba(255, 255, 255, 0.08)', borderRadius: '4px', overflow: 'hidden' }}>
              <div style={{
                width: `${batchStatus.progress_percentage || 0}%`,
                height: '100%',
                background: 'linear-gradient(90deg, #00f0ff 0%, #6366f1 100%)',
                transition: 'width 0.4s ease-in-out',
                borderRadius: '4px'
              }} />
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '10px', fontSize: '0.8rem', color: 'var(--text-secondary)', flexWrap: 'wrap', gap: '8px' }}>
              <span>
                Progress: <strong>{batchStatus.processed_topics} of {batchStatus.total_topics}</strong> categories processed ({batchStatus.progress_percentage}%) &bull; {batchStatus.completed_topics} succeeded, {batchStatus.failed_topics} failed
              </span>
              {batchStatus.last_generated_post_title && (
                <span style={{ color: '#a5b4fc', maxWidth: '450px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                  Latest: <em>{batchStatus.last_generated_post_title}</em>
                </span>
              )}
            </div>
          </div>
        )}

        {/* Active Context Banner: Global Dashboard vs Dedicated Website Control Center */}
        <div className="glass-card" style={{
          padding: '16px 22px',
          marginBottom: '26px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: '16px',
          border: currentSite ? '1px solid rgba(0, 240, 255, 0.35)' : '1px solid var(--border-subtle)',
          background: currentSite ? 'rgba(0, 240, 255, 0.04)' : 'rgba(255, 255, 255, 0.02)'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '14px', flexWrap: 'wrap' }}>
            <div style={{
              width: '40px',
              height: '40px',
              borderRadius: '10px',
              background: currentSite 
                ? (currentSite.id === 1 ? 'linear-gradient(135deg, #00f0ff 0%, #6366f1 100%)' : 'linear-gradient(135deg, #6366f1 0%, #ec4899 100%)')
                : 'rgba(255, 255, 255, 0.08)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: currentSite ? '#041019' : '#cbd5e1'
            }}>
              <Globe size={20} />
            </div>

            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                <h3 style={{ fontSize: '1.2rem', color: '#fff', margin: 0, fontWeight: '700' }}>
                  {currentSite ? `${currentSite.name} Control Center` : 'Global Multi-Site Dashboard'}
                </h3>
                {currentSite ? (
                  <>
                    <span className="badge badge-cyan" style={{ fontSize: '0.72rem' }}>
                      Isolated Site #{currentSite.id}
                    </span>
                    {currentSite.id === 1 && (
                      <span className="badge badge-indigo" style={{ fontSize: '0.68rem' }}>
                        Primary
                      </span>
                    )}
                  </>
                ) : (
                  <span className="badge badge-purple" style={{ fontSize: '0.72rem' }}>
                    All Websites ({sites.length} Active)
                  </span>
                )}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginTop: '4px', fontSize: '0.8rem', color: 'var(--text-secondary)', flexWrap: 'wrap' }}>
                {currentSite ? (
                  <>
                    <span>Target: <strong style={{ color: '#38bdf8' }}>{currentSite.wp_url}</strong></span>
                    <span>&bull;</span>
                    <span><strong style={{ color: '#00f0ff' }}>{displayTopics.length}</strong> Topics (Isolated)</span>
                    <span>&bull;</span>
                    <span><strong style={{ color: '#fbbf24' }}>{displayDrafts.length}</strong> Review Drafts</span>
                    <span>&bull;</span>
                    <span>Auto-Push: <strong>{currentSite.auto_push_to_wp ? 'Immediate' : 'Review Gate'}</strong></span>
                  </>
                ) : (
                  <span>Managing {sites.length} connected websites. Click any website below to enter its isolated control center.</span>
                )}
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
            {currentSite ? (
              <>
                <button
                  className="btn btn-secondary"
                  onClick={() => setSelectedSiteId(null)}
                  style={{ fontSize: '0.82rem', padding: '7px 14px' }}
                  title="Return to aggregated overview of all websites"
                >
                  <Layers size={14} /> Switch to All Websites
                </button>

                <button
                  className="btn btn-primary"
                  onClick={() => handleTriggerRun(null)}
                  disabled={batchStatus?.is_running}
                  style={{ fontSize: '0.82rem', padding: '7px 14px' }}
                  title={`Run all ${displayTopics.filter(t => t.is_active).length} categories for ${currentSite.name}`}
                >
                  {batchStatus?.is_running && batchStatus?.site_id === currentSite.id ? (
                    <>
                      <RefreshCw size={14} className="animate-spin" /> Running ({batchStatus.processed_topics}/{batchStatus.total_topics})...
                    </>
                  ) : (
                    <>
                      <Zap size={14} style={{ color: '#00f0ff' }} /> Run All for {currentSite.name} ({displayTopics.filter(t => t.is_active).length})
                    </>
                  )}
                </button>
              </>
            ) : (
              <button
                className="btn btn-primary"
                onClick={() => setActiveTab('sites')}
                style={{ fontSize: '0.82rem', padding: '7px 14px' }}
              >
                <Globe size={14} /> Manage Connected Websites ({sites.length})
              </button>
            )}
          </div>
        </div>

        <TabErrorBoundary tabKey={`${activeTab}-${selectedSiteId || 'all'}`}>
        {activeTab === 'sites' && (
          <SiteManager 
            sites={sites} 
            selectedSiteId={selectedSiteId} 
            onSelectSite={(id, tab = 'topics') => {
              setSelectedSiteId(id);
              setActiveTab(tab);
            }} 
            onRefresh={fetchAllData} 
            onTriggerRun={handleTriggerRun} 
          />
        )}

        {activeTab === 'topics' && (
          <TopicManager 
            topics={displayTopics}
            selectedSiteId={selectedSiteId}
            sites={sites}
            settings={settings}
            batchStatus={batchStatus}
            onOpenCostModal={handleOpenCostModal}
            onSelectSite={(id, tab = 'topics') => {
              setSelectedSiteId(id);
              setActiveTab(tab);
            }}
            onRefresh={fetchAllData} 
            onTriggerRun={handleTriggerRun} 
          />
        )}

        {activeTab === 'rules' && (
          <ContentRulesEditor 
            rules={contentRules}
            siteName={currentSite?.name}
            onSaveRules={handleSaveContentRules} 
          />
        )}

        {activeTab === 'drafts' && (
          <DraftReviewQueue 
            drafts={displayDrafts} 
            settings={settings}
            selectedSiteId={selectedSiteId}
            onOpenCostModal={handleOpenCostModal}
            onSelectSite={(id, tab = 'drafts') => {
              setSelectedSiteId(id);
              setActiveTab(tab);
            }}
            onRefresh={fetchAllData} 
          />
        )}

        {activeTab === 'runs' && (
          <RunControlsAndLogs 
            topics={displayTopics}
            runLogs={selectedSiteId ? runLogs.filter(l => l.site_id === selectedSiteId) : runLogs}
            schedulerStatus={schedulerStatus}
            onTriggerRun={handleTriggerRun}
            onRefresh={fetchAllData}
            onToggleScheduler={handleToggleScheduler}
          />
        )}

        {activeTab === 'settings' && (
          <SystemSettings 
            settings={settings}
            onSaveSettings={handleSaveSettings}
            selectedSiteId={selectedSiteId}
            sites={sites}
            onRefresh={fetchAllData}
          />
        )}
        </TabErrorBoundary>
      </main>

      {/* Real-Time Token Economics & Full Pipeline Pricing Modal */}
      <CostBreakdownModal 
        isOpen={costModalOpen}
        onClose={() => setCostModalOpen(false)}
        topic={costModalTopic}
        draft={costModalDraft}
        settings={settings}
        onSaveSettings={handleSaveSettings}
        onNavigateSettings={() => setActiveTab('settings')}
        activeTopicsCount={displayTopics.filter(t => t.is_active).length}
      />

      {/* Footer */}
      <footer style={{ 
        borderTop: '1px solid var(--border-subtle)', 
        padding: '16px 24px', 
        fontSize: '0.8rem', 
        color: 'var(--text-muted)',
        background: 'rgba(7, 9, 14, 0.9)'
      }}>
        <div style={{ maxWidth: '1440px', margin: '0 auto', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
          <div>
            AI Medical/AI News Publisher &bull; Deduplication Engine &bull; Forced Draft Status &bull; Developed by Krish Goswami
          </div>
          <div style={{ display: 'flex', gap: '16px' }}>
            <a 
              href="/api/docs" 
              target="_blank" 
              rel="noopener noreferrer" 
              style={{ color: '#38bdf8', textDecoration: 'none', display: 'flex', alignItems: 'center', gap: '4px' }}
            >
              FastAPI Interactive API Docs <ExternalLink size={12} />
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
