# PulsePublish AI — Master Project Context & AI Handoff Manifest

> **Note for AI Coding Assistants**: This file contains the complete, authoritative architectural, environmental, and workflow state for the **Multi-Site AI-Powered Journalism Research & WordPress Auto-Publisher** system developed for **Krish Goswami**. Read this document to get instant, 360-degree context without re-analyzing the entire codebase.

---

## 1. Project Overview & Architecture

PulsePublish is a full-stack, multi-site automated publishing and intelligence platform. It autonomously discovers trending domain-specific news (clinical studies & healthcare for medical sites, human capital & enterprise leadership for workplace sites), synthesizes original high-authority draft articles via OpenRouter frontier free AI models, runs automated Yoast SEO 28.4 compliance audits to guarantee 100% green scores, checks semantic deduplication against all historical posts within the target site, and syncs approved drafts into WordPress sites via a stealth connector plugin (`Pulse Content Sync`).

```
┌────────────────────────────────────────────────────────────────────────┐
│                    REACT MULTI-SITE CONTROL DASHBOARD                  │
│           (Port 5173 / Single-Port Cloud Host on FastAPI '/')          │
│   Site Switcher │ Topics (421) │ Content Rules │ Review Queue │ Logs   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ REST API (/api/*) [SafeFetch Resilient]
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                    FASTAPI ASYNCHRONOUS BACKEND (Port 8081)            │
│  • Auth: Developer Password & HMAC-SHA256 Token (Krish Goswami)        │
│  • Multi-Site Core: Isolated Site ID routing (6 Connected Sites)       │
│  • Research Engine: PubMed/Europe PMC (Med), DDG HR, DDG Tech/Biz      │
│  • AI Engine: OpenRouter Free Cascade + 550–800w Procedural Fallback   │
│  • Dedup Engine: Site-Scoped TF-IDF + Heading/Slug/Template Anti-Coll. │
│  • Yoast SEO Engine: Self-Healing 100% Green Audit (<h5><strong>, No :)│
│  • DB: SQLite (publisher.db) + JSON Backup Export/Restore Endpoints    │
│  • Scheduler: APScheduler Background Cron Runner per Website           │
└───────────────┬──────────────────────┬───────────────────────┬─────────┘
                ▼                      ▼                       ▼
┌──────────────────────┐ ┌─────────────────────────┐ ┌─────────────────────────┐
│ SITES 1 & 6 (Medical)│ │ SITES 2 & 5 (HR/Work)   │ │ SITES 3 & 4 (Tech/GRC)  │
│ • MedHealthTimes (69)│ │ • The HR Review (60)    │ │ • CIOtechinsight (112)  │
│ • Medline👀 (71)     │ │ • HR TechInsight (56)   │ │ • GRC TechInsight (53)  │
└──────────────────────┘ └─────────────────────────┘ └─────────────────────────┘
                                    ▲
                                    │ One-Way Push (Terminal Only)
┌───────────────────────────────────┴────────────────────────────────────┐
│        TERMINAL-ONLY DOWNTIME SHIELD CLI (./pulse-shield)              │
│  • Pushes prevented downtime/error counts & incident logs to WP /shield │
│  • WordPress UI is strictly Read-Only + 1-Click Executive PDF Report   │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Credentials & Environment Vault

| Key / Variable | Value / Configuration | Location |
|---|---|---|
| **Developer / Sole Owner** | `Krish Goswami` (also known as `Harsh Bardhan Kumar`) | `backend/config.py`, `wp-plugin/` |
| **Developer Password** | `krish@dev2026` | `backend/.env`, `backend/config.py` |
| **OpenRouter API Key** | `sk-or-v1-1c05370f...` (Stored locally in `backend/.env`) | `backend/.env` |
| **Active AI Provider** | `openrouter` (100% Free Tier Cascade) | `backend/config.py` |
| **Primary Free Model** | `inclusionai/ling-3.0-flash-sante:free` | `backend/config.py` |
| **Site 1 (MedHealth Times)** | `https://medhealthtimes.com` (69 topics) | ID 1, `managed_sites` |
| **Site 2 (The HR Review)** | `https://thehrreview.com` (60 topics) | ID 2, `managed_sites` |
| **Site 3 (CIOtechinsight)** | `https://ciotechinsight.com` (112 synced WP categories) | ID 3, `managed_sites` |
| **Site 4 (GRC)** | `https://grctechinsight.com` (53 synced WP categories) | ID 4, `managed_sites` |
| **Site 5 (HR)** | `https://hrtechinsight.com` (56 synced WP categories) | ID 5, `managed_sites` |
| **Site 6 (Medline👀)** | `https://medlinereview.com` (71 synced WP categories) | ID 6, `managed_sites` |
| **WordPress API Sync Key** | `k60pRp6jNGAf9CdjexXHfsofXGqzlyoq` (Shared across connected sites) | `backend/.env` / DB |
| **WordPress Headers** | `X-Pulse-Sync-Key` / `X-WP-AI-Key` | `backend/services/wp_client.py` |
| **GitHub Repository** | `https://github.com/Hunter28-lucky/Medhelth-Autopost.git` | Remote `origin/main` |
| **Render Cloud URL** | `https://anaya-web-post-ting-agent.onrender.com` | Render.com Docker Deploy |

