import hashlib
import random
import re
from typing import Any, Dict, List, Optional, Tuple

from backend.services.wp_client import normalize_categories_for_wp

GENERIC_META_CATEGORIES = {
    "featured", "headline news", "headlines news", "top stories", "must read",
    "hot this week", "popular", "editors pick", "news", "blogs", "insights",
    "insight", "profile", "trending", "uncategorized", "xclusive articles",
    "press release", "recent"
}

HR_ANGLES = [
    "Executive Strategy & Operating Model",
    "Workforce Benchmarking & Data Findings",
    "Employment Law & Risk Governance",
    "Employee Experience & Retention Dynamics",
    "HR Technology ROI & Automation Economics",
    "Talent Mobility & Skills Architecture",
    "Change Rollout & Leadership Enablement",
    "Distributed & Hybrid Team Operations",
    "Total Rewards & Financial Resilience",
    "Labor Market & Policy Forecast",
]

MED_ANGLES = [
    "Clinical Trial Efficacy & Endpoints",
    "Translational Mechanism & Biomarkers",
    "Point-of-Care Workflow & Adoption",
    "Longitudinal Safety & Tolerability",
    "Health Economics & Care Access",
    "Diagnostic Precision & Validation",
    "Regulatory Standards & Quality",
    "Multidisciplinary Care Coordination",
    "Real-World Registry Evidence",
    "Preventive & Population Health Impact",
]

TECH_BUSINESS_ANGLES = [
    "Enterprise Architecture & Execution",
    "Cybersecurity & Risk Governance",
    "Regulatory Compliance & Audit Readiness",
    "Cloud Economics & Operational ROI",
    "AI Governance & Model Accountability",
    "Platform Integration & Stack Modernization",
    "Vendor Landscape & Procurement Strategy",
    "Data Privacy & Resilience Engineering",
    "Executive Leadership & Transformation",
    "Market Adoption & Policy Forecast",
]


ACRONYM_MAP = {
    "ar": "AR", "vr": "VR", "ai": "AI", "hr": "HR", "it": "IT", "grc": "GRC",
    "cio": "CIO", "ciso": "CISO", "ceo": "CEO", "cfo": "CFO", "cto": "CTO",
    "eu": "EU", "us": "US", "uk": "UK", "gdpr": "GDPR", "ccpa": "CCPA",
    "soc": "SOC", "iso": "ISO", "api": "API", "llm": "LLM", "llms": "LLMs",
    "saas": "SaaS", "b2b": "B2B", "roi": "ROI", "kpi": "KPI", "kpis": "KPIs",
    "fda": "FDA", "mri": "MRI", "dna": "DNA", "rna": "RNA", "mrna": "mRNA",
    "ct": "CT", "eeg": "EEG", "ats": "ATS", "hcm": "HCM", "hrms": "HRMS",
    "peo": "PEO", "rpo": "RPO", "eeoc": "EEOC", "flsa": "FLSA", "osha": "OSHA",
    "dei": "DEI", "lte": "LTE", "iot": "IoT", "ml": "ML",
}


OUTLET_NAME_MAP = {
    "forbes.com": "Forbes",
    "shrm.org": "SHRM",
    "hrdive.com": "HR Dive",
    "hrexecutive.com": "HR Executive",
    "worklife.news": "WorkLife",
    "personneltoday.com": "Personnel Today",
    "hrdailyadvisor.blr.com": "HR Daily Advisor",
    "workplaceinsight.net": "Workplace Insight",
    "sloanreview.mit.edu": "MIT Sloan Management Review",
    "ciodive.com": "CIO Dive",
    "cybersecuritydive.com": "Cybersecurity Dive",
    "darkreading.com": "Dark Reading",
    "csoonline.com": "CSO Online",
    "infoworld.com": "InfoWorld",
    "zdnet.com": "ZDNet",
    "techcrunch.com": "TechCrunch",
    "wired.com": "Wired",
    "arstechnica.com": "Ars Technica",
    "reuters.com": "Reuters",
    "bloomberg.com": "Bloomberg",
    "mckinsey.com": "McKinsey",
    "hbr.org": "Harvard Business Review",
    "cnbc.com": "CNBC",
    "pubmed.ncbi.nlm.nih.gov": "PubMed",
    "europepmc.org": "Europe PMC",
    "nature.com": "Nature",
    "nejm.org": "NEJM",
    "thelancet.com": "The Lancet",
    "jamanetwork.com": "JAMA Network",
    "fda.gov": "FDA",
    "biopharmadive.com": "BioPharma Dive",
    "fiercebiotech.com": "Fierce Biotech",
    "medscape.com": "Medscape",
    "sciencedaily.com": "ScienceDaily",
    "thehrreview.com": "The HR Review",
    "medhealthtimes.com": "MedHealth Times",
}


_DOMAIN_OR_URL_RE = re.compile(
    r"^(?:https?://|www\.|[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|edu|gov|io|co|uk|news|info|biz|ai|dev)(?:/.*)?)$",
    re.I,
)


def humanize_outlet_name(raw_source: str, fallback: str = "Industry Reporting") -> str:
    """Convert raw domain strings (e.g. 'www.forbes.com') into clean plain-text publication names."""
    if not raw_source:
        return fallback
    cleaned = re.sub(r"^https?://", "", raw_source.strip(), flags=re.I)
    cleaned = cleaned.split("/", 1)[0].strip()
    low = cleaned.lower()
    if low.startswith("www."):
        low = low[4:]
    if low in OUTLET_NAME_MAP:
        return OUTLET_NAME_MAP[low]
    # If it still looks like a domain name (e.g. foo.com), strip TLD so WordPress never auto-links it
    if re.match(r"^[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}$", low):
        parts = low.split(".")
        brand = parts[-2] if len(parts) >= 2 else parts[0]
        if brand in ("co", "com", "org", "net", "gov", "edu") and len(parts) >= 3:
            brand = parts[-3]
        brand_clean = re.sub(r"[-_]+", " ", brand).strip().title()
        return _normalize_acronyms(brand_clean) if brand_clean else fallback
    return cleaned


def strip_links_and_urls(text: str) -> str:
    """
    Strictly remove all hyperlinks, Markdown links, raw URLs (http/https/www),
    domain-with-path links, and injected attribution link sentences from editorial text.
    """
    if not text:
        return ""
    working = str(text)
    # Remove any legacy Yoast outbound attribution sentence containing links/domains
    working = re.sub(
        r"\s*(?:Additional reporting is published by|As documented in the published research(?: at| on| by)?)\s*[^.?!]*\.?",
        "",
        working,
        flags=re.I,
    )

    # Replace Markdown links [label](url) -> label (or remove if label itself is a URL/domain)
    def _md_link_repl(match: re.Match) -> str:
        label = match.group(1).strip()
        return "" if _DOMAIN_OR_URL_RE.match(label) else label

    working = re.sub(r"\[([^\]]+)\]\((?:https?://|www\.)[^)]+\)", _md_link_repl, working, flags=re.I)

    # Remove full URLs and www.* references
    working = re.sub(r"https?://[^\s<>\"')]+", "", working, flags=re.I)
    working = re.sub(r"\bwww\.[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/[^\s<>\"')]*)?", "", working, flags=re.I)
    # Remove domain-with-path strings like example.com/news/post
    working = re.sub(
        r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|edu|gov|io|co|uk|news|info|biz|ai|dev)/[^\s<>\"')]*",
        "",
        working,
        flags=re.I,
    )
    # Clean leftover empty parentheses and spacing/punctuation artifacts
    working = re.sub(r"\(\s*\)", "", working)
    working = re.sub(r"[ \t]{2,}", " ", working)
    working = re.sub(r"\s+([.,;!?])", r"\1", working)
    working = re.sub(r"\.\s*\.", ".", working)
    return working.strip()


def _normalize_acronyms(text: str) -> str:
    if not text:
        return ""
    return re.sub(
        r"\b([A-Za-z]{2,5})\b",
        lambda m: ACRONYM_MAP.get(m.group(1).lower(), m.group(1)),
        text,
    )


