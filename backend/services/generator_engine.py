import asyncio
import json
import logging
import re
from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup
from backend.models import ContentRule
from backend.config import settings
from backend.services.openrouter_client import OpenRouterClient
from backend.services.wp_client import normalize_categories_for_wp

logger = logging.getLogger("publisher.generator")

def clean_semantic_post_html(html_content: str) -> str:
    """
    Normalizes article HTML strictly to the WordPress Classic Editor standard:
    - Headings strictly formatted as <h6><strong>Subheading Title</strong></h6> (Classic Editor breadcrumb 'H6 » STRONG').
    - Body content in clean <p>...</p> tags.
    - Strips all callout boxes (div.key-takeaways, etc.), FAQ items, blockquotes, and disclaimers from the body.
    - Strips any wrapper divs and inline styles.
    """
    if not html_content:
        return ""
    soup = BeautifulSoup(html_content, "html.parser")
    
    # 1. Remove blockquotes
    for b in list(soup.find_all("blockquote")):
        b.decompose()
        
    # 2. Remove unwanted callout boxes, FAQ divs, disclaimer divs by class
    for el in list(soup.find_all(class_=re.compile(r"key-takeaways|takeaways|faq|disclaimer|medical-disclaimer", re.I))):
        el.decompose()

    # 3. Remove unwanted headings (FAQ, Takeaways, Disclaimer) and normalize legitimate headings
    for h in list(soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])):
        if h.parent is None:
            continue
        htext = h.get_text().strip()
        htext_lower = htext.lower()
        if any(bad in htext_lower for bad in ["key takeaway", "frequently asked", "medical disclaimer", "disclaimer"]):
            h.decompose()
        else:
            new_h = soup.new_tag("h6")
            new_strong = soup.new_tag("strong")
            new_strong.string = htext
            new_h.append(new_strong)
            h.replace_with(new_h)

    # 4. Clean paragraphs and remove disclaimer paragraphs
    for p in list(soup.find_all("p")):
        if p.parent is None:
            continue
        p_text = p.get_text().strip()
        p_lower = p_text.lower()
        if not p_text or p_lower.startswith("medical disclaimer:") or p_lower.startswith("disclaimer:"):
            p.decompose()
        else:
            p.attrs = {}

    # 5. Unwrap all remaining divs (leaving only semantic h6/strong and p)
    while soup.find("div"):
        div = soup.find("div")
        div.unwrap()

    result = str(soup).strip()
    result = re.sub(r"\n\s*\n+", "\n\n", result)
    return result