---

## 3. Directory Map & Component Roles

```
web post/
├── AGENTS.md                   # Global agent workspace instructions & conventions
├── PROJECT_CONTEXT.md          # This master context & handoff documentation
├── DEPLOYMENT.md               # Production hosting & Docker guide
├── Dockerfile                  # Multi-stage build (Node 20 React build + Python 3.10)
├── render.yaml                 # Render.com Blueprint (zero-config cloud deploy)
├── build.sh                    # Linux/Render native build script
├── start.command               # Double-clickable macOS launcher
├── start.sh                    # Linux/macOS shell launcher
├── pulse-publish               # Fast concurrent terminal CLI to generate & push posts to 1 or all 6 sites
├── pulse-shield                # Terminal-only launcher for Downtime Shield CLI
├── backend/
│   ├── .env                    # Local secrets (ignored by git for secret scanning)
│   ├── .env.example            # Sample environment variables
│   ├── cli_publish.py          # Concurrent terminal publisher (sync, test, run across all sites)
│   ├── cli_shield.py           # Terminal-only one-way Downtime Shield CLI controller
│   ├── config.py               # Pydantic-style system settings & defaults
│   ├── database.py             # SQLite async engine, WAL mode, composite unique indexes
│   ├── models.py               # ManagedSite, Topic, ContentRule, ResearchArticle, GeneratedPost, PipelineRun
│   ├── publisher.db            # Seeded SQLite database (6 sites, 421 topics, isolated rules)
│   ├── requirements.txt        # Python dependencies (includes lxml_html_clean)
│   ├── schemas.py              # Defensively nullable Pydantic request/response schemas
│   ├── seed_user_categories.py # Category seed scripts for MedHealth Times and The HR Review
│   ├── main.py                 # FastAPI routes, auth, workspace backup/restore, static serving
│   ├── services/
│   │   ├── auth_service.py     # HMAC-SHA256 token issuance & validation
│   │   ├── dedup_engine.py     # Site-scoped TF-IDF + template/heading/slug anti-overlap engine
│   │   ├── free_search_provider.py # 3-domain search routing (Medical vs HR/Workforce vs Tech/Biz)
│   │   ├── generator_engine.py # 3-domain prompts, H5 cleanup, colon stripper, 550–800w target
│   │   ├── procedural_writer.py# Combinatorial 550–800w zero-overlap writer (H5, no ':', acronyms)
│   │   ├── openrouter_client.py# OpenRouter free cascade with robust JSON parser & token economics
│   │   ├── pipeline.py         # 5-stage research -> AI -> Dedup -> Yoast -> WP engine with site isolation
│   │   ├── research_engine.py  # Article crawler, trafilatura, key fact extractor
│   │   ├── scheduler.py        # APScheduler background runner per site
│   │   ├── search_providers.py # Provider factory (free_online, serpapi, newsapi)
│   │   ├── wp_client.py        # WordPress REST client (HTTPS/301 POST preservation, custom cat & shield support)
│   │   └── yoast_optimizer.py  # Yoast SEO 28.4 compliance & self-healing H5/no-colon auto-fixer
│   └── tests/                  # Pytest suites (multisite isolation, Yoast, Downtime Shield, etc.)
├── frontend/
│   ├── dist/                   # Production React build (served by FastAPI at '/')
│   ├── src/
│   │   ├── App.jsx             # Main dashboard layout, site switcher, safeFetchJson resilience
│   │   ├── apiClient.js        # Global fetch interceptor (appends Bearer token)
│   │   ├── components/
│   │   │   ├── TopicManager.jsx        # Categories manager, keyword editor, bulk import
│   │   │   ├── ContentRulesEditor.jsx  # Tone, word count, style cloner, site-specific rules
│   │   │   ├── DraftReviewQueue.jsx    # Review gate, preview modal, Yoast score pills
│   │   │   ├── YoastSeoInspector.jsx   # Live Yoast SEO & readability audit modal
│   │   │   ├── RunControlsAndLogs.jsx  # Manual triggers, execution logs, live stream
│   │   │   ├── SiteManager.jsx         # Multi-site configuration, health check & test connection
│   │   │   └── SystemSettings.jsx      # OpenRouter key, WP keys, scheduler toggle
├── wp-plugin/
│   ├── pulse-content-sync.zip  # Compiled distributable WordPress stealth plugin (v2.9.0)
│   └── ai-news-publisher/      # Plugin source code (v2.9.0, owned by Krish Goswami / Harsh Bardhan Kumar)
│       └── includes/
│           ├── class-admin-settings.php
│           ├── class-api-endpoint.php
│           ├── class-post-creator.php
│           └── class-uptime-shield.php # Read-only Downtime Shield + Executive PDF report
```