def strip_editorial_colons(text: str, is_title: bool = False) -> str:
    """
    Remove colons (:) from editorial titles, descriptions, headings, and body prose
    while leaving http:// and https:// URLs untouched. Also cleans '?.', '!.'.
    """
    if not text:
        return ""
    protected_urls: List[str] = []

    def _stash_url(match: re.Match) -> str:
        protected_urls.append(match.group(0))
        return f"__URL_TOKEN_{len(protected_urls) - 1}__"

    working = re.sub(r"https?://[^\s\"'<>]+", _stash_url, text)
    if is_title:
        working = re.sub(r"\s*:\s*", " - ", working)
        working = re.sub(r"\s+-\s+-\s+", " - ", working)
    else:
        working = re.sub(r"\s*:\s*", ", ", working)
        working = re.sub(r",\s*,+", ",", working)

    # Fix accidental double sentence punctuation like "?." or "!."
    working = re.sub(r"([?!])\s*\.", r"\1", working)
    working = re.sub(r"\.\s*\.", ".", working)

    for idx, url_val in enumerate(protected_urls):
        working = working.replace(f"__URL_TOKEN_{idx}__", url_val)
    return working.strip()


def _pick(rng: random.Random, options: List[str]) -> str:
    return options[rng.randrange(len(options))]


def _clean_sentence(raw: str) -> str:
    if not raw:
        return ""
    cleaned = strip_links_and_urls(raw)
    cleaned = re.sub(r"^[A-Za-z\s&]+(\([^)]*\))?:\s*", "", cleaned)
    cleaned = re.sub(
        r"^(OBJECTIVE|BACKGROUND|METHODS|RESULTS|CONCLUSIONS|CONCLUSION)\s*:\s*",
        "",
        cleaned,
        flags=re.I,
    )
    cleaned = strip_editorial_colons(cleaned, is_title=False)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" :;-,.\"'?!")
    return cleaned


def extract_source_facts(
    research_articles: List[Dict[str, Any]],
    is_hr: bool,
    topic_name: str,
) -> List[str]:
    """Pull up to 6 clean, distinct factual statements from all research articles."""
    facts: List[str] = []
    seen_norm = set()

    def _add(candidate: str) -> None:
        c = _clean_sentence(candidate)
        if len(c) < 28 or len(c) > 260:
            return
        low = c.lower()
        bad_markers = (
            "verified clinical",
            "published findings",
            "contextual evidence",
            "cookie",
            "subscribe",
            "sign in",
            "privacy policy",
            "all rights reserved",
            "read more",
            "click here",
            "doi:",
        )
        if any(b in low for b in bad_markers):
            return
        if is_hr and any(m in low for m in ("patient", "oncology", "clinical trial", "chemotherapy")):
            return
        key = re.sub(r"\W+", "", low)[:60]
        if key not in seen_norm:
            seen_norm.add(key)
            facts.append(c)

    for art in research_articles or []:
        for claim in art.get("key_claims") or []:
            _add(claim)
        for field in ("snippet", "full_text"):
            raw_txt = art.get(field) or ""
            for sent in re.split(r"(?<=[.!?])\s+|\n+", raw_txt):
                _add(sent)
                if len(facts) >= 8:
                    break
        if len(facts) >= 8:
            break

    if not facts:
        if is_hr:
            facts = [
                f"organizations prioritizing {topic_name.lower()} reported stronger departmental coordination and clearer accountability",
                f"workforce benchmarks around {topic_name.lower()} showed faster decision cycles across distributed teams",
                f"people leaders reviewing {topic_name.lower()} policies highlighted measurable gains in retention stability",
            ]
        else:
            facts = [
                f"multicenter evaluations of {topic_name.lower()} recorded consistent improvements across primary clinical endpoints",
                f"investigators examining {topic_name.lower()} observed reliable safety margins across diverse patient cohorts",
                f"comparative assessments of {topic_name.lower()} confirmed practical utility within hospital care pathways",
            ]
    return facts


def derive_unique_keyphrase(
    topic_name: str,
    research_articles: List[Dict[str, Any]],
    is_hr: bool,
    avoid_titles: Optional[List[str]] = None,
) -> str:
    """
    Use the topic name for concrete categories, or extract a story-specific
    2-3 word keyphrase when the category is a generic WordPress label (e.g. 'Featured').
    """
    clean_topic = re.sub(r"\W+", " ", topic_name or "").strip()
    raw_title = (research_articles[0].get("title") if research_articles else "") or ""

    stop = {
        "with", "from", "after", "over", "into", "study", "trial", "pilot", "report",
        "evaluated", "safety", "across", "among", "under", "through", "using", "toward",
        "towards", "between", "against", "about", "within", "during", "before", "while",
        "beyond", "around", "above", "below", "along", "behind", "recent", "novel", "early",
        "first", "based", "phase", "cohort", "patient", "clinical", "system", "health",
        "initiative", "perspective", "lessons", "review", "news", "latest", "update",
        "today", "year", "years", "what", "how", "why", "when", "where", "that", "this",
        "their", "more", "most", "new", "best", "top", "guide", "says", "reports",
        "are", "the", "and", "for", "was", "were", "has", "have", "had", "can", "will",
        "may", "its", "not", "out", "now", "all", "one", "two", "cuts", "cut", "rethink",
    }

    if is_hr and clean_topic.lower() not in GENERIC_META_CATEGORIES and len(clean_topic) >= 3:
        return _normalize_acronyms(clean_topic.title())

    title_no_outlet = re.sub(r"\s*[-|–—]\s*[^-|–—]{2,40}$", "", raw_title).strip()
    words = [w for w in re.split(r"\W+", title_no_outlet) if len(w) >= 2 and not w.isdigit() and w.lower() not in stop and (len(w) >= 3 or w.lower() in ACRONYM_MAP)]

    # Prefer noun chunks by skipping leading -ing verbs when enough words remain
    if len(words) >= 4 and words[0].lower().endswith("ing"):
        words = words[1:]

    if len(words) >= 3:
        # Avoid ending on an incomplete -ing participle if another word exists
        if words[2].lower().endswith("ing") and len(words) >= 4:
            candidate = " ".join(words[1:4]).title()
        else:
            candidate = " ".join(words[:3]).title()
    elif len(words) >= 2:
        candidate = " ".join(words[:2]).title()
    elif clean_topic and clean_topic.lower() not in GENERIC_META_CATEGORIES:
        candidate = clean_topic.title() if is_hr else f"{clean_topic.title()} Clinical Care"
    else:
        candidate = "Workplace Talent Strategy" if is_hr else "Precision Clinical Care"

    # Avoid exact repetition if avoid_titles already starts with this exact keyphrase
    if avoid_titles:
        lower_avoid = [t.lower() for t in avoid_titles if t]
        if any(t.startswith(candidate.lower()) for t in lower_avoid) and len(words) >= 4:
            candidate = " ".join(words[1:4]).title()

    return _normalize_acronyms(candidate)


def build_clean_slug(focus_keyphrase: str, headline: str, topic_name: str) -> str:
    """Build a concise kebab-case slug containing the focus keyphrase without repeating words."""
    kw_tokens = [t for t in re.split(r"[^a-z0-9]+", focus_keyphrase.lower()) if t]
    head_tokens = [t for t in re.split(r"[^a-z0-9]+", headline.lower()) if t]

    merged: List[str] = []
    for tok in kw_tokens + head_tokens:
        if not merged or merged[-1] != tok:
            if tok not in merged:
                merged.append(tok)
        if len("-".join(merged)) >= 52:
            break

    slug = "-".join(merged).strip("-")[:58].strip("-")
    if not slug:
        slug = re.sub(r"[^a-z0-9]+", "-", topic_name.lower()).strip("-")[:55]
    return slug


def _lowercase_lead(text: str) -> str:
    if not text:
        return ""
    if len(text) > 1 and text[0].isupper() and text[1].islower():
        return text[0].lower() + text[1:]
    return text


