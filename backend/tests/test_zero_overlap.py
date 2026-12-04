import difflib
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import ContentRule, GeneratedPost, ResearchArticle, Topic
from backend.services.dedup_engine import DeduplicationEngine
from backend.services.generator_engine import ContentGenerator
from backend.services.research_engine import ResearchEngine
from backend.services.yoast_optimizer import yoast_optimizer


@pytest.mark.asyncio
async def test_hr_batch_zero_overlap_and_clean_slugs():
    """Verify consecutive HR drafts across generic & specific topics stay well below 0.70 overlap."""
    gen = ContentGenerator(openrouter_api_key="", anthropic_api_key="")
    dedup = DeduplicationEngine(threshold=0.70)
    rule = ContentRule(site_id=2, name="The HR Review Rules", disclaimer_text="HR Informational Disclaimer")

    hr_cases = [
        ("Headline News", "Major Employers Rethink Return-to-Office Mandates in Q4", "HR Dive", "Survey of 800 employers found 64% expanded flexible core hours."),
        ("Featured", "Why Mid-Market Firms Are Overhauling Pay Bands in 2026", "WorkLife", "Salary transparency audits revealed 19% faster offer acceptance."),
        ("Employee Training", "AI Microlearning Cuts New Manager Ramp Time by 32 Percent", "SHRM", "Training cohorts using scenario drills improved retention by 18%."),
        ("Employee Satisfaction Management", "Quarterly Listening Pulses Replace Annual Morale Surveys", "Personnel Today", "Firms acting on pulse scores within 14 days saw 22% lower churn."),
        ("Employee Learning Management", "Skills Taxonomies Gain Ground Across Enterprise L&D Teams", "HR Executive", "Internal mobility rose 27% after deploying role-based learning paths."),
        ("Payroll Tax", "Multi-State Payroll Withholding Rules Tighten for Remote Staff", "Bloomberg Law", "Audits flagged 31% of distributed employers for nexus reporting errors."),
        ("Applicant Tracking Systems", "Structured Scorecards Curb Resume Screening Bias in ATS Tools", "HR Daily Advisor", "Recruiters using blind review cut time-to-slate by 11 days."),
        ("Employee Benefits", "Caregiver Stipends Outpace Gym Perks in 2026 Benefits Mix", "Forbes", "Benefits data showed 44% higher utilization for family care credits."),
        ("Employment Law", "EEOC Updates Harassment Guidance for Distributed Chat Channels", "SHRM", "Legal teams updated digital conduct policies across 500 employers."),
        ("Remote Work", "Async Documentation Cuts Weekly Status Meetings by Half", "MIT Sloan", "Distributed HR teams saved 6.5 hours per employee each week."),
    ]

    texts = []
    titles = []
    excerpts = []

    for idx, (topic_name, art_title, source, claim) in enumerate(hr_cases):
        articles = [{
            "title": art_title,
            "url": f"https://example.com/hr/{idx}",
            "source": source,
            "source_domain": "example.com",
            "key_claims": [claim],
        }]
        draft = await gen.generate_draft(
            topic_name=topic_name,
            research_articles=articles,
            rules=rule,
            site_name="The HR Review",
            avoid_titles=titles,
            angle_seed=idx,
        )
        draft["is_hr"] = True
        fixed = yoast_optimizer.auto_fix_post(draft)

        assert fixed["yoast_seo_score"] >= 80, f"Low SEO score for {topic_name}"
        assert fixed["yoast_readability_score"] >= 80, f"Low Readability for {topic_name}"
        assert "clinical trial" not in fixed["body_html"].lower()
        assert "patient" not in fixed["body_html"].lower()

        # Verify no repeated words in slug
        slug_parts = fixed["slug"].split("-")
        assert len(slug_parts) == len(set(slug_parts)), f"Slug contains duplicate tokens: {fixed['slug']}"

        titles.append(fixed["title"])
        excerpts.append(fixed["excerpt"])
        texts.append(dedup.clean_html(fixed["body_html"]))

    assert len(set(excerpts)) == len(excerpts), "Excerpts must be distinct across topics"

    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=5000, sublinear_tf=True)
    mat = vec.fit_transform(texts)
    sim = cosine_similarity(mat)

    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            t_score = float(sim[i, j])
            seq_ratio = difflib.SequenceMatcher(None, texts[i], texts[j]).ratio()
            comp = max(t_score, seq_ratio * 0.70) if (t_score < 0.48 and seq_ratio < 0.80) else max(t_score, seq_ratio)
            assert comp < 0.60, f"Overlap too high ({comp:.2f}) between '{hr_cases[i][0]}' and '{hr_cases[j][0]}'"