---

## 4. Multi-Site Architecture & Zero-Collision Isolation

The system hosts multiple independent publications within a single unified backend and dashboard while maintaining 100% data and editorial isolation:

### A. Managed Sites Taxonomy (6 Active Sites, 421 Topics)
1. **MedHealth Times (`site_id = 1`, slug `medhealthtimes`)**:
   - Target URL: `https://medhealthtimes.com`
   - Niche: Clinical research, medical breakthroughs, biotechnology, pharmaceutical news.
   - Topics: 69 active medical categories.
2. **The HR Review (`site_id = 2`, slug `thehrreview`)**:
   - Target URL: `https://thehrreview.com`
   - Niche: Strategic Human Resources, workplace leadership, talent management, employee experience, and HR technology.
   - Topics: 60 active HR categories.
3. **CIOtechinsight (`site_id = 3`, slug `ciotechinsight`)**:
   - Target URL: `https://ciotechinsight.com`
   - Niche: Enterprise IT, Cloud, Cybersecurity, AR/VR, AI, GRC, and digital leadership (`domain_mode = "tech_business"`).
   - Topics: 112 WordPress-synced categories (preserved cleanly with `preserve_custom_categories=True`).
4. **GRC (`site_id = 4`, slug `grc`)**:
   - Target URL: `https://grctechinsight.com`
   - Niche: Governance, Risk, Compliance, cybersecurity, enterprise technology.
   - Topics: 53 WordPress-synced categories.
5. **HR (`site_id = 5`, slug `hr`)**:
   - Target URL: `https://hrtechinsight.com`
   - Niche: HR technology, workforce trends, talent & leadership.
   - Topics: 56 WordPress-synced categories.
6. **Medline👀 (`site_id = 6`, slug `medline`)**:
   - Target URL: `https://medlinereview.com`
   - Niche: Medical review, clinical breakthroughs, healthcare news.
   - Topics: 71 WordPress-synced categories.
