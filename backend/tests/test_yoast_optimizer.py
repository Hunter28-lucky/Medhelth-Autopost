import pytest
from backend.services.yoast_optimizer import yoast_optimizer

def test_flesch_reading_ease():
    sample_text = (
        "The quick brown fox jumps over the lazy dog. "
        "Simple sentences are easy to read and understand. "
        "Doctors recommend clear patient communication."
    )
    score = yoast_optimizer.calculate_flesch_reading_ease(sample_text)
    assert score >= 60.0

def test_evaluate_seo_criteria():
    post_data = {
        "title": "Novel Developments in Healthcare Technology",
        "slug": "novel-developments-in-healthcare",
        "body_html": "<p>General introduction without any keyphrase.</p><h2>Section One</h2><p>Content without keywords.</p>",
        "meta_title": "Healthcare Tech Update",
        "meta_description": "Short desc",
        "focus_keyphrase": "cardiac mRNA therapy",
        "sources_used": []
    }
    audit = yoast_optimizer.analyze_full_post(post_data)
    assert audit["seo_score"] < 50
    # Confirm keyphrase in title and intro failed
    intro_check = next(c for c in audit["seo_checks"] if c["id"] == "intro_kw")
    assert intro_check["status"] == "bad"

def test_auto_fix_to_green_lights():
    raw_post = {
        "title": "Cardiology Breakthroughs: mRNA Heart Repair Advances",
        "slug": "cardiology-breakthroughs-mrna-heart-repair",
        "body_html": """
<p class="lead">Investigators published a prospective cohort analysis evaluating therapeutic outcomes in heart failure. The primary endpoint demonstrated significant clinical gains.</p>
<h2>Clinical Trial Evaluation</h2>
<p>Modern clinical workflows increasingly require rapid diagnostic assessment protocols. Current multi-cohort validation optimizes patient care delivery.</p>
<h2>Future Directions</h2>
<p>Regulatory agencies are standardizing guidelines for novel therapeutic interventions to accelerate healthcare adoption.</p>
""",
        "meta_title": "Cardiology Breakthroughs: mRNA Heart Repair Advances",
        "meta_description": "New review on heart repair.",
        "focus_keyphrase": "mrna heart repair",
        "sources_used": [{"title": "NEJM Study", "url": "https://nejm.org/doi/10.1056/example", "domain": "nejm.org"}]
    }

    # Verify initially not all green
    initial_audit = yoast_optimizer.analyze_full_post(raw_post)
    assert initial_audit["is_all_green"] is False

    # Execute Self-Healing Auto-Fixer
    repaired = yoast_optimizer.auto_fix_post(raw_post)

    # Verify repaired draft achieves green lights
    assert repaired["yoast_seo_score"] >= 80, f"SEO score {repaired['yoast_seo_score']} is not green"
    assert repaired["yoast_readability_score"] >= 80, f"Readability score {repaired['yoast_readability_score']} is not green"
    assert "mrna heart repair" in repaired["body_html"].lower()
    assert 120 <= len(repaired["meta_description"]) <= 156
    assert "mrna heart repair" in repaired["meta_description"].lower()

def test_auto_fix_preserves_h5_strong():
    post_data = {
        "title": "EggNest Launch: Medical Imaging Update",
        "slug": "eggnest-launch-medical-imaging",
        "body_html": """
<h6><strong>Product Details</strong></h6>
<p>Egg Medical unveiled version 2.0 with enhanced clinical imaging capabilities for radiation protection.</p>
<h5><strong>Radiation Protection Capabilities</strong></h5>
<p>The system reduces scatter radiation significantly during cardiac catheterization procedures.</p>
""",
        "meta_title": "EggNest Launch: Medical Imaging",
        "meta_description": "Short description",
        "focus_keyphrase": "eggnest launch",
        "sources_used": [{"title": "Medical Imaging", "url": "https://example.com/eggnest", "domain": "example.com"}]
    }
    repaired = yoast_optimizer.auto_fix_post(post_data)
    assert "<h5><strong>" in repaired["body_html"]
    assert "</strong></h5>" in repaired["body_html"]
    assert "<h6>" not in repaired["body_html"]
    assert ":" not in repaired["title"]
    assert ":" not in repaired["meta_title"]
    assert ":" not in repaired["meta_description"]