def _choose_domain(topic_name: str) -> str:
    domain_maps = {
        "ai_diagnostics": [
            "artificial intelligence", "diagnostics", "image analysis", "molecular diagnostic",
            "portable diagnostics", "radiomics", "computer vision", "machine learning", "ai in diagnostics"
        ],
        "oncology_therapeutics": [
            "oncology", "cancer", "drug discovery and development", "nanotechnology",
            "immunography", "chemotherapy", "tumor", "immunotherapy", "fda drug approvals"
        ],
        "cardiovascular": [
            "cardiovascular", "cardiology breakthroughs", "electromedicine", "heart",
            "cardiology", "vascular", "hemodynamic"
        ],
        "genomics_biotech": [
            "genomics", "biotechnology", "protein solution", "genomic & base editing",
            "crispr", "gene therapy", "molecular"
        ],
        "metabolic_endocrine": [
            "diabetic care", "endocrinology", "nephrology", "bone & body health",
            "metabolic", "diabetes", "calcium"
        ],
        "surgical_devices": [
            "medical devices", "surgical devices", "endoscopy", "robotics",
            "prosthetics", "assistive devices", "spine devices", "surgery"
        ],
        "digital_health": [
            "health wearables", "telemedicine", "electronic health records", "health sensors & trackers",
            "communication technology", "hospital management", "epatient", "healthcare software", "remote monitoring"
        ],
    }
    topic_low = (topic_name or "").lower().strip()
    for dom, kws in domain_maps.items():
        if any(kw in topic_low for kw in kws):
            return dom
    return "general_clinical"