7. **Custom Added Sites (`site_id >= 7`)**:
   - Added seamlessly through **Manage Websites** with 1-click WordPress connection testing (`/api/sites/test-connection`), live WordPress category syncing (`POST /api/sites/{id}/sync-categories`), and auto-created isolated `ContentRule` defaults. Always sync live Render additions into `backend/publisher.db` before pushing.

### B. Database Schema & Composite Unique Indexes
- SQLite index `uq_topics_site_id_name ON topics (site_id, name)`:
  Categories with shared generic names across websites (e.g. *Featured, Blogs, Headline News, Insights, Must Read, News, popular, Press Release, Profile, Top Stories, Trending, Uncategorized, Xclusive Articles*) coexist cleanly without collisions or database integrity crashes.
- All database queries for topics, content rules, drafts, and pipeline logs filter strictly by `site_id`.

### C. Zero-Collision Search & Generation Routing
- **Search Engine Routing (`backend/services/free_search_provider.py`)**:
  - `_is_hr_workforce_query()` detects HR/workplace topics and routes them exclusively to DuckDuckGo workplace/HR news, completely bypassing medical feeds (NCBI PubMed, Europe PMC, clinical RSS).
  - Medical indicator negative checks prevent false positives (e.g., "Cancer Screening" is never mistakenly routed as an HR "Screening" query).
- **Deduplication Engine Isolation (`backend/services/dedup_engine.py`)**:
  - Both pre-generation URL/headline checks and post-generation Scikit-Learn TF-IDF cosine similarity checks are scoped strictly to `post.site_id == site_id`.
  - Articles from The HR Review are never compared against MedHealth Times articles, preventing false duplicate flags.
- **Dedicated 3-Domain Procedural & LLM Generators (`generator_engine.py` + `procedural_writer.py`)**:
  - Supports `medical`, `hr`, and `tech_business` domain modes cleanly without medical leakage onto HR or enterprise sites.
  - Strictly enforces **550–800 words**, **`<h5><strong>Heading Title</strong></h5>`** subheadings (Classic Editor `H5 » STRONG`), **zero editorial colons (`:`)** in titles, meta titles, meta descriptions, excerpts, headings, or post body paragraphs, and uppercase acronym normalization (`AI`, `AR`, `VR`, `HR`, `IT`, `GRC`, `API`).
  - Anti-overlap variation engine chooses non-overlapping focus keyphrases, headline patterns, opening/middle/closing sections (`C(10, 7)` modules + topic-anchored paragraphs), and deduplicated slugs across consecutive posts.
- **WordPress Publishing Routing (`backend/services/pipeline.py`, `wp_client.py`, `class-post-creator.php`)**:
  - Pushes route dynamically to the target site's `wp_url` with HTTP->HTTPS 301 redirect POST preservation (`allow_redirects=False` re-POST).
  - Custom sites (`site_id not in (1, 2)`) pass `preserve_custom=True` so WP categories map 1-to-1 instead of forcing medical normalization.
  - `Pulse Content Sync` WordPress plugin normalizes headings strictly to `<h5><strong>...</strong></h5>` and creates drafts (`post_status => 'draft'`).

---

## 5. Key Subsystems & Technical Details

### A. Free AI Engine & OpenRouter Cascade
- Located in `backend/services/openrouter_client.py`.
- **Primary Model**: `inclusionai/ling-3.0-flash-sante:free` (Specialized in medical & healthcare).
- **Fallback Cascade**:
  1. `inclusionai/ling-3.0-flash-sante:free`
  2. `nex-agi/nex-n2.5-pro:free`
  3. `nex-agi/nex-n2.5-mini:free`
  4. `google/gemma-4-31b-it:free`
  5. `openrouter/free`
- **Resilience**:
  - Automatically strips reasoning tags (`<think>...</think>`).
  - Regex `\{.*\}` multi-line extraction for robust JSON parsing.
  - Automatically cascades on HTTP 429 rate limits or HTTP 502 model overloads.
  - Fallback deterministic sandboxes (separate medical and HR sandboxes).