def test_strict_no_links_in_auto_fix_and_sanitizer():
    from backend.services.generator_engine import clean_semantic_post_html, _sanitize_draft_editorial_fields
    from backend.services.procedural_writer import generate_varied_procedural_draft
    from types import SimpleNamespace

    # 1. auto_fix_post must never inject <a> links or 'Additional reporting is published by' and must strip existing links/URLs
    raw_post = {
        "title": "Change Management Strategy https://forbes.com/x",
        "slug": "change-management-strategy",
        "body_html": (
            "<p>Recent coverage of change management highlights evolving employer priorities. "
            "Visit <a href='https://www.forbes.com/sites/test'>www.forbes.com</a> or https://shrm.org/report for details. "
            "Read <a href='https://hrdive.com/news'>this HR Dive analysis</a> too. Additional reporting is published by <a href='https://www.forbes.com'>www.forbes.com</a>.</p>"
            "<h5><strong>Workforce Strategy</strong></h5>"
            "<p>Furthermore, structured playbooks improve change management across global teams without manual tracking.</p>"
        ),
        "meta_title": "Change Management Strategy Brief",
        "meta_description": "Explore change management insights covering organizational strategy and workforce alignment.",
        "focus_keyphrase": "change management",
        "domain_mode": "hr",
        "sources_used": [{"title": "Forbes Report", "url": "https://www.forbes.com/sites/test", "domain": "www.forbes.com"}],
    }
    repaired = yoast_optimizer.auto_fix_post(raw_post)
    body_low = repaired["body_html"].lower()
    assert "<a" not in body_low
    assert "href=" not in body_low
    assert "http://" not in body_low
    assert "https://" not in body_low
    assert "www." not in body_low
    assert "additional reporting is published by" not in body_low
    assert "this hr dive analysis" in body_low
    assert "https://" not in repaired["title"].lower()
    assert repaired["yoast_seo_score"] >= 80

    # 2. clean_semantic_post_html + _sanitize_draft_editorial_fields strip markdown links and URLs
    dirty_html = "<p>Check [Forbes Guide](https://www.forbes.com/a) and www.shrm.org/news for updates.</p>"
    cleaned_html = clean_semantic_post_html(dirty_html)
    assert "<a" not in cleaned_html.lower()
    assert "https://" not in cleaned_html.lower()
    assert "www." not in cleaned_html.lower()

    meta_dirty = {
        "title": "Workforce Update https://forbes.com/test",
        "meta_title": "Workforce Update www.forbes.com",
        "meta_description": "See [HR Dive](https://hrdive.com/1) for workforce metrics.",
        "excerpt": "Details at https://example.com/post.",
        "key_takeaways": ["Read https://forbes.com/x for more."],
    }
    sanitized = _sanitize_draft_editorial_fields(meta_dirty)
    for k in ("title", "meta_title", "meta_description", "excerpt"):
        assert "http" not in sanitized[k].lower()
        assert "www." not in sanitized[k].lower()
    assert "http" not in sanitized["key_takeaways"][0].lower()

    # 3. Procedural writer humanizes raw domain outlets (forbes.com -> Forbes) and emits zero links
    rules = SimpleNamespace(word_count_min=550, word_count_max=800, disclaimer_text="Disclaimer test")
    proc_draft = generate_varied_procedural_draft(
        topic_name="Change Management",
        research_articles=[{
            "title": "Why Change Management Fails in 2026 - forbes.com",
            "url": "https://www.forbes.com/sites/work/change-management",
            "source": "www.forbes.com",
            "source_domain": "www.forbes.com",
            "snippet": "Survey data from 500 enterprises showed structured change playbooks improved retention by 22 percent.",
            "key_claims": ["Structured change playbooks improved retention by 22 percent across 500 enterprises."],
        }],
        rules=rules,
        is_hr=True,
        domain_mode="hr",
    )
    proc_fixed = yoast_optimizer.auto_fix_post(proc_draft)
    for field in ("title", "meta_title", "meta_description", "excerpt", "body_html"):
        val_low = (proc_fixed.get(field) or "").lower()
        assert "<a" not in val_low
        assert "http://" not in val_low
        assert "https://" not in val_low
        assert "www." not in val_low
        assert "forbes.com" not in val_low
    assert "forbes" in proc_fixed["body_html"].lower()
    assert proc_fixed["yoast_seo_score"] >= 80
    assert proc_fixed["yoast_readability_score"] >= 80
    # Editorial metadata sources_used remains intact for WordPress admin box only
    assert proc_fixed["sources_used"][0]["url"] == "https://www.forbes.com/sites/work/change-management"