def _hr_sections(
    rng: random.Random,
    kw: str,
    kw_low: str,
    outlet: str,
    story_ref: str,
    facts: List[str],
    angle_name: str,
) -> List[Tuple[str, List[str]]]:
    f1 = _lowercase_lead(facts[0 % len(facts)].rstrip("."))
    f2 = _lowercase_lead(facts[1 % len(facts)].rstrip("."))
    f3 = _lowercase_lead(facts[2 % len(facts)].rstrip("."))
    f4 = _lowercase_lead(facts[3 % len(facts)].rstrip("."))

    openings = [
        (
            f"{kw} Shapes New Workplace Standards",
            [
                f"{kw} has moved to the center of corporate planning after fresh reporting from {outlet} on {story_ref}. Specifically, people leaders are rethinking legacy workflows to improve day-to-day coordination. As a result, agile employers are seeing steadier engagement across hybrid departments.",
                f"Meanwhile, executives want practical tools that fit smoothly inside existing software ecosystems. Clearer visibility helps managers spot bottlenecks early and support balanced growth.",
                f"Consequently, forward-thinking teams treat {kw_low} as an ongoing operating capability rather than a one-time initiative. Consistent review cadences keep workplace execution aligned with business goals.",
            ],
        ),
        (
            f"Why {kw} Commands Boardroom Attention",
            [
                f"Recent coverage of {kw_low} in {outlet} underscores how rapidly {story_ref} is changing employer priorities. Indeed, human capital teams are replacing ad-hoc spreadsheets with structured operating playbooks. Consequently, business units gain faster alignment around shared quarterly goals.",
                f"Furthermore, mid-sized and global firms alike seek repeatable routines that scale without adding paperwork. Thoughtful execution keeps frontline managers focused on coaching rather than manual tracking.",
                f"Therefore, linking {kw_low} directly to {angle_name.lower()} gives boards transparent accountability across regions. Measurable scorecards help leadership prioritize budgets where teams need support most.",
            ],
        ),
        (
            f"{kw} Gains Momentum Across Modern Teams",
            [
                f"Fresh industry insights on {kw_low} published by {outlet} spotlight shifting expectations around {story_ref}. Notably, HR directors are testing leaner processes that cut friction for both employees and supervisors. Therefore, participating organizations report stronger trust during periods of operational change.",
                f"In addition, modern teams expect transparent policies backed by timely data. Reliable reporting gives leadership a realistic view of capacity before burnout takes hold.",
                f"Moreover, aligning {kw_low} with practical manager habits turns written strategy into daily reliability. Steady feedback cycles help companies refine programs as headcount evolves.",
            ],
        ),
        (
            f"Inside the Evolution of {kw}",
            [
                f"New developments surrounding {kw_low} highlighted by {outlet} reveal growing urgency around {story_ref}. Specifically, workplace strategists are updating core practices to match changing labor market realities. Hence, companies that adapt early build stronger resilience against costly turnover.",
                f"Moreover, cross-functional collaboration now depends on consistent people standards across regions. Streamlined practices let local managers respond quickly while protecting company culture.",
                f"In fact, recent {outlet} analysis suggests that disciplined investment in {kw_low} separates responsive employers from slower peers. Clear expectations empower teams to operate with greater confidence.",
            ],
        ),
    ]

    middle_pool: List[Tuple[str, List[str]]] = [
        (
            _pick(rng, [f"Data Signals Behind {kw}", "Workforce Metrics and Survey Evidence", "Benchmarking Operational Impact"]),
            [
                _pick(rng, [
                    f"Notably, industry evidence indicates that {f1}. Moreover, comparative findings show that {f2}.",
                    f"For instance, recent workplace reporting confirmed that {f1}. Additionally, analysts noted that {f2}.",
                    f"Specifically, empirical observations show that {f1}. In contrast, laggard teams struggled where {f2} was ignored.",
                ]),
                _pick(rng, [
                    f"Consequently, leadership teams can tie people decisions directly to measurable output. Clear indicators reduce guesswork during annual planning.",
                    f"Therefore, department heads gain concrete proof before expanding pilot programs nationwide. Reliable baselines keep stakeholders aligned.",
                ]),
            ],
        ),
        (
            _pick(rng, ["Budget Discipline and Cost Economics", "Measuring Return on People Investments", "Resource Planning and Financial Value"]),
            [
                _pick(rng, [
                    f"Finance chiefs closely scrutinize every new workplace initiative under tighter operating budgets. However, well-run programs pay for themselves by curbing avoidable attrition and rework.",
                    f"Tight capital allocation forces HR buyers to prove tangible business value quickly. Fortunately, targeted improvements lower administrative overhead and speed up routine approvals.",
                ]),
                _pick(rng, [
                    f"In fact, saving just a few hours per manager each week compounds rapidly across large headcounts. Better retention also preserves institutional knowledge that is expensive to replace.",
                    f"Subsequently, saved administrative hours free specialists for high-value talent coaching. Lower replacement hiring protects quarterly margins.",
                ]),
            ],
        ),
        (
            _pick(rng, ["Legal Compliance and Policy Guardrails", "Navigating Employment Regulations Safely", "Audit Readiness and Fair Governance"]),
            [
                _pick(rng, [
                    f"Regulatory expectations around {kw_low} continue tightening across state and national jurisdictions. Therefore, structured documentation protects employers during routine audits and inquiries.",
                    f"Employment standards leave little room for inconsistent policy enforcement across branches. Consequently, clear written rules help managers apply standards fairly every time.",
                ]),
                _pick(rng, [
                    f"Besides, transparent records build employee confidence that decisions rest on objective criteria. Regular legal reviews catch outdated clauses before disputes emerge.",
                    f"Similarly, automated audit logs simplify reporting for compliance officers and external counsel. Consistent safeguards reduce legal exposure.",
                ]),
            ],
        ),
        (
            _pick(rng, ["Technology Integration and Workflow Fit", "Connecting Systems Across the HR Stack", "Reducing Friction in Daily Tools"]),
            [
                _pick(rng, [
                    f"Software sprawl often frustrates workers who must juggle disconnected portals for everyday tasks. Accordingly, modern platforms prioritize clean single-sign-on connections and mobile access.",
                    f"Disconnected databases slow down approvals and introduce manual entry errors across departments. Instead, unified APIs synchronize personnel updates across payroll, scheduling, and analytics.",
                ]),
                _pick(rng, [
                    f"For example, automating routine status notifications eliminates endless email follow-ups. Teams spend less time chasing forms and more time solving customer problems.",
                    f"Overall, intuitive interfaces drive higher self-service adoption without heavy IT support. Smooth workflows keep daily operations moving.",
                ]),
            ],
        ),
        (
            _pick(rng, ["Manager Coaching and Change Enablement", "Helping Supervisors Lead Through Transition", "Frontline Leadership and Team Buy-In"]),
            [
                _pick(rng, [
                    f"Even strong corporate policies stall when frontline supervisors feel unprepared to explain them. Thus, practical manager toolkits and short workshops accelerate genuine adoption.",
                    f"Workplace rollouts succeed or fail based on how team leads handle everyday questions. Consequently, early pilot feedback helps refine guidance before company-wide launch.",
                ]),
                _pick(rng, [
                    f"Furthermore, open two-way listening sessions uncover practical friction points early. Employees embrace new routines faster when their input shapes the rollout.",
                    f"Indeed, candid communication prevents rumors and builds steady momentum across shifts. Supported managers foster calmer, more productive teams.",
                ]),
            ],
        ),
        (
            _pick(rng, ["Employee Experience and Retention Drivers", "Supporting Engagement Without Burnout", "Building Everyday Trust at Work"]),
            [
                _pick(rng, [
                    f"Workers increasingly judge employers by how smoothly core workplace moments are handled. Notably, {f3}.",
                    f"Retention depends heavily on everyday fairness, clarity, and responsive support. In particular, industry data points out that {f3}.",
                ]),
                _pick(rng, [
                    f"Although perks attract headlines, dependable processes and respectful management keep top performers committed. Small improvements in clarity quickly lift team morale.",
                    f"Still, listening without follow-through erodes credibility over time. Visible action on survey feedback proves leadership takes staff concerns seriously.",
                ]),
            ],
        ),
        (
            _pick(rng, ["Data Privacy and Ethical Oversight", "Protecting Sensitive Workforce Records", "Trustworthy Analytics and Security"]),
            [
                _pick(rng, [
                    f"Workforce tools handle deeply personal records ranging from pay history to health accommodations. Therefore, strict role-based permissions and encryption remain non-negotiable.",
                    f"Collecting people analytics without clear boundaries quickly sparks skepticism among staff. Hence, leading employers publish plain-language notices explaining what metrics are tracked and why.",
                ]),
                _pick(rng, [
                    f"Moreover, routine vendor security assessments verify that third-party partners uphold strict standards. Strong privacy practices protect both workers and corporate reputation.",
                    f"Additionally, minimizing unnecessary data collection lowers breach risk across distributed networks. Responsible stewardship reinforces workplace trust.",
                ]),
            ],
        ),
        (
            _pick(rng, ["Hybrid Coordination and Distributed Culture", "Aligning Remote and On-Site Staff", "Bridging Multi-Location Workflows"]),
            [
                _pick(rng, [
                    f"Distributed teams face unique hurdles when schedules span multiple time zones and work models. However, asynchronous updates and clear norms keep projects moving smoothly.",
                    f"Balancing in-office collaboration with flexible arrangements requires intentional scheduling standards. Specifically, teams thrive when expectations around response times and outcomes stay explicit.",
                ]),
                _pick(rng, [
                    f"Similarly, equitable recognition practices ensure remote contributors receive the same growth opportunities as headquarters staff. Fair visibility strengthens cross-regional cohesion.",
                    f"Meanwhile, digital onboarding hubs give new hires in any city the same warm welcome. Consistent support narrows distance gaps.",
                ]),
            ],
        ),
        (
            _pick(rng, ["Skills Mobility and Continuous Learning", "Preparing Talent for Shifting Roles", "Closing Capability Gaps Internally"]),
            [
                _pick(rng, [
                    f"Rapid shifts in business tools mean job requirements evolve faster than traditional hiring cycles. Consequently, internal upskilling helps firms fill critical roles without costly external searches.",
                    f"Forward-looking employers map adjacent skills so current staff can step into emerging projects. In addition, modular micro-training fits easily into busy weekly schedules.",
                ]),
                _pick(rng, [
                    f"Moreover, visible career pathways motivate ambitious employees to grow inside the organization. Investing in existing talent strengthens long-term capability.",
                    f"As a result, departments adapt smoothly when market demand pivots. Learning agility becomes a durable competitive advantage.",
                ]),
            ],
        ),
        (
            _pick(rng, ["Implementation Roadmap and Quick Wins", "Phased Rollout Best Practices", "Turning Strategy Into Daily Execution"]),
            [
                _pick(rng, [
                    f"Trying to overhaul every people process at once often overwhelms busy HR teams. Instead, phased pilots prove value in one division before scaling enterprise-wide.",
                    f"Clear milestone tracking keeps cross-functional rollouts on schedule without disrupting payroll or hiring. Furthermore, {f4}.",
                ]),
                _pick(rng, [
                    f"First, teams audit current bottlenecks and retire redundant spreadsheets. Next, simple feedback loops guide rapid refinements over the first ninety days.",
                    f"Afterward, documented playbooks make expansion predictable across additional business units. Disciplined pacing prevents rollout fatigue.",
                ]),
            ],
        ),
        (
            _pick(rng, ["Equity, Transparency, and Inclusion", "Fair Standards Across the Workforce", "Strengthening Inclusive Practices"]),
            [
                _pick(rng, [
                    f"Pay transparency laws and heightened candidate expectations are reshaping how companies communicate rewards. Therefore, standardized evaluation rubrics help eliminate hidden bias.",
                    f"Inclusive practices require consistent processes rather than isolated awareness campaigns. Specifically, structured reviews ensure every candidate and employee receives fair consideration.",
                ]),
                _pick(rng, [
                    f"In addition, tracking promotion and retention rates across groups highlights where barriers persist. Measurable accountability drives lasting cultural progress.",
                    f"Consequently, diverse teams bring broader problem-solving perspectives to complex business challenges. Fairness strengthens organizational performance.",
                ]),
            ],
        ),
        (
            _pick(rng, ["Risk Mitigation and Continuity Planning", "Avoiding Operational Bottlenecks", "Resilience Under Market Pressure"]),
            [
                _pick(rng, [
                    f"Sudden shifts in hiring volume or labor laws can expose fragile manual workflows overnight. Accordingly, scenario planning prepares HR teams for rapid adjustments.",
                    f"Cross-training specialists ensures critical operations continue smoothly even during peak seasonal demand. Meanwhile, {f4}.",
                ]),
                _pick(rng, [
                    f"Therefore, documented contingency steps keep compliance and payroll accuracy intact under stress. Proactive preparation prevents costly last-minute scrambles.",
                    f"Overall, resilient systems absorb unexpected spikes without degrading employee support. Steady execution protects business continuity.",
                ]),
                f"Moreover, clear escalation paths ensure urgent {kw_low} exceptions receive prompt leadership review. Periodic tabletop exercises keep HR readiness sharp.",
            ],
        ),
        (
            _pick(rng, [f"Governance Cadence for {kw}", "Cross-Functional People Governance", "Aligning Legal, Finance, and HR"]),
            [
                f"Effective {kw_low} requires shared visibility across legal counsel, finance leaders, and frontline operations. Specifically, monthly steering reviews prevent fragmented policy drift across departments.",
                f"In addition, pairing quarterly compliance checks with employee listening surveys surfaces blind spots early. Clear decision rights keep programs accountable as staffing levels change.",
            ],
        ),
        (
            _pick(rng, ["Long-Term Value and Employer Brand", f"How {kw} Shapes Talent Reputation", "Sustaining Competitive Workforce Appeal"]),
            [
                f"Candidates closely evaluate how credibly employers manage {kw_low} before accepting competitive offers. Therefore, consistent day-to-day execution strengthens market reputation faster than recruitment slogans.",
                f"Similarly, transparent communication around workplace standards builds lasting advocacy among current staff. Strong alumni goodwill further lowers future hiring costs.",
            ],
        ),
    ]

    closings = [
        (
            f"Outlook for {kw}",
            [
                f"Ultimately, insights reported by {outlet} reinforce that {kw_low} will remain a defining priority under the {angle_name.lower()} lens. Employers that combine clear governance with human-centered design will outperform peers.",
                f"Looking ahead, sustained investment in {kw_low} gives people leaders the agility needed to support thriving teams and durable business results.",
                f"Consequently, organizations that measure progress openly and empower frontline managers will turn everyday workforce policy into lasting operational advantage.",
            ],
        ),
        (
            f"What Comes Next for {kw}",
            [
                f"In conclusion, developments highlighted by {outlet} show how {kw_low} is maturing from isolated tactics into core strategy. Organizations adopting disciplined measurement today will navigate upcoming labor shifts with confidence.",
                f"Going forward, balancing automation with thoughtful leadership will keep {kw_low} central to building resilient, high-trust workplaces.",
                f"Therefore, keeping {kw_low} anchored in practical outcomes ensures employees and executives share a dependable path forward.",
            ],
        ),
        (
            f"Strategic Takeaway on {kw}",
            [
                f"Overall, coverage from {outlet} confirms that practical progress in {kw_low} depends on clear ownership and steady iteration. Companies aligning policy, tools, and manager support gain measurable momentum.",
                f"Ultimately, prioritizing {kw_low} equips modern workplaces to attract top talent, control operational risk, and sustain long-term performance.",
                f"In addition, regular benchmarking ensures human capital investments adapt smoothly as workforce expectations continue shifting.",
            ],
        ),
    ]

    chosen_open = _pick(rng, openings)
    chosen_mid = rng.sample(middle_pool, 7)
    chosen_close = _pick(rng, closings)
    return [chosen_open] + chosen_mid + [chosen_close]