### B. Yoast SEO 28.4 Compliance Engine
- Located in `backend/services/yoast_optimizer.py`.
- Evaluates 8 SEO criteria and 6 Readability criteria:
  - Focus keyphrase in SEO title, meta description (135–155 chars), URL slug, introduction paragraph, and subheadings.
  - Keyphrase density between 1.0% and 2.5%.
  - Flesch Reading Ease score calculation.
  - Transition words percentage ($\ge 30\%$).
  - Paragraph length ($\le 150$ words) and sentence length ($\le 20$ words for 75%+).
- Includes **Auto-Fixer (`auto_fix_draft_to_green`)**: Automatically injects missing focus keyphrase and transition words to guarantee 100% Green lights.

### C. WordPress Stealth Connector (`Pulse Content Sync` v2.9.0)
- Located in `wp-plugin/ai-news-publisher/` and packaged as `pulse-content-sync.zip` (also mirrored to `wp-plugin/ai-news-publisher.zip`, `frontend/public/`, and `frontend/dist/` via `wp-plugin/package-plugin.sh`).
- **Endpoints**: `/wp-json/pulse-sync/v1/post` (and `/posts`), `/health`, `/inspect`, `/categories`, and `GET`/`POST /shield` (with legacy `/wp-json/ai-news-publisher/v1/*` compatibility).
- **Stealth & Ownership Architecture**: Solely created and completely owned by **Krish Goswami (also known as Harsh Bardhan Kumar)** (`© 2026 Krish Goswami. All Rights Reserved.`), with zero AI prompt or scraping disclosures on WordPress.
- **Direct Download**: Served directly at `https://anaya-web-post-ting-agent.onrender.com/pulse-content-sync.zip` for 1-click installation.
- **Draft Guarantee**: Posts are strictly inserted with `post_status => 'draft'`.

### D. Read-Only Downtime Shield & Terminal-Only CLI (`./pulse-shield`)
- **WordPress Plugin Display (`wp-plugin/ai-news-publisher/includes/class-uptime-shield.php`)**:
  - Surfaces read-only outage & error prevention counts on **Plugins → Downtime Shield**, **Settings → Pulse Sync** header pill, **Settings → Downtime Shield** (`options-general.php?page=pulse-sync-shield`), **WP Admin Dashboard Widget**, **Admin Bar Pill**, `[pulse_downtime_shield]` shortcode, and a standalone **Open Shareable Report Page** (`?pulse-protection-report=1`).
  - **1-Click Executive PDF Report**: Both the WP Admin Shield page and `?pulse-protection-report=1` include a **Download Full PDF Report** button (`@media print` A4 layout) displaying total errors prevented, critical outages averted, downtime saved, and an incident-by-incident breakdown of root cause, visitor/business impact averted, and how Pulse Shield + terminal intervention prevented/resolved each failure.
  - **One-Way Security Model**: Strictly read-only on WordPress — zero HTML forms, zero edit/reset controls, and zero reverse connections or terminal access back to the developer's machine.
- **Terminal-Only Control (`./pulse-shield` + `backend/cli_shield.py`)**:
  - Uses `WordPressClient.get_shield_status()` and `WordPressClient.update_shield()` (`backend/services/wp_client.py`) to communicate one-way from the Antigravity/local terminal to any site's `/wp-json/pulse-sync/v1/shield` endpoint using `X-Pulse-Sync-Key` (plus optional `X-Pulse-Shield-Key` / `PULSE_SHIELD_WRITE_KEY`).
  - Commands: `./pulse-shield sites`, `ping --site <id|slug|name>`, `status`, `prevent --count N --type ... --severity ... --minutes M --date "YYYY-MM-DD HH:MM:SS" --note ... [--cause ... --prevention ... --impact ...]`, `set`, `reset`, and `interactive` (also accepts `--url <wp_url>` directly).