@pytest.mark.asyncio
async def test_medical_batch_zero_overlap():
    """Verify consecutive medical drafts stay well below 0.65 similarity."""
    gen = ContentGenerator(openrouter_api_key="", anthropic_api_key="")
    dedup = DeduplicationEngine(threshold=0.70)
    rule = ContentRule(site_id=1, name="MedHealth Rules", disclaimer_text="Clinical Disclaimer")

    med_cases = [
        ("AI in Diagnostics", "Deep Learning Chest Radiograph Triage Cuts Pneumonia Delay by 41%", "Lancet Digital Health", "Multicenter cohort of 4,200 patients showed 95.1% sensitivity."),
        ("Cardiology Breakthroughs", "Pulsed Field Ablation Reduces Atrial Fibrillation Recurrence", "NEJM", "Follow-up of 680 patients recorded 82% arrhythmia-free survival at 12 months."),
        ("Oncology", "Bispecific Antibody Combination Extends Progression-Free Survival", "JCO", "Phase III trial reported median survival gain of 5.4 months (p < 0.001)."),
        ("Diabetic Care", "Weekly Basal Insulin Maintains Glycemic Control in Type 2 Diabetes", "Diabetes Care", "HbA1c decreased by 1.3% across 910 adults with low hypoglycemia."),
        ("Genomic & Base Editing", "In Vivo Base Editing Lowers Lipoprotein Levels in Pilot Cohort", "Nature Medicine", "Single infusion reduced target lipid levels by 58% at week 24."),
        ("Mental Health Tech", "Digital Sleep Phenotyping Predicts Depressive Relapse Early", "JAMA Psychiatry", "Wearable actigraphy flagged relapse signals 9 days earlier than clinic visits."),
    ]

    texts = []
    titles = []
    for idx, (topic_name, art_title, source, claim) in enumerate(med_cases):
        articles = [{
            "title": art_title,
            "url": f"https://example.com/med/{idx}",
            "source": source,
            "source_domain": "pubmed.ncbi.nlm.nih.gov",
            "key_claims": [claim],
        }]
        draft = await gen.generate_draft(
            topic_name=topic_name,
            research_articles=articles,
            rules=rule,
            site_name="MedHealth Times",
            avoid_titles=titles,
            angle_seed=idx,
        )
        draft["is_hr"] = False
        fixed = yoast_optimizer.auto_fix_post(draft)
        assert fixed["yoast_seo_score"] >= 80
        assert fixed["yoast_readability_score"] >= 80
        titles.append(fixed["title"])
        texts.append(dedup.clean_html(fixed["body_html"]))

    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=5000, sublinear_tf=True)
    mat = vec.fit_transform(texts)
    sim = cosine_similarity(mat)
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            t_score = float(sim[i, j])
            seq_ratio = difflib.SequenceMatcher(None, texts[i], texts[j]).ratio()
            comp = max(t_score, seq_ratio * 0.70) if (t_score < 0.48 and seq_ratio < 0.80) else max(t_score, seq_ratio)
            assert comp < 0.60, f"Medical overlap too high ({comp:.2f}) between '{med_cases[i][0]}' and '{med_cases[j][0]}'"


@pytest.mark.asyncio
async def test_pre_dedup_catches_syndicated_source_title(test_session: AsyncSession):
    """Verify pre-dedup checks ResearchArticle titles so syndicated copies on new URLs are caught."""
    dedup = DeduplicationEngine(threshold=0.70)
    post = GeneratedPost(
        site_id=2,
        run_id="run-abc",
        title="Remote Work Strategy: Key Lessons From Recent Coverage",
        slug="remote-work-strategy-lessons",
        body_html="<p>Sample body</p>",
        status="PENDING_REVIEW",
    )
    art = ResearchArticle(
        site_id=2,
        run_id="run-abc",
        url="https://hrdive.com/news/employers-rethink-rto-mandates",
        url_hash="hash-1",
        title="Major Employers Rethink Return-to-Office Mandates in Q4 - HR Dive",
        source_domain="hrdive.com",
        full_text="Survey of 800 employers.",
    )
    test_session.add_all([post, art])
    await test_session.commit()

    is_dup, reason = await dedup.check_pre_generation_duplicate(
        test_session,
        candidate_urls=["https://msn.com/syndicated/employers-rethink-rto"],
        candidate_titles=["Major Employers Rethink Return-to-Office Mandates in Q4 - MSN"],
        site_id=2,
    )
    assert is_dup is True
    assert "similar to past item" in reason or "shares" in reason


