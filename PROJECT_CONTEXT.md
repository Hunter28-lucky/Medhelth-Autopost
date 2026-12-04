# PulsePublish AI — Master Project Context & AI Handoff Manifest

> **Note for AI Coding Assistants**: This file contains the complete, authoritative architectural, environmental, and workflow state for the **Multi-Site AI-Powered Journalism Research & WordPress Auto-Publisher** system developed for **Krish Goswami**. Read this document to get instant, 360-degree context without re-analyzing the entire codebase.

---

## 1. Project Overview & Architecture

PulsePublish is a full-stack, multi-site automated publishing and intelligence platform. It autonomously discovers trending domain-specific news (clinical studies & healthcare for medical sites, human capital & enterprise leadership for workplace sites), synthesizes original high-authority draft articles via OpenRouter frontier free AI models, runs automated Yoast SEO 28.4 compliance audits to guarantee 100% green scores, checks semantic deduplication against all historical posts within the target site, and syncs approved drafts into WordPress sites via a stealth connector plugin (`Pulse Content Sync`).

```
┌────────────────────────────────────────────────────────────────────────┐
│                    REACT MULTI-SITE CONTROL DASHBOARD                  │
│           (Port 5173 / Single-Port Cloud Host on FastAPI '/')          │
│   Site Switcher │ Topics (241) │ Content Rules │ Review Queue │ Logs   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ REST API (/api/*) [SafeFetch Resilient]
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                    FASTAPI ASYNCHRONOUS BACKEND (Port 8081)            │
│  • Auth: Developer Password & HMAC-SHA256 Token (Krish Goswami)        │
│  • Multi-Site Core: Isolated Site ID routing (MedHealth/HR/CIOtech)    │
│  • Research Engine: PubMed/Europe PMC (Med), DDG HR, DDG Tech/Biz      │
│  • AI Engine: OpenRouter Free Cascade + 550–800w Procedural Fallback   │
│  • Dedup Engine: Site-Scoped TF-IDF + Heading/Slug/Template Anti-Coll. │
│  • Yoast SEO Engine: Self-Healing 100% Green Audit (<h5><strong>, No :)│
│  • DB: SQLite (publisher.db) + JSON Backup Export/Restore Endpoints    │
│  • Scheduler: APScheduler Background Cron Runner per Website           │
└───────────────┬──────────────────────┬───────────────────────┬─────────┘
                ▼                      ▼                       ▼
┌──────────────────────┐ ┌─────────────────────────┐ ┌─────────────────────────┐
│ SITE 1 MedHealthTime │ │ SITE 2 The HR Review    │ │ SITE 3 CIOtechinsight   │
│ • 69 Med Categories  │ │ • 60 HR Categories      │ │ • 112 Custom WP Cats    │
│ • post_status='draft'│ │ • post_status='draft'   │ │ • https://ciotechinsight│
└──────────────────────┘ └─────────────────────────┘ └─────────────────────────┘
```

---

## 2. Credentials & Environment Vault