class ContentGenerator:
    def __init__(
        self,
        ai_provider: Optional[str] = None,
        openrouter_api_key: Optional[str] = None,
        openrouter_model: Optional[str] = None,
        anthropic_api_key: Optional[str] = None,
        anthropic_model: Optional[str] = None
    ):
        self.ai_provider = ai_provider if ai_provider is not None else settings.AI_PROVIDER
        resolved_openrouter_key = openrouter_api_key if openrouter_api_key is not None else settings.OPENROUTER_API_KEY
        self.openrouter_client = OpenRouterClient(
            api_key=resolved_openrouter_key,
            model=openrouter_model or settings.OPENROUTER_MODEL
        )
        resolved_anthropic_key = anthropic_api_key if anthropic_api_key is not None else settings.ANTHROPIC_API_KEY
        self.anthropic_api_key = resolved_anthropic_key.strip() if resolved_anthropic_key else ""
        self.anthropic_model = anthropic_model or settings.ANTHROPIC_MODEL
        self.anthropic_client = None

    async def generate_draft(
        self,
        topic_name: str,
        research_articles: List[Dict[str, Any]],
        rules: ContentRule,
        deviation_angle_instruction: Optional[str] = None,
        site_name: Optional[str] = None,
        avoid_titles: Optional[List[str]] = None,
        angle_seed: Optional[int] = None,
        site_description: Optional[str] = None,
        domain_mode: Optional[str] = None,
        preserve_custom_categories: bool = False
    ) -> Dict[str, Any]:
        """
        Generates an article draft grounded strictly in the research articles.
        Routes via OpenRouter Free AI (or Claude if configured), with local sandbox fallback.
        """
        from backend.services.free_search_provider import FreeOnlineSearchProvider
        from backend.services.procedural_writer import HR_ANGLES, MED_ANGLES, TECH_BUSINESS_ANGLES, build_clean_slug

        mode = domain_mode or FreeOnlineSearchProvider.detect_domain_mode(
            topic_name,
            site_name=site_name,
            site_description=site_description,
            rules_name=rules.name if rules else None,
        )
        is_hr = (mode == "hr")

        if not self.openrouter_client.is_configured() and not self.anthropic_client:
            logger.info("Neither OpenRouter nor Anthropic configured. Using varied procedural generator.")
            return self._generate_sandbox_draft(
                topic_name, research_articles, rules, deviation_angle_instruction,
                site_name=site_name, avoid_titles=avoid_titles, angle_seed=angle_seed,
                site_description=site_description, domain_mode=mode,
                preserve_custom_categories=preserve_custom_categories
            )

        # Prepare research grounding summary
        research_context = []
        for idx, art in enumerate(research_articles, start=1):
            claims_str = "\n".join([f"  - {c}" for c in art.get("key_claims", [])])
            research_context.append(
                f"Source {idx}:\n"
                f"- Title: {art.get('title')}\n"
                f"- URL: {art.get('url')}\n"
                f"- Source Outlet: {art.get('source')}\n"
                f"- Published Date: {art.get('publish_date')}\n"
                f"- Key Claims / Extracted Facts:\n{claims_str}\n"
                f"- Full Excerpt:\n{art.get('full_text', '')[:2500]}\n"
            )
        grounding_text = "\n---\n".join(research_context)

        if mode == "hr":
            target_pub = site_name or "The HR Review"
            system_prompt = (
                f"You are an expert HR industry analyst, workplace trends journalist, and human capital SEO specialist writing for {target_pub}. "
                "Your task is to synthesize verified research, workforce surveys, and industry intelligence into an engaging, authoritative, and original article draft. "
                "\n\nCRITICAL CONSTRAINTS & FORMAT RULES:\n"
                "1. AUTHENTIC WORKFORCE & HR NEWS GROUNDING: Never hallucinate or use vague generic boilerplate. "
                "You MUST state the real workplace development, name the real survey, firm, legal case, or publication outlet (e.g. 'According to workforce data reported by...', 'Research from SHRM indicates...'), "
                "cite specific metrics, percentages, or survey findings from the sources, and ground the lead sentence in actual facts. "
                "NEVER use generic placeholder phrases.\n"
                "2. ZERO PLAGIARISM: Do not copy phrases or verbatim sentences from sources. Synthesize and write in fresh, original prose.\n"
                "3. PURE SEMANTIC WORDPRESS HTML (H6 STRONG HEADINGS): Every section header MUST be formatted strictly as: "
                "<h6><strong>Subheading Title</strong></h6> and body paragraphs as <p>Paragraph text.</p>. "
                "Do NOT use <h2>, <h3>, <div> tags, inline style attributes, artificial callout boxes, blockquotes, or FAQ accordions inside body_html. "
                "Keep the HTML completely clean and editorial, perfectly formatted for the WordPress Classic editor (matching 'H6 » STRONG' style).\n"
                "4. 5-6 SECTION ARCHITECTURE (Target 450-520 words total, matching ~480 words exact WordPress standard):\n"
                "   - 5 to 6 concise sections with 1 to 3 short paragraphs each (2-3 sentences per paragraph, 30-50 words).\n"
                "5. OUTPUT FORMAT: Respond ONLY with a valid JSON object matching the requested schema. No markdown formatting outside the JSON."
            )
            focus_examples = "'Applicant Tracking Systems', 'Employee Retention Strategies', 'AI Workforce Automation', 'Hybrid Workplace Policy', 'Payroll Tax Compliance'"
        elif mode == "tech_business":
            target_pub = site_name or "Enterprise Industry Brief"
            system_prompt = (
                f"You are an expert technology, governance, risk, and enterprise business journalist writing for {target_pub}. "
                "Your task is to synthesize verified industry news, regulatory developments, and market research into an engaging, authoritative, and original article draft. "
                "\n\nCRITICAL CONSTRAINTS & FORMAT RULES:\n"
                "1. AUTHENTIC INDUSTRY GROUNDING: Never hallucinate or use vague generic boilerplate. "
                "You MUST state the real development, name the organization, standard, or publication outlet reported in the sources, "
                "cite concrete metrics, percentages, or policy facts from the sources, and ground the lead sentence in actual facts.\n"
                "2. ZERO PLAGIARISM: Do not copy phrases or verbatim sentences from sources. Synthesize and write in fresh, original prose.\n"
                "3. PURE SEMANTIC WORDPRESS HTML (H6 STRONG HEADINGS): Every section header MUST be formatted strictly as: "
                "<h6><strong>Subheading Title</strong></h6> and body paragraphs as <p>Paragraph text.</p>. "
                "Do NOT use <h2>, <h3>, <div> tags, inline style attributes, artificial callout boxes, blockquotes, or FAQ accordions inside body_html. "
                "Keep the HTML completely clean and editorial, perfectly formatted for the WordPress Classic editor (matching 'H6 » STRONG' style).\n"
                "4. 5-6 SECTION ARCHITECTURE (Target 450-520 words total, matching ~480 words exact WordPress standard):\n"
                "   - 5 to 6 concise sections with 1 to 3 short paragraphs each (2-3 sentences per paragraph, 30-50 words).\n"
                "5. OUTPUT FORMAT: Respond ONLY with a valid JSON object matching the requested schema. No markdown formatting outside the JSON."
            )
            focus_examples = "'Zero Trust Architecture', 'AI Governance Policy', 'Cloud Cost Optimization', 'Third Party Risk', 'Enterprise Cyber Resilience'"
        else:
            system_prompt = (
                "You are an expert medical science communicator, clinical journalist, and healthcare SEO specialist. "
                "Your task is to synthesize verified research into an engaging, authoritative, and original article draft. "
                "\n\nCRITICAL CONSTRAINTS & FORMAT RULES:\n"
                "1. AUTHENTIC CLINICAL NEWS GROUNDING: Never hallucinate or use vague generic boilerplate. "
                "You MUST state the real news event, name the real journal or publication outlet (e.g. 'According to research published in...'), "
                "cite specific cohort sizes, percentages, or trial outcomes from the sources, and ground the lead sentence in actual facts. "
                "NEVER use generic placeholder phrases like 'represents a specialized healthcare development'.\n"
                "2. ZERO PLAGIARISM: Do not copy phrases or verbatim sentences from sources. Synthesize and write in fresh, original prose.\n"
                "3. PURE SEMANTIC WORDPRESS HTML (H6 STRONG HEADINGS): Every section header MUST be formatted strictly as: "
                "<h6><strong>Subheading Title</strong></h6> and body paragraphs as <p>Paragraph text.</p>. "
                "Do NOT use <h2>, <h3>, <div> tags, inline style attributes, artificial callout boxes, blockquotes, or FAQ accordions inside body_html. "
                "Keep the HTML completely clean and editorial, perfectly formatted for the WordPress Classic editor (matching 'H6 » STRONG' style).\n"
                "4. 5-6 SECTION ARCHITECTURE (Target 450-520 words total, matching ~480 words exact WordPress standard):\n"
                "   - 5 to 6 concise sections with 1 to 3 short paragraphs each (2-3 sentences per paragraph, 30-50 words).\n"
                "5. OUTPUT FORMAT: Respond ONLY with a valid JSON object matching the requested schema. No markdown formatting outside the JSON."
            )
            focus_examples = "'Linked-Color Imaging', 'Endoscopic Cancer Screening', 'Clinical AI Screening', 'Gastric Detection Model'"

        user_prompt = f"""
TOPIC CATEGORY: {topic_name}

CONTENT RULES & CONFIGURATION:
- Tone/Voice: {rules.tone}
- Target Word Count: 450 to 520 words (5-6 sections, 1-3 short paragraphs each, ~480 words total)
- Heading Structure: Exactly 5-6 clean <h6><strong>Subheading</strong></h6> sections (No custom styled divs, no h2, no inline CSS)
- Target Audience & Reading Level: {rules.reading_level}
- Style Guide Directives: {rules.style_guide_text}
- Mandatory Disclaimer Text: {rules.disclaimer_text}

CRITICAL YOAST SEO & READABILITY DIRECTIVES (MUST ACHIEVE ALL GREEN BULLETS):
1. Choose a clear 2-4 word FOCUS KEYPHRASE (e.g. {focus_examples}).
2. Placement: You MUST include the exact focus keyphrase in:
   - The SEO title / headline (frontloaded near the beginning)
   - The very first sentence of the lead paragraph
   - At least two <h6><strong> subheadings
   - The meta description (strictly 135 to 155 characters)
   - The URL slug (kebab-case)
   - The concluding summary paragraph
3. Readability & Natural Transitions: At least 30% of all sentences MUST smoothly weave in transition phrases (e.g. 'Specifically', 'Furthermore', 'Consequently', 'In addition', 'Similarly', 'Moreover', 'Therefore', 'Notably', 'However', 'Another advantage is', 'Ultimately').
4. Keep paragraphs short and scannable (2-3 sentences each, 30-50 words) and sentences mostly under 20 words.

RESEARCH SOURCES PROVIDED FOR FACTUAL GROUNDING:
{grounding_text}
"""

        # Few-Shot Style Reference Cloner
        if getattr(rules, "style_reference_sample", None) and rules.style_reference_sample.strip():
            user_prompt += f"""

FEW-SHOT VISUAL FORMAT & WORDING PLACEMENT DIRECTIVE:
The user has provided an explicit reference post to strictly emulate in structure, paragraph rhythm, and wording placement:
=== USER'S REFERENCE FORMAT TEMPLATE BEGIN ===
{rules.style_reference_sample.strip()}
=== USER'S REFERENCE FORMAT TEMPLATE END ===

CRITICAL STYLE CLONING INSTRUCTIONS:
1. HEADLINE EMULATION: Formulate a punchy, active headline matching '[Focus Keyphrase] [Subject/Action/Detail].'
2. H6 STRONG HEADINGS: Use strictly <h6><strong>Subheading Title</strong></h6> for all section headers.
3. 5-6 SECTION CADENCE: Follow the exact 5-6 section, 1-3 paragraph per section layout (~480 words total).
4. WORDING PLACEMENT: Replicate the smooth introductory lead-in, feature-by-feature progression, and forward-looking synthesis.
5. PURE HTML: Generate strictly clean <h6><strong> and <p> elements without any styled divs or blockquotes.
"""

        angles = HR_ANGLES if mode == "hr" else (TECH_BUSINESS_ANGLES if mode == "tech_business" else MED_ANGLES)
        selected_angle = angles[((angle_seed or 0) + (5 if deviation_angle_instruction else 0)) % len(angles)]
        user_prompt += f"\n\nREQUIRED EDITORIAL ANGLE:\nFrame this article through the '{selected_angle}' lens using fresh, non-repetitive phrasing and original subheadings.\n"

        if avoid_titles:
            recent_block = "\n".join(f"- {t}" for t in avoid_titles[-12:] if t)
            if recent_block:
                user_prompt += (
                    "\nANTI-OVERLAP & ORIGINALITY REQUIREMENT:\n"
                    "Do NOT reuse headline structures, opening sentences, subheadings, or boilerplate phrasing from these recent posts on this site:\n"
                    f"{recent_block}\n"
                )

        if deviation_angle_instruction:
            user_prompt += f"\n\nSPECIAL DEDUPLICATION PIVOT DIRECTIVE:\n{deviation_angle_instruction}\n"

        user_prompt += """
Please generate a complete, structured JSON response with the following keys:
{
  "focus_keyphrase": "2-4 word target focus keyphrase",
  "title": "Compelling, accurate H1 title (avoid clickbait)",
  "slug": "kebab-case-slug-containing-focus-keyphrase",
  "excerpt": "A concise 2-sentence executive summary (under 160 characters)",
  "body_html": "Full article formatted strictly with clean <h6><strong>Subheading</strong></h6> headings and <p> paragraph tags across 5-6 concise sections (strictly 450-520 words total). Do NOT include <h1>, <h2>, <div>, or inline style attributes in body_html.",
  "meta_title": "SEO Title (45-60 characters, keyword frontloaded)",
  "meta_description": "Compelling Meta Description (strictly 135-155 characters) containing the focus keyphrase",
  "tags": ["tag1", "tag2", "tag3", "tag4"],
  "categories": [""" + f'"{topic_name}"' + """],
  "key_takeaways": ["Takeaway 1", "Takeaway 2", "Takeaway 3"],
  "disclaimer": """ + f'"{rules.disclaimer_text}"' + """,
  "sources_used": [
    {"title": "Source title", "url": "https://...", "domain": "domain.com"}
  ]
}

CRITICAL: Output ONLY the raw JSON object starting directly with '{'. Do not include thinking steps, preamble, explanations, or text outside the JSON object.
"""

        llm_temp = 0.8 if deviation_angle_instruction else 0.65

        # 1. Try OpenRouter Free AI if configured (preferred free route)
        if self.openrouter_client.is_configured():
            try:
                logger.info(f"Generating draft using OpenRouter Free AI ({self.openrouter_client.model})...")
                res = await asyncio.to_thread(
                    self.openrouter_client.generate_chat_completion,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=llm_temp,
                    max_tokens=2000
                )
                if isinstance(res, dict) and "body_html" in res:
                    res["body_html"] = clean_semantic_post_html(res["body_html"])
                    if res.get("focus_keyphrase") and res.get("title"):
                        res["slug"] = build_clean_slug(res["focus_keyphrase"], res.get("slug") or res["title"], topic_name)
                    res["is_hr"] = is_hr
                    res["domain_mode"] = mode
                    if preserve_custom_categories:
                        res["categories"] = [topic_name]
                    return res
            except Exception as e:
                logger.warning(f"OpenRouter generation failed ({e}). Proceeding to secondary provider or sandbox fallback...")

        # 2. Try Anthropic Claude if configured
        if self.anthropic_api_key and self.anthropic_api_key.startswith("sk-ant-"):
            try:
                if not self.anthropic_client:
                    import anthropic
                    self.anthropic_client = anthropic.Anthropic(api_key=self.anthropic_api_key)
                response = await asyncio.to_thread(
                    self.anthropic_client.messages.create,
                    model=self.anthropic_model,
                    max_tokens=2000,
                    system=system_prompt,
                    messages=[{"role": "user", "content": user_prompt}]
                )
                raw_text = response.content[0].text.strip()
                
                # Clean possible markdown wrapping
                if raw_text.startswith("```json"):
                    raw_text = raw_text[7:]
                if raw_text.startswith("```"):
                    raw_text = raw_text[3:]
                if raw_text.endswith("```"):
                    raw_text = raw_text[:-3]

                parsed = json.loads(raw_text.strip())
                if isinstance(parsed, dict) and "body_html" in parsed:
                    parsed["body_html"] = clean_semantic_post_html(parsed["body_html"])
                    if parsed.get("focus_keyphrase") and parsed.get("title"):
                        parsed["slug"] = build_clean_slug(parsed["focus_keyphrase"], parsed.get("slug") or parsed["title"], topic_name)
                    parsed["is_hr"] = is_hr
                    parsed["domain_mode"] = mode
                    if preserve_custom_categories:
                        parsed["categories"] = [topic_name]
                return parsed

            except Exception as e:
                logger.warning(f"Claude API call failed ({e}). Falling back to sandbox generator.")

        # 3. Deterministic varied procedural generator fallback
        logger.info(f"Executing varied procedural generator for topic '{topic_name}'...")
        return self._generate_sandbox_draft(
            topic_name, research_articles, rules, deviation_angle_instruction,
            site_name=site_name, avoid_titles=avoid_titles, angle_seed=angle_seed,
            site_description=site_description, domain_mode=mode,
            preserve_custom_categories=preserve_custom_categories
        )

    def _generate_sandbox_draft(
        self,
        topic_name: str,
        research_articles: List[Dict[str, Any]],
        rules: ContentRule,
        deviation_angle_instruction: Optional[str] = None,
        site_name: Optional[str] = None,
        avoid_titles: Optional[List[str]] = None,
        angle_seed: Optional[int] = None,
        site_description: Optional[str] = None,
        domain_mode: Optional[str] = None,
        preserve_custom_categories: bool = False
    ) -> Dict[str, Any]:
        """
        Delegates fallback synthesis to the combinatorial, source-grounded procedural writer
        so cross-article overlap remains low while maintaining 100% Yoast SEO & Readability compliance.
        """
        from backend.services.free_search_provider import FreeOnlineSearchProvider
        from backend.services.procedural_writer import generate_varied_procedural_draft

        mode = domain_mode or FreeOnlineSearchProvider.detect_domain_mode(
            topic_name,
            site_name=site_name,
            site_description=site_description,
            rules_name=rules.name if rules else None,
        )
        draft = generate_varied_procedural_draft(
            topic_name=topic_name,
            research_articles=research_articles,
            rules=rules,
            is_hr=(mode == "hr"),
            deviation_angle_instruction=deviation_angle_instruction,
            avoid_titles=avoid_titles,
            angle_seed=angle_seed,
            domain_mode=mode,
            preserve_custom_categories=preserve_custom_categories,
        )
        draft["body_html"] = clean_semantic_post_html(draft.get("body_html", ""))
        return draft
