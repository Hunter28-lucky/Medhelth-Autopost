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