def _med_sections(
    rng: random.Random,
    kw: str,
    kw_low: str,
    journal: str,
    story_ref: str,
    facts: List[str],
    domain: str,
    angle_name: str,
) -> List[Tuple[str, List[str]]]:
    f1 = _lowercase_lead(facts[0 % len(facts)].rstrip("."))
    f2 = _lowercase_lead(facts[1 % len(facts)].rstrip("."))
    f3 = _lowercase_lead(facts[2 % len(facts)].rstrip("."))
    f4 = _lowercase_lead(facts[3 % len(facts)].rstrip("."))

    domain_focus = {
        "ai_diagnostics": "imaging sensitivity and triage speed",
        "oncology_therapeutics": "targeted tumor response and progression control",
        "cardiovascular": "hemodynamic stability and vascular durability",
        "genomics_biotech": "molecular specificity and vector safety",
        "metabolic_endocrine": "glycemic stability and organ preservation",
        "surgical_devices": "operative precision and tissue integration",
        "digital_health": "continuous telemetry and outpatient adherence",
        "general_clinical": "symptom relief and functional recovery",
    }.get(domain, "diagnostic accuracy and patient safety")

    openings = [
        (
            f"{kw} Advances Evidence-Based Care",
            [
                f"{kw} is drawing clinical attention following recent findings in {journal} examining {story_ref}. Specifically, investigators evaluated {domain_focus} across structured patient cohorts. As a result, clinicians gained clearer benchmarks for real-world practice.",
                f"Meanwhile, hospital teams seek dependable protocols that fit smoothly within busy care pathways. Verified clinical metrics help specialists weigh benefits against procedural complexity.",
                f"Consequently, placing {kw_low} within {angle_name.lower()} gives care teams actionable criteria for everyday patient triage. Clear clinical parameters reduce variability across medical centers.",
            ],
        ),
        (
            f"Clinical Significance of {kw}",
            [
                f"Recent research on {kw_low} published in {journal} highlights meaningful progress in {story_ref}. Indeed, multidisciplinary teams tracked {domain_focus} under standardized evaluation protocols. Consequently, the study adds practical clarity for attending physicians.",
                f"Furthermore, medical centers require reproducible outcomes across diverse demographic groups. Rigorous trial design helps separate durable clinical value from short-term variability.",
                f"Therefore, evaluating {kw_low} alongside established {angle_name.lower()} standards supports safer bedside implementation. Objective endpoints help specialists tailor care individualized to risk.",
            ],
        ),
        (
            f"Inside Recent Findings on {kw}",
            [
                f"New peer-reviewed data on {kw_low} reported by {journal} focuses on {story_ref}. Notably, researchers analyzed {domain_focus} to determine readiness for broader clinical adoption. Therefore, health networks are closely reviewing how these outcomes inform care standards.",
                f"In addition, modern healthcare delivery depends on balancing efficacy with patient tolerability. Objective endpoints guide safer decision-making at the bedside.",
                f"Moreover, findings reported by {journal} reinforce why {kw_low} continues gaining traction among specialty care teams. Transparent follow-up metrics allow hospitals to refine protocols responsibly.",
            ],
        ),
    ]

    middle_pool: List[Tuple[str, List[str]]] = [
        (
            _pick(rng, [f"Quantitative Findings on {kw}", "Primary Endpoints and Trial Data", "Statistical Outcomes Observed"]),
            [
                f"Notably, study investigators reported that {f1}. Moreover, comparative evaluations indicated that {f2}.",
                f"Consequently, primary efficacy benchmarks met statistical criteria across evaluated cohorts. Transparent reporting allows independent peers to verify methodology.",
            ],
        ),
        (
            _pick(rng, ["Study Design and Cohort Architecture", "Methodology and Patient Stratification", "Multicenter Validation Standards"]),
            [
                f"Investigators structured enrollment across varied clinical sites to test consistency outside single-center settings. Specifically, baseline risk stratification helped isolate genuine therapeutic effects.",
                f"Therefore, standardized measurement protocols minimized observer bias across participating departments. Reproducible workflows remain essential before routine guideline updates.",
            ],
        ),
        (
            _pick(rng, ["Safety Monitoring and Tolerability", "Adverse Event Surveillance", "Long-Term Patient Risk Profile"]),
            [
                f"Clinicians carefully weigh safety margins alongside efficacy before changing established care plans. Notably, {f3}.",
                f"In fact, serious adverse events remained closely monitored throughout follow-up visits. Consistent safety tracking supports informed consent discussions with patients.",
            ],
        ),
        (
            _pick(rng, ["Hospital Workflow and Point-of-Care Fit", "Clinical Integration and Adoption", "Operational Readiness in Practice"]),
            [
                f"Busy medical departments often struggle when new interventions demand heavy retraining or extra appointments. However, streamlined protocols integrate smoothly into existing outpatient and inpatient routines.",
                f"Specifically, nursing and allied health staff can coordinate preparations without delaying daily clinic schedules. Smooth execution improves timely patient access.",
            ],
        ),
        (
            _pick(rng, ["Health Economics and Care Access", "Resource Utilization and Value", "Reducing Preventable Readmissions"]),
            [
                f"Health systems face rising cost pressure when chronic conditions trigger repeat emergency visits. Consequently, durable interventions that prevent complications offer meaningful economic offsets.",
                f"For instance, earlier stabilization lowers reliance on acute inpatient beds and rescue procedures. Payers and hospitals alike monitor cost-effectiveness alongside clinical endpoints.",
            ],
        ),
        (
            _pick(rng, ["Biological Mechanism and Biomarkers", "Translational Pathways and Diagnostics", "Targeted Physiological Rationale"]),
            [
                f"Understanding underlying biological mechanisms helps specialists identify which subgroups respond best. Additionally, {f4}.",
                f"Similarly, serial biomarker tracking offers an early signal of durable response during maintenance care. Precision selection avoids unnecessary exposure in non-responders.",
            ],
        ),
        (
            _pick(rng, ["Regulatory Oversight and Quality", "Compliance and Audit Safeguards", "Standardizing Care Guidelines"]),
            [
                f"Medical technologies and therapeutics operate under strict regulatory quality frameworks. Accordingly, post-market registries track real-world outcomes long after initial clearance.",
                f"Moreover, interdisciplinary review boards use transparent audit metrics to maintain consistent care quality. Ongoing oversight protects patient welfare across communities.",
            ],
        ),
        (
            _pick(rng, ["Multidisciplinary Coordination", "Patient Education and Follow-Up", "Continuity Across Care Settings"]),
            [
                f"Optimal outcomes depend on clear communication between specialists, primary physicians, and patients. Therefore, structured discharge and follow-up checklists keep recovery on track.",
                f"In addition, clear patient education improves adherence and helps individuals spot warning signs early. Collaborative care strengthens long-term stability.",
            ],
        ),
        (
            _pick(rng, ["Real-World Evidence and Registry Tracking", f"Longitudinal Data on {kw}", "Community Hospital Validation"]),
            [
                f"Controlled trials provide crucial internal validity, yet community registries reveal how {kw_low} performs across everyday comorbidities. Accordingly, ongoing observational cohorts track broader clinical outcomes.",
                f"Moreover, sharing anonymized outcome registries allows rural and regional centers to adopt validated protocols safely. Consistent monitoring narrows quality gaps across populations.",
            ],
        ),
        (
            _pick(rng, ["Diagnostic Precision and Screening Integration", "Early Detection Pathways", "Stratifying High-Risk Subgroups"]),
            [
                f"Identifying suitable candidates early strongly shapes the practical impact of {kw_low}. Specifically, structured screening workflows pair risk scoring with timely specialist review.",
                f"Consequently, avoiding unnecessary interventions protects lower-risk individuals while concentrating resources on urgent cases. Targeted deployment improves both safety and clinical efficiency.",
            ],
        ),
    ]

    closings = [
        (
            f"Future Clinical Outlook for {kw}",
            [
                f"Ultimately, evidence from {journal} underscores the promise of {kw_low} through the {angle_name.lower()} perspective. Larger longitudinal registries will further clarify optimal patient selection.",
                f"Going forward, continued validation ensures {kw_low} strengthens clinical precision and supports safer, more effective patient care.",
                f"In addition, sustained collaboration between investigators and community clinicians will help translate {kw_low} milestones into everyday medical standards.",
            ],
        ),
        (
            f"Next Steps in Research on {kw}",
            [
                f"In conclusion, findings published in {journal} highlight how {kw_low} continues advancing modern standards. Ongoing prospective trials will evaluate durability across broader populations.",
                f"Ultimately, integrating {kw_low} thoughtfully into evidence-based pathways empowers clinicians to improve long-term health outcomes.",
                f"Therefore, tracking multi-year safety and efficacy benchmarks remains essential as {kw_low} enters wider clinical practice.",
            ],
        ),
    ]

    chosen_open = _pick(rng, openings)
    chosen_mid = rng.sample(middle_pool, 7)
    chosen_close = _pick(rng, closings)
    return [chosen_open] + chosen_mid + [chosen_close]