| Key / Variable | Value / Configuration | Location |
|---|---|---|
| **Developer Name** | `Krish Goswami` | `backend/config.py` |
| **Developer Password** | `krish@dev2026` | `backend/.env`, `backend/config.py` |
| **OpenRouter API Key** | `sk-or-v1-1c05370f...` (Stored locally in `backend/.env`) | `backend/.env` |
| **Active AI Provider** | `openrouter` (100% Free Tier Cascade) | `backend/config.py` |
| **Primary Free Model** | `inclusionai/ling-3.0-flash-sante:free` | `backend/config.py` |
| **Site 1 (MedHealth Times)** | `http://sh012.global.temp.domains/~ttprdsmy/medhealthtimes` | ID 1, `managed_sites` |
| **Site 2 (The HR Review)** | `https://thehrreview.com` | ID 2, `managed_sites` |
| **Site 3 (CIOtechinsight)** | `https://ciotechinsight.com` (112 synced WP categories) | ID 3, `managed_sites` |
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
├── backend/
│   ├── .env                    # Local secrets (ignored by git for secret scanning)
│   ├── .env.example            # Sample environment variables
│   ├── config.py               # Pydantic-style system settings & defaults
│   ├── database.py             # SQLite async engine, WAL mode, composite unique indexes
│   ├── models.py               # ManagedSite, Topic, ContentRule, ResearchArticle, GeneratedPost, PipelineRun
│   ├── publisher.db            # Seeded SQLite database (3+ sites, 241 topics, isolated rules)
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
│   │   ├── wp_client.py        # WordPress REST client (HTTPS/301 POST preservation, custom cat support)
│   │   └── yoast_optimizer.py  # Yoast SEO 28.4 compliance & self-healing H5/no-colon auto-fixer
│   └── tests/                  # 14 Pytest test suites including multisite isolation (100% passing)
├── frontend/
│   ├── dist/                   # Production React build (served by FastAPI at '/')
│   ├── src/
│   │   ├── App.jsx             # Main dashboard layout, site switcher, safeFetchJson resilience
│   │   ├── apiClient.js        # Global fetch interceptor (appends Bearer token)
│   │   ├── components/
│   │   │   ├── TopicManager.jsx        # 129 categories manager, keyword editor, bulk import
│   │   │   ├── ContentRulesEditor.jsx  # Tone, word count, style cloner, site-specific rules
│   │   │   ├── DraftReviewQueue.jsx    # Review gate, preview modal, Yoast score pills
│   │   │   ├── YoastSeoInspector.jsx   # Live Yoast SEO & readability audit modal
│   │   │   ├── RunControlsAndLogs.jsx  # Manual triggers, execution logs, live stream
│   │   │   ├── SiteManager.jsx         # Multi-site configuration, health check & test connection
│   │   │   └── SystemSettings.jsx      # OpenRouter key, WP keys, scheduler toggle
├── wp-plugin/
│   ├── pulse-content-sync.zip  # Compiled distributable WordPress stealth plugin (v2.8.4)
│   └── ai-news-publisher/      # Plugin source code (v2.8.4 by Krish Goswami)
```

---

## 4. Multi-Site Architecture & Zero-Collision Isolation

The system hosts multiple independent publications within a single unified backend and dashboard while maintaining 100% data and editorial isolation:

### A. Managed Sites Taxonomy
1. **MedHealth Times (`site_id = 1`)**:
   - Target URL: `http://sh012.global.temp.domains/~ttprdsmy/medhealthtimes`
   - Niche: Clinical research, medical breakthroughs, biotechnology, pharmaceutical news.
   - Topics: 69 active medical categories.
2. **The HR Review (`site_id = 2`)**:
   - Target URL: `https://thehrreview.com`
   - Niche: Strategic Human Resources, workplace leadership, talent management, employee experience, and HR technology.
   - Topics: 60 active HR categories.
3. **CIOtechinsight (`site_id = 3`)**:
   - Target URL: `https://ciotechinsight.com`
   - Niche: Enterprise IT, Cloud, Cybersecurity, AR/VR, AI, GRC, and digital leadership (`domain_mode = "tech_business"`).
   - Topics: 112 WordPress-synced categories (preserved cleanly with `preserve_custom_categories=True`).
4. **Custom Added Sites (`site_id >= 4`)**:
   - Added seamlessly through **Manage Websites** with 1-click WordPress connection testing (`/api/sites/test-connection`), live WordPress category syncing (`POST /api/sites/{id}/sync-categories`), and auto-created isolated `ContentRule` defaults.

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

### C. WordPress Stealth Connector (`Pulse Content Sync` v2.8.4)
- Located in `wp-plugin/ai-news-publisher/` and packaged as `pulse-content-sync.zip`.
- **Endpoints**: `/wp-json/pulse-sync/v1/posts` and `/wp-json/pulse-sync/v1/health`.
- **Stealth Architecture**: Completely white-labeled as "Pulse Content Sync by Krish Goswami" with zero AI disclosures on the WordPress site.
- **Direct Download**: Served directly at `https://anaya-web-post-ting-agent.onrender.com/pulse-content-sync.zip` for 1-click installation.
- **Draft Guarantee**: Posts are strictly inserted with `post_status => 'draft'`.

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
5. **Recent Changes Log (Dec 2026)**:
   - Upgraded multi-site management UI (`SiteManager.jsx`, `SystemSettings.jsx`) with seamless add/edit/test-connection, 1-click WordPress category sync, and JSON workspace backup/restore.
   - Fixed zero-overlap variation across consecutive posts (`procedural_writer.py`, `dedup_engine.py`).
   - Updated target article length to **550–800 words**, subheadings from `<h6><strong>` to **`<h5><strong>`**, stripped all editorial colons (`:`) from titles/meta/excerpts/headings/body text, fixed `?.` punctuation and acronym casing (`AR VR`), and synced Render live Site #3 (`CIOtechinsight`, 112 topics) cleanly into `backend/publisher.db`.

---

## 7. How to Run Locally & Verify

```bash
# 1. Start backend
PYTHONPATH=. ./backend/venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8081

# 2. Start frontend dev server
cd frontend && npm run dev -- --host 127.0.0.1 --port 5173

# 3. Or launch both in 1 click (macOS)
./start.command

# 4. Run test suite
PYTHONPATH=. ./backend/venv/bin/pytest backend/tests/ -v

# 5. Build production frontend
npm --prefix frontend run build
```