def test_research_engine_extracts_hr_claims():
    """Verify ResearchEngine extracts quantitative claims from HR articles, not only medical trials."""
    engine = ResearchEngine(search_provider_name="mock")
    hr_text = (
        "A new SHRM report of 1,450 employers found that 68% expanded manager coaching budgets in 2026. "
        "Organizations also cut average onboarding timelines by 12 days."
    )
    claims = engine.extract_key_claims(hr_text)
    assert len(claims) >= 1
    assert any("68%" in c or "1,450 employers" in c for c in claims)


@pytest.mark.asyncio
async def test_custom_tech_and_grc_sites_seamless_routing(monkeypatch):
    """Verify newly connected non-medical/non-HR sites (CIO Tech, GRC Tech) route cleanly without medical boilerplate."""
    from backend.services.free_search_provider import FreeOnlineSearchProvider
    from backend.services.wp_client import normalize_categories_for_wp, WordPressClient

    assert FreeOnlineSearchProvider.detect_domain_mode("Cloud FinOps", site_name="CIO Tech Insight") == "tech_business"
    assert FreeOnlineSearchProvider.detect_domain_mode("Third-Party Risk", site_name="GRC Tech") == "tech_business"
    assert FreeOnlineSearchProvider.detect_domain_mode("AI in Diagnostics", site_name="MedHealth Times", site_id=1) == "medical"
    assert FreeOnlineSearchProvider.detect_domain_mode("Payroll Tax", site_name="The HR Review", site_id=2) == "hr"

    # Custom sites keep exact WordPress category names (no MedHealth substring overwrite)
    assert normalize_categories_for_wp(["Tech News", "Security Insight"], preserve_custom=True) == ["Tech News", "Security Insight"]

    gen = ContentGenerator(openrouter_api_key="", anthropic_api_key="")
    rule = ContentRule(site_id=3, name="CIO Rules", disclaimer_text="Enterprise Tech Disclaimer")
    articles = [{
        "title": "Zero-Trust Cloud Controls Cut Breach Dwell Time by 44%",
        "url": "https://ciodive.com/news/zero-trust-cloud-controls",
        "source": "CIO Dive",
        "source_domain": "ciodive.com",
        "key_claims": ["Enterprise audit of 450 cloud environments showed 44% faster containment."],
    }]
    draft = await gen.generate_draft(
        topic_name="Cybersecurity & Resilience",
        research_articles=articles,
        rules=rule,
        site_name="CIO Tech Insight",
        site_description="Enterprise CIO Technology & Security",
        preserve_custom_categories=True,
    )
    fixed = yoast_optimizer.auto_fix_post(draft)
    assert fixed["domain_mode"] == "tech_business"
    assert fixed["categories"] == ["Cybersecurity & Resilience"]
    assert fixed["yoast_seo_score"] >= 80
    assert fixed["yoast_readability_score"] >= 80
    assert "clinical trial" not in fixed["body_html"].lower()
    assert "patient" not in fixed["body_html"].lower()

    # Verify submit_draft_post preserves POST across 301 redirect
    import requests
    calls = []
    def mock_post(url, json=None, headers=None, timeout=None, allow_redirects=True):
        calls.append((url, allow_redirects, json))
        class Resp:
            def __init__(self, code, locs=None, body=None):
                self.status_code = code
                self.headers = {"content-type": "application/json", **({"Location": locs} if locs else {})}
                self._body = body or {}
                self.text = ""
            def json(self):
                return self._body
        if url.startswith("http://"):
            return Resp(301, locs="https://ciotech.example.com/wp-json/pulse-sync/v1/post")
        return Resp(201, body={"success": True, "data": {"post_id": 77, "edit_url": "https://ciotech.example.com/wp-admin/post.php?post=77&action=edit", "title": json["title"]}})

    monkeypatch.setattr(requests, "post", mock_post)
    client = WordPressClient(base_url="http://ciotech.example.com", api_key="k60pRp6jNGAf9CdjexXHfsofXGqzlyoq", preserve_custom_categories=True)
    res = client.submit_draft_post({"title": "Zero Trust", "body_html": "<p>Body</p>", "categories": ["Security Insight"]})
    assert res["success"] is True
    assert res["wp_post_id"] == 77
    assert calls[0][0].startswith("http://")
    assert calls[1][0].startswith("https://")
    assert calls[1][2]["categories"] == ["Security Insight"]