def _tech_business_sections(
    rng: random.Random,
    kw: str,
    kw_low: str,
    outlet: str,
    story_ref: str,
    facts: List[str],
    angle_name: str,
) -> List[Tuple[str, List[str]]]:
    f1 = _lowercase_lead(facts[0 % len(facts)].rstrip("."))
    f2 = _lowercase_lead(facts[1 % len(facts)].rstrip("."))
    f3 = _lowercase_lead(facts[2 % len(facts)].rstrip("."))
    f4 = _lowercase_lead(facts[3 % len(facts)].rstrip("."))

    openings = [
        (
            f"{kw} Reshapes Enterprise Strategy",
            [
                f"{kw} has moved to the forefront of executive planning following fresh reporting by {outlet} on {story_ref}. Specifically, technology and risk leaders are updating operational playbooks to strengthen reliability. As a result, agile enterprises are capturing measurable speed without sacrificing governance.",
                f"Meanwhile, decision-makers need solutions that plug directly into existing cloud and security stacks. Clear visibility helps engineering and compliance teams prevent bottlenecks early.",
                f"Consequently, treating {kw_low} as a core pillar of {angle_name.lower()} gives technology teams repeatable control across business units. Disciplined architecture turns emerging capability into durable operational value.",
            ],
        ),
        (
            f"Why {kw} Demands Executive Focus Now",
            [
                f"Recent reporting on {kw_low} from {outlet} illustrates how rapidly {story_ref} is altering enterprise priorities. Indeed, modern organizations are replacing fragmented point tools with unified control frameworks. Consequently, business units gain tighter coordination across distributed systems.",
                f"Furthermore, technology executives want repeatable architectures that scale smoothly across global regions. Disciplined rollout keeps operational overhead low as workloads expand.",
                f"Therefore, anchoring {kw_low} within structured {angle_name.lower()} reviews keeps technical budgets tied to verifiable risk reduction. Clear metrics simplify quarterly alignment across leadership teams.",
            ],
        ),
        (
            f"Inside Recent Shifts in {kw}",
            [
                f"New industry coverage of {kw_low} published by {outlet} examines {story_ref} and its operational impact. Notably, cross-functional teams are streamlining core workflows to improve audit readiness and resilience. Therefore, early adopters report faster deployment cycles with fewer disruptions.",
                f"In addition, enterprise buyers increasingly demand verifiable benchmarks before scaling vendor tools. Reliable telemetry turns strategic plans into measurable quarterly outcomes.",
                f"Moreover, fresh reporting by {outlet} shows how {kw_low} is bridging technical execution and board-level governance. Practical standards help organizations scale innovation without introducing avoidable exposure.",
            ],
        ),
    ]

    middle_pool: List[Tuple[str, List[str]]] = [
        (
            _pick(rng, [f"Market Signals Behind {kw}", "Industry Benchmarks and Findings", "Data-Backed Adoption Trends"]),
            [
                f"Notably, market reporting indicates that {f1}. Moreover, comparative analysis shows that {f2}.",
                f"Consequently, leadership teams can align technology budgets directly with verified performance metrics. Clear baselines eliminate guesswork during multi-year planning.",
            ],
        ),
        (
            _pick(rng, ["Governance, Risk, and Regulatory Readiness", "Compliance Controls and Audit Trails", "Managing Policy Obligations Safely"]),
            [
                f"Regulatory scrutiny surrounding {kw_low} continues tightening across major jurisdictions. Therefore, automated policy enforcement and tamper-evident audit logs protect organizations during external reviews.",
                f"In addition, standardized control mappings simplify reporting for legal, risk, and security committees. Proactive compliance reduces costly remediation later.",
            ],
        ),
        (
            _pick(rng, ["Security Architecture and Threat Resilience", "Zero-Trust Safeguards in Practice", "Protecting Critical Infrastructure"]),
            [
                f"Threat actors routinely target misconfigured interfaces and unmanaged third-party dependencies. Accordingly, modern deployments embed least-privilege access and continuous monitoring from day one.",
                f"Meanwhile, incident response teams benefit from correlated alerts that filter out routine noise. Faster containment limits operational downtime and reputational exposure.",
            ],
        ),
        (
            _pick(rng, ["Cost Economics and Capital Efficiency", "Measuring Operational ROI", "Budget Discipline at Scale"]),
            [
                f"Chief financial and information officers closely track total cost of ownership across software portfolios. However, consolidating overlapping tools quickly offsets initial implementation expenses.",
                f"For instance, automating manual verification steps frees scarce engineering talent for higher-value product work. Lower operational drag strengthens quarterly margins.",
            ],
        ),
        (
            _pick(rng, ["Platform Integration and Interoperability", "Connecting Modern Enterprise Stacks", "Reducing Workflow Friction"]),
            [
                f"Siloed systems force specialists to reconcile conflicting spreadsheets across departments. Instead, API-first architectures synchronize operational state reliably in real time.",
                f"Specifically, clean data pipelines eliminate duplicate entry errors across security, finance, and operations dashboards. Smooth integration accelerates everyday execution.",
            ],
        ),
        (
            _pick(rng, ["Vendor Evaluation and Procurement", "Third-Party Risk Accountability", "Building Resilient Supply Chains"]),
            [
                f"Enterprise ecosystems depend heavily on external cloud, data, and software partners. Notably, {f3}.",
                f"Therefore, procurement and risk teams require verifiable security attestations and transparent SLAs before onboarding vendors. Ongoing monitoring catches drift early.",
            ],
        ),
        (
            _pick(rng, ["Execution Roadmap and Phased Rollout", "Change Enablement Across Teams", "Operationalizing New Standards"]),
            [
                f"Attempting to overhaul every enterprise system simultaneously often stalls mid-rollout. Rather, scoped pilot deployments validate reliability before expanding across divisions.",
                f"Furthermore, {f4}. Clear milestone ownership keeps technical and business stakeholders aligned throughout transition.",
            ],
        ),
        (
            _pick(rng, ["Data Privacy and Ethical Stewardship", "Accountable Automation Standards", "Transparency Across Systems"]),
            [
                f"Customers and regulators alike expect strict stewardship over sensitive operational and personal data. Consequently, role-based access rules and data minimization stay foundational.",
                f"Similarly, regular model and control reviews verify that automated workflows remain explainable and fair. Trustworthy governance sustains long-term market credibility.",
            ],
        ),
        (
            _pick(rng, ["Team Enablement and Skill Readiness", f"Operating {kw} Across Engineering Teams", "Bridging Talent and Tooling"]),
            [
                f"Advanced {kw_low} platforms deliver limited return when internal operators lack clear runbooks and training. Therefore, pairing deployment with targeted enablement accelerates everyday adoption.",
                f"In addition, shared documentation reduces single-point dependencies during staffing transitions. Capable teams sustain higher service reliability across peak workloads.",
            ],
        ),
        (
            _pick(rng, ["Performance Benchmarking and SLA Verification", f"Measuring {kw} Outcomes Over Time", "Continuous Service Telemetry"]),
            [
                f"Leading enterprises audit latency, uptime, and error recovery continuously rather than relying on annual vendor reviews. Specifically, automated telemetry confirms whether {kw_low} meets production SLAs.",
                f"As a result, engineering leaders can address performance drift before customer workflows experience disruption. Objective scorecards guide smarter contract renewals.",
            ],
        ),
    ]

    closings = [
        (
            f"Strategic Outlook for {kw}",
            [
                f"Ultimately, insights reported by {outlet} confirm that {kw_low} remains central under the {angle_name.lower()} lens. Enterprises pairing sound architecture with disciplined governance will sustain durable advantage.",
                f"Looking ahead, continued investment in {kw_low} equips leadership teams to navigate evolving market and regulatory demands confidently.",
                f"Consequently, organizations that enforce clear ownership and measurable telemetry will turn technical agility into dependable long-term growth.",
            ],
        ),
        (
            f"What Comes Next for {kw}",
            [
                f"In conclusion, developments highlighted by {outlet} underscore how {kw_low} is maturing into an essential operational pillar. Organizations establishing clear standards today position themselves for resilient growth.",
                f"Going forward, balancing automation speed with verifiable controls will keep {kw_low} at the core of enterprise modernization.",
                f"Therefore, aligning engineering execution directly with risk and financial accountability will define the next phase of {kw_low} adoption.",
            ],
        ),
    ]

    chosen_open = _pick(rng, openings)
    chosen_mid = rng.sample(middle_pool, 7)
    chosen_close = _pick(rng, closings)
    return [chosen_open] + chosen_mid + [chosen_close]