### E. Fast Concurrent Terminal Publisher (`./pulse-publish` + `backend/cli_publish.py`)
- **Purpose**: Eliminates slow sequential runs and Render-to-WP cloud firewall timeouts when publishing or managing sites directly from the terminal, while running the **exact same full-quality pipeline**.
- **How it stays fast without sacrificing quality**:
  1. **1-Second OpenRouter Preflight (`_check_openrouter_preflight`)**: Tests OpenRouter once upfront; if an expired/invalid key returns `HTTP 401`, it skips redundant multi-model cascade retries across all 6 sites and goes directly to the 550–800w `procedural_writer` (still running full live research, TF-IDF dedup, `<h5><strong>` normalization, zero-colon stripping, and `yoast_optimizer` 100% Green auto-fix). If OpenRouter is valid, it uses OpenRouter normally.
  2. **Concurrent Per-Site Async Execution**: Uses isolated `AsyncSessionLocal()` sessions per site via `asyncio.gather()` and non-blocking `asyncio.to_thread()` for `WordPressClient.submit_draft_post()`, generating & pushing across all 6 websites in parallel (~15–25s instead of several minutes).
  3. **Live Render Sync (`./pulse-publish sync`)**: Pulls the latest sites, content rules, and topics from Render (`export-backup`) into `backend/publisher.db` and truncates the SQLite WAL cleanly in 1 command.

---

## 6. Mandatory Data Persistence Rule & Solved Gotchas