@pytest.mark.asyncio
async def test_sites_test_connection_endpoint(monkeypatch):
    """Verify /api/sites/test-connection and /api/settings/test-wordpress test caller-supplied URL and key."""
    from httpx import AsyncClient, ASGITransport
    from backend.main import app
    from backend.services.auth_service import create_developer_token
    from backend.services.wp_client import WordPressClient

    checked = []
    def fake_check(self):
        checked.append((self.base_url, self.api_key))
        return {
            "connected": True,
            "status_code": 200,
            "message": "Connection and API key verified successfully.",
            "site_name": "CIO Tech Insight",
            "site_url": self.base_url,
            "plugin_version": "2.9.0",
            "wordpress_version": "6.7.1",
            "yoast_active": True,
            "categories_count": 14,
        }

    monkeypatch.setattr(WordPressClient, "check_connection", fake_check)
    headers = {"Authorization": f"Bearer {create_developer_token()}"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r1 = await ac.post("/api/sites/test-connection", json={"wp_url": "https://ciotechinsight.com", "wp_api_key": "abc123"}, headers=headers)
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["connected"] is True
        assert d1["site_name"] == "CIO Tech Insight"
        assert d1["categories_count"] == 14

        r2 = await ac.post("/api/settings/test-wordpress", json={"wordpress_url": "https://grctech.example.com", "wordpress_api_key": "xyz999"}, headers=headers)
        assert r2.status_code == 200
        assert ("https://grctech.example.com", "xyz999") in checked


@pytest.mark.asyncio
async def test_word_count_550_800_h5_headings_no_colons():
    """Verify drafts hit 550-800 words, strictly use <h5><strong> headings, contain zero colons (:), and keep uppercase acronyms."""
    from bs4 import BeautifulSoup
    gen = ContentGenerator(openrouter_api_key="", anthropic_api_key="")
    rule = ContentRule(site_id=3, name="CIO Tech Rules", word_count_min=550, word_count_max=800, heading_structure="<h5><strong>Heading Title</strong></h5>")

    cases = [
        ("ar vr", "CIOtechinsight", "tech_business", "AWE 2024: All the AR, VR and Haptic Experiences", "cnet.com", "Lumus and Avegant make components for glasses: Meta, Xreal, Samsung, Google or Lenovo?"),
        ("Employee Retention", "The HR Review", "hr", "2026 Retention Benchmark: Hybrid Teams Outperform", "shrm.org", "Survey findings: 71% of employers expanded manager coaching programs."),
        ("Cardiac AI", "MedHealth Times", "medical", "AI Echocardiography: Multi-Center Registry Results", "nejm.org", "Registry endpoints: sensitivity reached 94.2% across 3,100 patients."),
    ]
    for idx, (topic, site, mode, title, domain, claim) in enumerate(cases):
        articles = [{
            "title": title,
            "url": f"https://{domain}/article-{idx}",
            "source": domain,
            "source_domain": domain,
            "key_claims": [claim],
        }]
        draft = await gen.generate_draft(
            topic_name=topic,
            research_articles=articles,
            rules=rule,
            site_name=site,
            angle_seed=idx + 5,
            preserve_custom_categories=(mode == "tech_business"),
        )
        draft["domain_mode"] = mode
        fixed = yoast_optimizer.auto_fix_post(draft)
        plain_body = BeautifulSoup(fixed["body_html"], "html.parser").get_text(" ", strip=True)
        wc = len(plain_body.split())

        assert 550 <= wc <= 800, f"Word count {wc} outside 550-800 for {site}"
        assert "<h5><strong>" in fixed["body_html"]
        assert "<h6>" not in fixed["body_html"]
        assert ":" not in fixed["title"], f"Colon leaked in title: {fixed['title']}"
        assert ":" not in fixed["meta_title"], f"Colon leaked in meta_title: {fixed['meta_title']}"
        assert ":" not in fixed["meta_description"], f"Colon leaked in meta_desc: {fixed['meta_description']}"
        assert ":" not in fixed["excerpt"], f"Colon leaked in excerpt: {fixed['excerpt']}"
        assert ":" not in plain_body, f"Colon leaked in body for {site}: {plain_body}"
        assert "?." not in plain_body
        if topic == "ar vr":
            assert "Ar Vr" not in fixed["title"]
            assert "AR VR" in fixed["title"]


@pytest.mark.asyncio
async def test_workspace_backup_export_endpoint():
    """Verify developer-authenticated workspace backup export returns all managed sites cleanly."""
    from httpx import AsyncClient, ASGITransport
    from backend.main import app
    from backend.services.auth_service import create_developer_token

    headers = {"Authorization": f"Bearer {create_developer_token()}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.get("/api/system/export-backup", headers=headers)
        assert r.status_code == 200
        payload = r.json()
        assert "sites" in payload and len(payload["sites"]) >= 1