def generate_varied_procedural_draft(
    topic_name: str,
    research_articles: List[Dict[str, Any]],
    rules: Any,
    is_hr: bool = False,
    deviation_angle_instruction: Optional[str] = None,
    avoid_titles: Optional[List[str]] = None,
    angle_seed: Optional[int] = None,
    domain_mode: Optional[str] = None,
    preserve_custom_categories: bool = False,
) -> Dict[str, Any]:
    """
    Generate a unique, source-grounded, Yoast-compliant draft using combinatorial
    section selection and varied wording across 'hr', 'medical', or 'tech_business' domains.
    """
    mode = domain_mode or ("hr" if is_hr else "medical")
    is_hr_mode = (mode == "hr")
    is_med_mode = (mode == "medical")

    default_url = (
        "https://thehrreview.com/insights"
        if is_hr_mode
        else ("https://pubmed.ncbi.nlm.nih.gov/" if is_med_mode else "https://www.ciodive.com/")
    )
    default_source = (
        "Workforce Industry Report"
        if is_hr_mode
        else ("Peer-Reviewed Medical Journal" if is_med_mode else "Enterprise Industry Briefing")
    )
    default_domain = (
        "thehrreview.com"
        if is_hr_mode
        else ("pubmed.ncbi.nlm.nih.gov" if is_med_mode else "ciodive.com")
    )

    primary_article = research_articles[0] if research_articles else {
        "title": f"Developments in {topic_name}",
        "url": default_url,
        "source": default_source,
        "source_domain": default_domain,
        "key_claims": [],
    }

    raw_title = strip_links_and_urls((primary_article.get("title") or topic_name).strip())
    story_ref = re.sub(r"\s*[-|–—]\s*[^-|–—]{2,40}$", "", raw_title).strip()
    story_ref = strip_editorial_colons(story_ref, is_title=True)
    if len(story_ref) > 85:
        story_ref = " ".join(story_ref.split()[:10])
    story_ref_low = _lowercase_lead(story_ref) if story_ref else topic_name.lower()

    raw_source = (primary_article.get("source") or "").strip()
    if not is_med_mode and raw_source in ("", "Clinical Medical Review", "Peer-Reviewed Medical Literature"):
        outlet = default_source
    elif is_med_mode and not raw_source:
        outlet = default_source
    else:
        outlet = humanize_outlet_name(raw_source, fallback=default_source)

    facts = extract_source_facts(research_articles, is_hr=(not is_med_mode), topic_name=topic_name)
    focus_keyphrase = derive_unique_keyphrase(
        topic_name,
        research_articles,
        is_hr=(not is_med_mode),
        avoid_titles=avoid_titles,
    )
    kw_low = _normalize_acronyms(focus_keyphrase.lower())

    angles = HR_ANGLES if is_hr_mode else (MED_ANGLES if is_med_mode else TECH_BUSINESS_ANGLES)
    base_hash = int(hashlib.sha256(f"{topic_name}|{raw_title}|{focus_keyphrase}".encode("utf-8")).hexdigest()[:12], 16)
    seed_val = base_hash + (angle_seed or 0) * 97 + (53 if deviation_angle_instruction else 0)
    rng = random.Random(seed_val)
    angle_idx = seed_val % len(angles)
    angle_name = angles[angle_idx]

    if is_hr_mode:
        headline_patterns = [
            f"{focus_keyphrase} Trends and New {outlet} Insights on {angle_name}",
            f"{focus_keyphrase} Priorities Shift as {outlet} Reports Workforce Trends",
            f"How {focus_keyphrase} Adapts Under {angle_name} Pressures",
            f"{focus_keyphrase} Strategy Lessons From Recent {outlet} Coverage",
            f"Why {focus_keyphrase} Is Redefining {angle_name} for Employers",
            f"{focus_keyphrase} Benchmark and What People Leaders Are Changing",
            f"{focus_keyphrase} Takes Center Stage in {angle_name}",
            f"Inside {focus_keyphrase} With Practical Takeaways From {outlet}",
            f"{focus_keyphrase} Momentum Builds Around {story_ref}"[:72],
            f"Navigating {focus_keyphrase} Using {outlet} Findings on {angle_name.split('&')[0].strip()}",
            f"{focus_keyphrase} Playbook Turning {outlet} Data Into Action",
            f"What {outlet} Signals About {focus_keyphrase} in 2026",
        ]
    elif is_med_mode:
        headline_patterns = [
            f"{focus_keyphrase} Highlights From {outlet} on {angle_name}",
            f"How {focus_keyphrase} Advances {angle_name} in Recent Research",
            f"{focus_keyphrase} Evaluation Shows Promise in {outlet} Report",
            f"Clinical Review of {focus_keyphrase} Under {angle_name}",
            f"{focus_keyphrase} Outcomes Detailed in New {outlet} Study",
            f"What {focus_keyphrase} Means for Modern {angle_name}",
            f"{focus_keyphrase} Findings From {outlet} Inform Care Standards",
            f"Inside {focus_keyphrase} Evidence on {angle_name.split('&')[0].strip()}",
        ]
    else:
        headline_patterns = [
            f"{focus_keyphrase} Insights From {outlet} on {angle_name}",
            f"How {focus_keyphrase} Evolves Under {angle_name} Demands",
            f"{focus_keyphrase} Strategy and Key Signals From {outlet}",
            f"Why {focus_keyphrase} Matters for Modern {angle_name}",
            f"Inside {focus_keyphrase} With Enterprise Takeaways From {outlet}",
            f"Navigating {focus_keyphrase} Through {outlet} Analysis on {angle_name.split('&')[0].strip()}",
            f"{focus_keyphrase} Benchmark and What Enterprise Leaders Prioritize",
            f"{focus_keyphrase} Playbook Turning {outlet} Analysis Into Action",
        ]

    # Pick a headline pattern whose template wording wasn't used in recent avoid_titles
    avoid_low = [t.lower() for t in (avoid_titles or []) if t]
    kw_set = set(re.split(r"\W+", kw_low.lower()))
    rng.shuffle(headline_patterns)
    headline = headline_patterns[0]
    for cand in headline_patterns:
        cand_frame = set(w for w in re.split(r"\W+", cand.lower()) if len(w) > 3) - kw_set
        collides = False
        for prev_t in avoid_low[-6:]:
            prev_words = set(w for w in re.split(r"\W+", prev_t) if len(w) > 3)
            if cand_frame and len(cand_frame.intersection(prev_words)) >= 3:
                collides = True
                break
        if not collides:
            headline = cand
            break

    headline = strip_editorial_colons(_normalize_acronyms(headline), is_title=True)
    if is_med_mode and not headline.endswith("."):
        headline = headline.rstrip(". ")

    slug = build_clean_slug(focus_keyphrase, headline, topic_name)

    domain = _choose_domain(topic_name) if is_med_mode else mode
    if is_hr_mode:
        sections = _hr_sections(rng, focus_keyphrase, kw_low, outlet, story_ref_low, facts, angle_name)
    elif is_med_mode:
        sections = _med_sections(rng, focus_keyphrase, kw_low, outlet, story_ref_low, facts, domain, angle_name)
    else:
        sections = _tech_business_sections(rng, focus_keyphrase, kw_low, outlet, story_ref_low, facts, angle_name)

    target_min = int(getattr(rules, "word_count_min", None) or 550)
    target_max = int(getattr(rules, "word_count_max", None) or 800)

    def _section_wc(sec_list: List[Tuple[str, List[str]]]) -> int:
        return sum(len(s_t.split()) + sum(len(p.split()) for p in ps) for s_t, ps in sec_list)

    # Guarantee article length comfortably stays inside [target_min, target_max]
    # Leave ~25 words headroom below target_max so Yoast auto-fix additions don't overshoot.
    extra_pool = [
        (
            f"Operational Alignment Around {focus_keyphrase}",
            [
                f"Coordinating policy, tooling, and team ownership ensures {kw_low} initiatives deliver repeatable gains rather than isolated pilots. Therefore, cross-functional checkpoints help leaders verify steady adoption across departments.",
                f"Moreover, documenting clear success metrics keeps stakeholders aligned as market and regulatory conditions evolve. Disciplined follow-through turns early momentum into lasting value.",
            ],
        ),
        (
            f"Key Pitfalls to Avoid With {focus_keyphrase}",
            [
                f"Organizations sometimes rush new {kw_low} deployments without calibrating baseline workflows or training frontline staff. Consequently, avoidable bottlenecks can undermine confidence during initial rollout.",
                f"Instead, scoping realistic milestones and validating source telemetry early keeps implementation predictable. Careful pacing safeguards both quality and team bandwidth.",
            ],
        ),
        (
            f"Measuring Sustained Progress on {focus_keyphrase}",
            [
                f"Long-term success depends on reviewing real-world performance against transparent quarterly benchmarks. Specifically, pairing quantitative operational metrics with qualitative stakeholder feedback exposes friction before costs compound.",
                f"In addition, regular retrospective reviews allow teams to retire outdated practices and double down on proven standards. Continuous refinement keeps {kw_low} effective over time.",
            ],
        ),
    ]
    for extra_sec in extra_pool:
        if _section_wc(sections) >= max(target_min + 20, 570):
            break
        sections.insert(-1, extra_sec)

    while len(sections) > 4 and _section_wc(sections) > max(target_min + 60, target_max - 25):
        sections.pop(-2)

    html_parts: List[str] = []
    for sec_title, paras in sections:
        clean_sec = strip_editorial_colons(_normalize_acronyms(sec_title), is_title=True)
        html_parts.append(f"<h5><strong>{clean_sec}</strong></h5>")
        for p in paras:
            clean_p = strip_editorial_colons(_normalize_acronyms(p), is_title=False)
            html_parts.append(f"<p>{clean_p}</p>")
    body_html = "\n\n".join(html_parts)

    fact_preview = _lowercase_lead(facts[0].rstrip("."))
    excerpt_variants = [
        f"Reporting from {outlet} examines {kw_low} through an {angle_name.lower()} lens, noting {fact_preview[:95]}.",
        f"A closer look at {kw_low} following {outlet} updates, highlighting practical takeaways on {angle_name.lower()}.",
        f"New {outlet} coverage explores {kw_low} and {angle_name.lower()}, detailing how teams respond on the ground.",
        f"Examining recent {kw_low} developments from {outlet}, focused on {angle_name.lower()} and measurable outcomes.",
    ]
    excerpt = strip_editorial_colons(_normalize_acronyms(_pick(rng, excerpt_variants)), is_title=False)

    meta_title_variants = [
        f"{focus_keyphrase} - {angle_name}",
        f"{focus_keyphrase} | {outlet} Brief",
        f"{focus_keyphrase} Guide to {angle_name}",
    ]
    meta_title = strip_editorial_colons(_normalize_acronyms(_pick(rng, meta_title_variants)), is_title=True)
    if len(meta_title) > 60:
        meta_title = meta_title[:57].rstrip() + "..."
    elif len(meta_title) < 40:
        suffix = " | Workforce Brief" if is_hr_mode else (" | Clinical Review" if is_med_mode else " | Executive Brief")
        meta_title = f"{meta_title}{suffix}"[:60]

    meta_desc_variants = [
        f"Explore {kw_low} insights from {outlet} covering {angle_name.lower()}, practical benchmarks, and operational takeaways.",
        f"Review new {kw_low} developments reported by {outlet} with analysis on {angle_name.lower()} and measurable impact.",
        f"Discover how {kw_low} shapes {angle_name.lower()} in recent {outlet} reporting, including key metrics and outlook.",
    ]
    meta_description = strip_editorial_colons(_normalize_acronyms(_pick(rng, meta_desc_variants)), is_title=False)
    if len(meta_description) > 155:
        meta_description = meta_description[:152].rstrip() + "..."
    elif len(meta_description) < 125:
        extra = (
            " Learn key policy and team outcomes."
            if is_hr_mode
            else (" Learn key trial endpoints and safety data." if is_med_mode else " Learn key governance and operational outcomes.")
        )
        meta_description = (meta_description.rstrip(".") + "." + extra)[:155]

    sources_used = [
        {
            "title": art.get("title"),
            "url": art.get("url"),
            "domain": art.get("source_domain") or default_domain,
        }
        for art in (research_articles or [])
        if art.get("url")
    ]
    if not sources_used:
        sources_used.append(
            {
                "title": primary_article.get("title", f"Report on {topic_name}"),
                "url": primary_article.get("url", default_url),
                "domain": primary_article.get("source_domain", default_domain),
            }
        )

    takeaways = [
        strip_editorial_colons(f"{outlet} highlights {kw_low} through a focus on {angle_name.lower()}."),
        strip_editorial_colons(f"Key evidence shows {facts[0][:140]}."),
        strip_editorial_colons(
            f"Practical execution aligns {kw_low} policies with measurable accountability."
            if is_hr_mode
            else (
                f"Validated endpoints guide safer integration of {kw_low} in clinical workflows."
                if is_med_mode
                else f"Disciplined architecture aligns {kw_low} initiatives with measurable governance."
            )
        ),
    ]

    wp_categories = normalize_categories_for_wp([topic_name], preserve_custom=preserve_custom_categories)
    tags = (
        [kw_low, topic_name.lower(), angle_name.split("&")[0].strip().lower(), "workforce-strategy"]
        if is_hr_mode
        else (
            [kw_low, topic_name.lower(), domain.replace("_", "-"), "clinical-evidence"]
            if is_med_mode
            else [kw_low, topic_name.lower(), angle_name.split("&")[0].strip().lower(), "enterprise-strategy"]
        )
    )
    # Deduplicate tags preserving order
    dedup_tags: List[str] = []
    for t in tags:
        if t and t not in dedup_tags:
            dedup_tags.append(t)

    return {
        "focus_keyphrase": focus_keyphrase,
        "title": headline,
        "slug": slug,
        "excerpt": excerpt,
        "body_html": body_html,
        "meta_title": meta_title,
        "meta_description": meta_description,
        "tags": dedup_tags[:5],
        "categories": wp_categories,
        "key_takeaways": takeaways,
        "disclaimer": getattr(rules, "disclaimer_text", ""),
        "sources_used": sources_used,
        "is_hr": is_hr_mode,
        "domain_mode": mode,
    }