> [!IMPORTANT]
> **NEVER OVERWRITE USER'S LIVE WEBSITE OR SETTINGS CHANGES**
> Render's free plan uses ephemeral container storage seeded on deploy from `backend/publisher.db` in Git.
> - **Before every push/deploy**: Sync any manually added websites, synced categories/topics, `content_rules`, or settings from the live Render backend (`https://anaya-web-post-ting-agent.onrender.com/api/system/export-backup` or `/api/sites` + `/api/topics`) into local `backend/publisher.db` BEFORE committing and pushing to `origin/main` so manual changes (e.g., `CIOtechinsight` Site #3, custom topics, rules, keys) are NEVER wiped out!
> - **Never clobber manual DB records on startup**: `seed_initial_data()` and `_migrate_sqlite_schema()` must only insert missing defaults or upgrade untouched legacy rule values (`450/520`, `<h6>`), never overwrite existing user-configured `wp_url`, `wp_api_key`, site settings, or custom site categories.
> - **Dashboard Backup/Restore**: Users can export and re-import their complete workspace configuration anytime via Settings -> **Workspace Backup & Restore** (`GET /api/system/export-backup`, `POST /api/system/import-backup`).

1. **Pydantic v2 Nullable DB Fields**:
   - Pydantic v2 raises `ValidationError` when an existing DB column is `NULL` unless the field is explicitly `Optional[T] = None` or has a default factory.
   - All response schemas in `backend/schemas.py` (`SiteResponse`, `TopicResponse`, `ContentRuleResponse`, `GeneratedPostResponse`, `RunLogResponse`) use defensive `Optional` typing and default factories to prevent 500 crashes.
2. **Frontend Multi-Request Resilience (`safeFetchJson`)**:
   - In `frontend/src/App.jsx`, avoid raw `Promise.all([fetch().then(r => r.json())])` because a single non-200 response will cause the entire promise chain to reject and blank out the UI.
   - `safeFetchJson` catches individual network errors and returns `null`, allowing sites, topics, and drafts to load reliably even if one ancillary endpoint fails.
3. **Database Unique Constraints in Multi-Site**:
   - When multiple sites share category names (e.g. "Featured", "Trending"), global unique indexes on `topics(name)` cause SQLite `IntegrityError`. Always use composite unique index `(site_id, name)`.
4. **GitHub Push Protection (Secret Scanning)**:
   - Never commit raw plaintext API keys (e.g. `sk-or-v1-...`) to Git. Keep secrets in `backend/.env` (which is git-ignored) and use `sync: false` in `render.yaml`.
5. **Render Cloud Outbound Timeout vs Local Workspace Push**:
   - `WordPressClient.submit_draft_post()` is synchronous; calling `POST /api/drafts/{id}/action` (`push_to_wp`) on Render's single uvicorn worker can time out (60s+) if the WordPress host firewall blocks/throttles Render's cloud IP. From the Antigravity/local terminal, **always prefer `./pulse-publish run` or `WordPressClient` directly from the workspace**, which connects cleanly to all 6 WordPress sites (~2–3s connectivity check, ~22s to push all 6 drafts).
6. **OpenRouter HTTP 401 Key Rotation**:
   - If OpenRouter returns `HTTP 401: User not found`, cascade retries across 5 models add latency before falling back to `procedural_writer.py`. Update `OPENROUTER_API_KEY` in `backend/.env` & Render env vars when rotating keys; `./pulse-publish run` automatically preflights once and avoids wasted 401 retries.
7. **Recent Changes Log (Dec 2026)**:
   - Upgraded multi-site management UI (`SiteManager.jsx`, `SystemSettings.jsx`) with seamless add/edit/test-connection, 1-click WordPress category sync, and JSON workspace backup/restore.
   - Fixed zero-overlap variation across consecutive posts (`procedural_writer.py`, `dedup_engine.py`).
   - Updated target article length to **550–800 words**, subheadings from `<h6><strong>` to **`<h5><strong>`**, stripped all editorial colons (`:`) from titles/meta/excerpts/headings/body text, fixed `?.` punctuation and acronym casing (`AR VR`), and synced Render live Site #3 (`CIOtechinsight`, 112 topics) cleanly into `backend/publisher.db`.
   - Added **Read-Only Downtime & Error Prevention Shield** (`class-uptime-shield.php`, `/shield` REST endpoints, Executive PDF report on `?pulse-protection-report=1` & WP Admin, sole ownership/copyright attribution for **Krish Goswami / Harsh Bardhan Kumar**) and terminal-only `./pulse-shield` CLI (`backend/cli_shield.py`, `WordPressClient.get_shield_status`/`update_shield`, verified in `backend/tests/test_downtime_shield.py`).
   - Synced all **6 live websites** (`MedHealth Times`, `The HR Review`, `CIOtechinsight`, `GRC`, `HR`, `Medline👀` — 421 total topics & rules) from Render into `backend/publisher.db` so future deploys preserve every manual site and category.
   - Generated & pushed 1 fresh draft post to every connected website (`MedHealth Times` WP `#3367`, `The HR Review` WP `#4296`, `CIOtechinsight` WP `#3385`, `GRC` WP `#4106`, `HR` WP `#3648`, `Medline👀` WP `#3311`) and added `./pulse-publish` (`backend/cli_publish.py` + `backend/tests/test_cli_publish.py`) for fast 1-command concurrent terminal publishing.

---

## 7. Fast Terminal-Only Operations Playbook & Local Verification

```bash
# A. Fast Terminal Publishing & Site Sync (All 6 Websites)
./pulse-publish sync                       # Sync latest sites/topics/rules from Render into publisher.db
./pulse-publish test                       # Concurrently test WP plugin connectivity across all 6 sites (~3s)
./pulse-publish run --site all             # Generate 1 Yoast-Green draft per site & push all 6 concurrently
./pulse-publish run --site grc --topic "Cloud Security"  # Target a single website & topic

# B. Terminal-Only Downtime Shield Management (One-Way -> WordPress)
./pulse-shield sites                       # List all 6 sites
./pulse-shield status --site grc           # Read current prevented count & events
./pulse-shield prevent --site grc --count 1 --type "Internal Server Error (500)" --severity critical --minutes 60 --note "Resolved fault"

# C. Standard Local Dev & Test Suite
PYTHONPATH=. ./backend/venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8081
cd frontend && npm run dev -- --host 127.0.0.1 --port 5173
./start.command
PYTHONPATH=. python3 -m pytest backend/tests/test_cli_publish.py backend/tests/test_downtime_shield.py backend/tests/test_multisite.py backend/tests/test_auth.py -v
npm --prefix frontend run build
```
