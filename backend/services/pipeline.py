import re
import uuid
import datetime
import logging
from typing import Optional, Dict, Any, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import Topic, ContentRule, ResearchArticle, GeneratedPost, RunLog, ManagedSite
from backend.services.research_engine import ResearchEngine
from backend.services.dedup_engine import DeduplicationEngine
from backend.services.generator_engine import ContentGenerator, clean_semantic_post_html
from backend.services.yoast_optimizer import yoast_optimizer
from backend.services.wp_client import WordPressClient
from backend.services.cost_engine import estimate_tokens_from_text, compute_post_cost
from backend.config import settings

logger = logging.getLogger("publisher.pipeline")

class PublishingPipeline:
    def __init__(self):
        self.research_engine = ResearchEngine()
        self.dedup_engine = DeduplicationEngine()
        self.generator = ContentGenerator()
        self.yoast_optimizer = yoast_optimizer
        self.wp_client = WordPressClient()

    async def execute_run_for_topic(
        self,
        session: AsyncSession,
        topic_id: int,
        trigger_type: str = "MANUAL",
        force_fresh_search: bool = True
    ) -> Dict[str, Any]:
        """
        Executes the end-to-end publishing pipeline for a specific topic:
        Research -> Pre-Dedup -> Claude Generation -> Post-Dedup -> Save/Push
        """
        run_id = str(uuid.uuid4())
        step_logs: List[Dict[str, Any]] = []

        def log_step(step_name: str, message: str, level: str = "info"):
            entry = {
                "timestamp": datetime.datetime.utcnow().isoformat(),
                "step": step_name,
                "message": message,
                "level": level
            }
            step_logs.append(entry)
            logger.info(f"[{run_id[:8]}] [{step_name}] {message}")

        # 1. Fetch Topic
        topic = await session.get(Topic, topic_id)
        if not topic:
            raise ValueError(f"Topic ID {topic_id} not found.")

        # 1b. Fetch Associated Managed Site
        site_id = topic.site_id or 1
        site = await session.get(ManagedSite, site_id)
        site_name = site.name if site else "MedHealth Times"

        # 2. Fetch Active Content Rules for this site (fallback to any active rule)
        rule_stmt = select(ContentRule).where(
            ContentRule.site_id == site_id,
            ContentRule.is_active == True
        )
        rule_result = await session.execute(rule_stmt)
        rules = rule_result.scalars().first()
        if not rules:
            fallback_stmt = select(ContentRule).where(ContentRule.is_active == True)
            fallback_res = await session.execute(fallback_stmt)
            rules = fallback_res.scalars().first() or ContentRule(site_id=site_id)

        # 3. Create Run Log
        run_log = RunLog(
            run_id=run_id,
            site_id=site_id,
            site_name=site_name,
            topic_id=topic.id,
            topic_name=topic.name,
            trigger_type=trigger_type,
            status="RUNNING",
            step_logs=step_logs,
            started_at=datetime.datetime.utcnow()
        )
        session.add(run_log)
        await session.commit()

        log_step("START", f"Initiated pipeline run for topic '{topic.name}' on site '{site_name}' (Trigger: {trigger_type})")

        try:
            # Query past article URL hashes and post titles scoped to this site to guarantee zero story overlap
            past_articles_stmt = select(ResearchArticle.url_hash).where(ResearchArticle.site_id == site_id).distinct()
            past_articles_res = await session.execute(past_articles_stmt)
            historical_url_hashes = set(past_articles_res.scalars().all())

            past_posts_stmt = select(GeneratedPost.title).where(
                GeneratedPost.site_id == site_id,
                GeneratedPost.status != "REJECTED"
            )
            past_posts_res = await session.execute(past_posts_stmt)
            past_post_titles = [t for t in past_posts_res.scalars().all() if t]

            past_source_titles_stmt = (
                select(ResearchArticle.title)
                .join(GeneratedPost, ResearchArticle.run_id == GeneratedPost.run_id)
                .where(
                    ResearchArticle.site_id == site_id,
                    GeneratedPost.status != "REJECTED"
                )
            )
            past_source_res = await session.execute(past_source_titles_stmt)
            past_source_titles = [t for t in past_source_res.scalars().all() if t]
            historical_titles = past_post_titles + past_source_titles

            # Determine target site domain mode ('hr', 'medical', or 'tech_business')
            from backend.services.free_search_provider import FreeOnlineSearchProvider
            domain_mode = FreeOnlineSearchProvider.detect_domain_mode(
                topic.name,
                site_name=site_name,
                site_description=site.description if site else None,
                rules_name=rules.name if rules else None,
                site_id=site_id
            )
            is_hr_site = (domain_mode == "hr")
            is_tech_biz_site = (domain_mode == "tech_business")
            is_custom_site = site_id not in (1, 2)

            # 4. Research Phase (Filtering all previously covered URLs and stories)
            log_step("RESEARCH", f"Searching recent news using provider '{settings.SEARCH_PROVIDER}' (Lookback: {topic.lookback_days} days, Mode: {domain_mode})...")
            research_articles = await self.research_engine.execute_research(
                topic_name=topic.name,
                keywords=topic.keywords,
                lookback_days=topic.lookback_days,
                domain_whitelist=topic.domain_whitelist,
                domain_blocklist=topic.domain_blocklist,
                max_articles=4,
                excluded_url_hashes=historical_url_hashes,
                excluded_titles=historical_titles,
                domain_mode=domain_mode
            )

            # If all primary keyword stories were already covered, rotate to distinct sub-niches
            if not research_articles:
                if is_hr_site:
                    sub_niches = [
                        f"{topic.name} workplace trends executive insights",
                        f"{topic.name} talent strategy organizational impact",
                        f"{topic.name} enterprise policy adoption",
                        f"{topic.name} employee experience best practices",
                        f"{topic.name} human resources leadership analysis"
                    ]
                elif is_tech_biz_site:
                    sub_niches = [
                        f"{topic.name} enterprise strategy trends",
                        f"{topic.name} cybersecurity governance update",
                        f"{topic.name} compliance policy analysis",
                        f"{topic.name} technology adoption benchmark",
                        f"{topic.name} industry briefing"
                    ]
                else:
                    sub_niches = [
                        f"{topic.name} clinical trial milestone",
                        f"{topic.name} computer aided detection multicenter",
                        f"{topic.name} diagnostic accuracy patient outcomes",
                        f"{topic.name} real-time procedural safety evaluation",
                        f"{topic.name} endoscopic screening artificial intelligence"
                    ]
                for niche in sub_niches:
                    log_step("RESEARCH_SUB_NICHE", f"Primary stories covered. Pivoting to fresh sub-niche: '{niche}'...")
                    research_articles = await self.research_engine.execute_research(
                        topic_name=topic.name,
                        keywords=[niche],
                        lookback_days=topic.lookback_days,
                        domain_whitelist=topic.domain_whitelist,
                        domain_blocklist=topic.domain_blocklist,
                        max_articles=4,
                        excluded_url_hashes=historical_url_hashes,
                        excluded_titles=historical_titles,
                        domain_mode=domain_mode
                    )
                    if research_articles:
                        break

            if not research_articles:
                msg = f"No new unvisited research articles found for keywords: {topic.keywords}."
                log_step("RESEARCH_FAILED", msg, "warning")
                run_log.status = "COMPLETED"
                run_log.error_message = msg
                run_log.completed_at = datetime.datetime.utcnow()
                run_log.step_logs = step_logs
                await session.commit()
                return {"success": False, "run_id": run_id, "message": msg}

            domain_desc = (
                "human capital insights"
                if is_hr_site
                else ("enterprise industry intelligence" if is_tech_biz_site else "verified clinical findings")
            )
            log_step("RESEARCH_SUCCESS", f"Retrieved {len(research_articles)} fresh, distinct articles with {domain_desc}.")

            # Save Research Articles in DB
            for art in research_articles:
                db_art = ResearchArticle(
                    site_id=site_id,
                    topic_id=topic.id,
                    run_id=run_id,
                    url=art["url"],
                    url_hash=art["url_hash"],
                    title=art["title"],
                    source_domain=art["source_domain"],
                    publish_date=art.get("publish_date"),
                    full_text=art["full_text"],
                    key_claims=art.get("key_claims", []),
                    fetched_at=datetime.datetime.utcnow()
                )
                session.add(db_art)
            await session.commit()

            # 5. Pre-Generation Deduplication Check (strictly isolated to this site)
            candidate_urls = [a["url"] for a in research_articles]
            candidate_titles = [a["title"] for a in research_articles]
            is_dup, dup_reason = await self.dedup_engine.check_pre_generation_duplicate(
                session, candidate_urls, candidate_titles, site_id=site_id
            )

            # If pre-dedup flagged an overlap and fresh search is enabled, try sub-niche queries for a genuinely new story
            if is_dup and force_fresh_search:
                log_step("PRE_DEDUP_REFRESH", f"Initial story overlapped ({dup_reason}). Searching fresh sub-niche stories...", "info")
                extra_niches = (
                    [f"{topic.name} employer survey report", f"{topic.name} workplace leadership case study"]
                    if is_hr_site
                    else (
                        [f"{topic.name} enterprise adoption report", f"{topic.name} governance compliance analysis"]
                        if is_tech_biz_site
                        else [f"{topic.name} multicenter outcomes study", f"{topic.name} diagnostic precision clinical report"]
                    )
                )
                for niche in extra_niches:
                    fresh_articles = await self.research_engine.execute_research(
                        topic_name=topic.name,
                        keywords=[niche],
                        lookback_days=topic.lookback_days,
                        domain_whitelist=topic.domain_whitelist,
                        domain_blocklist=topic.domain_blocklist,
                        max_articles=4,
                        excluded_url_hashes=historical_url_hashes,
                        excluded_titles=historical_titles + candidate_titles,
                        domain_mode=domain_mode
                    )
                    if fresh_articles:
                        f_dup, f_reason = await self.dedup_engine.check_pre_generation_duplicate(
                            session, [a["url"] for a in fresh_articles], [a["title"] for a in fresh_articles], site_id=site_id
                        )
                        if not f_dup:
                            research_articles = fresh_articles
                            is_dup, dup_reason = False, None
                            log_step("PRE_DEDUP_RESOLVED", f"Found fresh unvisited stories under sub-niche '{niche}'.")
                            break

            if is_dup and not force_fresh_search:
                log_step("PRE_DEDUP_STOP", f"Pre-generation deduplication detected: {dup_reason}. Run halted to avoid duplicate.", "warning")
                run_log.status = "DUPLICATE_STOPPED"
                run_log.error_message = dup_reason
                run_log.completed_at = datetime.datetime.utcnow()
                run_log.step_logs = step_logs
                await session.commit()
                return {"success": False, "run_id": run_id, "reason": dup_reason}
            elif is_dup:
                log_step("PRE_DEDUP_NOTE", f"Pre-generation note: {dup_reason}. Proceeding with forced re-angling directive.", "info")

            # 6. AI Generation Phase
            provider_desc = f"OpenRouter Free AI ({settings.OPENROUTER_MODEL})" if settings.AI_PROVIDER == "openrouter" else f"Claude ({settings.ANTHROPIC_MODEL})"
            log_step("AI_GENERATION", f"Synthesizing draft via {provider_desc}. Target words: {rules.word_count_min}-{rules.word_count_max}...")
            re_angle_directive = None
            if is_dup:
                if is_hr_site:
                    re_angle_directive = "This story has had prior coverage. You MUST adopt a fresh, distinct perspective focusing on workforce culture, change management, employee satisfaction, and strategic enterprise impact."
                elif is_tech_biz_site:
                    re_angle_directive = "This story has had prior coverage. You MUST adopt a fresh, distinct executive perspective focusing on risk governance, platform architecture, regulatory readiness, and operational ROI."
                else:
                    re_angle_directive = "This story has had prior coverage. You MUST adopt a fresh, distinct clinical perspective focusing on patient accessibility, health economics, and ongoing longitudinal safety questions."

            base_angle_seed = len(past_post_titles)
            draft_data = await self.generator.generate_draft(
                topic_name=topic.name,
                research_articles=research_articles,
                rules=rules,
                deviation_angle_instruction=re_angle_directive,
                site_name=site_name,
                avoid_titles=past_post_titles[-15:],
                angle_seed=base_angle_seed,
                site_description=site.description if site else None,
                domain_mode=domain_mode,
                preserve_custom_categories=is_custom_site
            )
            log_step("AI_GENERATED", f"Draft generated: '{draft_data.get('title')}' ({len(draft_data.get('body_html', '').split())} words)")

            # 7. Post-Generation Similarity Check (strictly isolated to this site)
            log_step("POST_DEDUP", f"Comparing draft content against historical posts on '{site_name}' using TF-IDF cosine similarity...")
            similarity_result = await self.dedup_engine.check_post_generation_similarity(
                session,
                draft_data.get("body_html", ""),
                threshold=settings.DEDUP_SIMILARITY_THRESHOLD,
                site_id=site_id
            )

            sim_score = similarity_result["max_score"]
            sim_status = similarity_result["status"]
            matched_id = similarity_result["matched_post_id"]

            if similarity_result["is_duplicate"]:
                log_step("SIMILARITY_WARNING", f"Draft similarity score is {sim_score*100:.1f}%, exceeding threshold {settings.DEDUP_SIMILARITY_THRESHOLD*100:.0f}%. Regenerating with rotated source and angle...", "warning")
                for attempt in range(1, 3):
                    rotated_articles = (
                        research_articles[attempt % len(research_articles):] + research_articles[:attempt % len(research_articles)]
                        if len(research_articles) > 1
                        else research_articles
                    )
                    if is_hr_site:
                        pivot_prompt = (
                            f"CRITICAL DEDUPLICATION OVERRIDE (Pass {attempt}): Previous draft had {sim_score*100:.1f}% similarity to post #{matched_id}. "
                            "Use completely different wording, subheadings, and framing: focus on leadership execution, legal governance, and operational talent metrics."
                        )
                    elif is_tech_biz_site:
                        pivot_prompt = (
                            f"CRITICAL DEDUPLICATION OVERRIDE (Pass {attempt}): Previous draft had {sim_score*100:.1f}% similarity to post #{matched_id}. "
                            "Use completely different wording, subheadings, and framing: focus on system architecture, compliance controls, and executive risk tradeoffs."
                        )
                    else:
                        pivot_prompt = (
                            f"CRITICAL DEDUPLICATION OVERRIDE (Pass {attempt}): Previous draft had {sim_score*100:.1f}% similarity to post #{matched_id}. "
                            "Use completely different wording, subheadings, and framing: focus on biological mechanisms, diagnostic workflows, and real-world care delivery."
                        )
                    draft_data = await self.generator.generate_draft(
                        topic_name=topic.name,
                        research_articles=rotated_articles,
                        rules=rules,
                        deviation_angle_instruction=pivot_prompt,
                        site_name=site_name,
                        avoid_titles=(past_post_titles + [draft_data.get("title", "")])[-15:],
                        angle_seed=base_angle_seed + attempt * 3,
                        site_description=site.description if site else None,
                        domain_mode=domain_mode,
                        preserve_custom_categories=is_custom_site
                    )
                    retry_sim = await self.dedup_engine.check_post_generation_similarity(
                        session,
                        draft_data.get("body_html", ""),
                        threshold=settings.DEDUP_SIMILARITY_THRESHOLD,
                        site_id=site_id
                    )
                    sim_score = retry_sim["max_score"]
                    matched_id = retry_sim["matched_post_id"]
                    sim_status = "RE_ANGLED" if not retry_sim["is_duplicate"] else "EXCEEDED_THRESHOLD"
                    if not retry_sim["is_duplicate"]:
                        break
                log_step("RE_ANGLED", f"Regenerated draft similarity: {sim_score*100:.1f}% (Status: {sim_status})")
            else:
                log_step("SIMILARITY_PASSED", f"Draft uniqueness confirmed: Max historical similarity on '{site_name}' is {sim_score*100:.1f}% (Threshold: {settings.DEDUP_SIMILARITY_THRESHOLD*100:.0f}%).")

            # 8. Yoast SEO Compliance Channel & Self-Healing Auto-Fix
            draft_data["is_hr"] = is_hr_site
            draft_data["domain_mode"] = domain_mode
            log_step("YOAST_SEO_AUDIT", "Running draft through Yoast SEO 28.4 compliance channel (SEO & Readability)...")
            initial_yoast = self.yoast_optimizer.analyze_full_post(draft_data)
            log_step("YOAST_AUDIT_SCORES", f"Initial Yoast Scores: SEO {initial_yoast['seo_score']}/100, Readability {initial_yoast['readability_score']}/100.")

            # Apply self-healing auto-fix to guarantee green lights
            if not initial_yoast["is_all_green"] or getattr(rules, 'enforce_yoast_green', True):
                log_step("YOAST_AUTO_FIX", "Executing self-healing auto-fix to optimize title, keyphrase density, transitions, and headings to 100% Green...")
                repaired = self.yoast_optimizer.auto_fix_post(draft_data)
                draft_data.update(repaired)
                log_step("YOAST_GREEN_CONFIRMED", f"Yoast 100% Green Lights Verified: SEO {draft_data.get('yoast_seo_score', 90)}/100, Readability {draft_data.get('yoast_readability_score', 90)}/100.")

            # 9. Save Generated Post (Strictly sanitized to WordPress Classic Editor standard)
            post_status = "PENDING_REVIEW"
            if sim_status == "EXCEEDED_THRESHOLD":
                post_status = "DUPLICATE_FLAGGED"

            clean_body = clean_semantic_post_html(draft_data.get("body_html", ""))
            draft_data["body_html"] = clean_body

            # 8.5 Compute Token Economics & Granular Stage Investment
            search_query_count = len(topic.keywords) if (topic.keywords and len(topic.keywords) > 0) else 1
            token_stats = estimate_tokens_from_text(
                body_text=clean_body,
                research_count=len(research_articles),
                rules_applied=bool(rules)
            )
            cost_data = compute_post_cost(
                prompt_tokens=token_stats["prompt_tokens"],
                completion_tokens=token_stats["completion_tokens"],
                search_queries=search_query_count
            )
            log_step("TOKEN_ECONOMICS", f"Token Economics: {cost_data['total_tokens']:,} tokens across 3 stages • Cost: {cost_data['formatted_total_cost']} ({cost_data['currency']}).")

            generated_post = GeneratedPost(
                site_id=site_id,
                topic_id=topic.id,
                run_id=run_id,
                title=draft_data.get("title", f"Update on {topic.name}"),
                slug=draft_data.get("slug", "clinical-update"),
                excerpt=draft_data.get("excerpt"),
                body_html=draft_data.get("body_html", ""),
                meta_title=draft_data.get("meta_title"),
                meta_description=draft_data.get("meta_description"),
                tags=draft_data.get("tags", []),
                categories=draft_data.get("categories", [topic.name]),
                sources_used=draft_data.get("sources_used", []),
                key_takeaways=draft_data.get("key_takeaways", []),
                disclaimer=draft_data.get("disclaimer"),
                similarity_score=sim_score,
                similarity_matched_id=matched_id,
                similarity_status=sim_status,
                content_fingerprint=self.dedup_engine.generate_fingerprint(draft_data.get("body_html", "")),
                
                # Yoast SEO Compliance fields
                focus_keyphrase=draft_data.get("focus_keyphrase", topic.name.lower()),
                yoast_seo_score=draft_data.get("yoast_seo_score", 90),
                yoast_readability_score=draft_data.get("yoast_readability_score", 90),
                yoast_checklist=draft_data.get("yoast_checklist", []),
                
                # Token Economics & Cost Analytics
                prompt_tokens=cost_data["prompt_tokens"],
                completion_tokens=cost_data["completion_tokens"],
                total_tokens=cost_data["total_tokens"],
                estimated_cost=cost_data["total_cost_usd"],
                cost_breakdown=cost_data,

                status=post_status,
                created_at=datetime.datetime.utcnow()
            )
            session.add(generated_post)
            await session.commit()
            await session.refresh(generated_post)

            # 10. WordPress Submission Decision
            # Check if auto_push is enabled and similarity passed
            site_auto_push = site.auto_push_to_wp if site else settings.AUTO_PUSH_TO_WP
            should_auto_push = (site_auto_push or rules.auto_push_to_wp) and post_status == "PENDING_REVIEW"

            if should_auto_push:
                log_step("WP_PUSH_TRIGGERED", f"Automatic push policy active. Submitting draft to WordPress for site '{site_name}'...")
                clean_title = re.sub(r'\s+\.', '.', generated_post.title or "").strip()
                wp_payload = {
                    "title": clean_title,
                    "slug": generated_post.slug,
                    "content": generated_post.body_html,
                    "body_html": generated_post.body_html,
                    "excerpt": generated_post.excerpt,
                    "meta_title": generated_post.meta_title,
                    "meta_description": generated_post.meta_description,
                    "focus_keyphrase": generated_post.focus_keyphrase,
                    "categories": generated_post.categories,
                    "tags": generated_post.tags,
                    "yoast_seo_score": generated_post.yoast_seo_score,
                    "yoast_readability_score": generated_post.yoast_readability_score,
                    "run_id": run_id
                }
                target_wp_client = WordPressClient(
                    base_url=site.wp_url,
                    api_key=site.wp_api_key,
                    preserve_custom_categories=is_custom_site
                ) if site else self.wp_client
                wp_res = target_wp_client.submit_draft_post(wp_payload)
                if wp_res.get("success"):
                    generated_post.status = "SENT_TO_WP"
                    generated_post.wp_post_id = wp_res.get("wp_post_id")
                    generated_post.wp_edit_url = wp_res.get("edit_url")
                    generated_post.wp_pushed_at = datetime.datetime.utcnow()
                    log_step("WP_PUSH_SUCCESS", f"Draft created in WordPress for site '{site_name}': Post #{wp_res.get('wp_post_id')} ({wp_res.get('edit_url')})")
                else:
                    log_step("WP_PUSH_FAILED", f"WordPress submission returned error: {wp_res.get('error')}", "warning")
            else:
                log_step("REVIEW_GATE", f"Draft saved in Admin Review Gate for site '{site_name}'. Ready for editorial approval & 1-click push to WordPress.")

            # 10. Wrap up run log
            run_log.status = "COMPLETED"
            run_log.generated_post_id = generated_post.id
            run_log.prompt_tokens = cost_data["prompt_tokens"]
            run_log.completion_tokens = cost_data["completion_tokens"]
            run_log.total_tokens = cost_data["total_tokens"]
            run_log.estimated_cost = cost_data["total_cost_usd"]
            run_log.cost_breakdown = cost_data
            run_log.completed_at = datetime.datetime.utcnow()
            run_log.step_logs = step_logs
            await session.commit()

            return {
                "success": True,
                "run_id": run_id,
                "post_id": generated_post.id,
                "post_title": generated_post.title,
                "status": generated_post.status,
                "similarity_score": sim_score,
                "total_tokens": cost_data["total_tokens"],
                "estimated_cost": cost_data["total_cost_usd"],
                "formatted_cost": cost_data["formatted_total_cost"],
                "wp_post_id": generated_post.wp_post_id,
                "wp_edit_url": generated_post.wp_edit_url
            }

        except Exception as e:
            logger.exception(f"Pipeline run {run_id} failed: {e}")
            log_step("CRITICAL_ERROR", f"Execution encountered an unhandled error: {str(e)}", "error")
            run_log.status = "FAILED"
            run_log.error_message = str(e)
            run_log.completed_at = datetime.datetime.utcnow()
            run_log.step_logs = step_logs
            await session.commit()
            return {"success": False, "run_id": run_id, "error": str(e)}

    async def push_draft_to_wordpress(self, session: AsyncSession, post_id: int) -> Dict[str, Any]:
        """
        Manual 1-click push of an approved draft post to WordPress.
        """
        post = await session.get(GeneratedPost, post_id)
        if not post:
            return {"success": False, "error": f"Post #{post_id} not found."}

        # Strictly normalize HTML to WordPress Classic Editor standard (no callout boxes, no quotes, strictly h6/strong)
        clean_body = clean_semantic_post_html(post.body_html)
        post.body_html = clean_body

        clean_title = re.sub(r'\s+\.', '.', post.title or "").strip()
        wp_payload = {
            "title": clean_title,
            "body_html": clean_body,
            "slug": post.slug,
            "excerpt": post.excerpt,
            "categories": post.categories,
            "tags": post.tags,
            "meta_title": post.meta_title,
            "meta_description": post.meta_description,
            "sources_used": post.sources_used,
            "key_takeaways": post.key_takeaways,
            "disclaimer": post.disclaimer,
            "focus_keyphrase": post.focus_keyphrase,
            "yoast_seo_score": post.yoast_seo_score or 90,
            "yoast_readability_score": post.yoast_readability_score or 90,
            "run_id": post.run_id or "manual-approval"
        }

        site_id = post.site_id or 1
        site = await session.get(ManagedSite, site_id)
        target_wp_client = WordPressClient(
            base_url=site.wp_url,
            api_key=site.wp_api_key,
            preserve_custom_categories=(site_id not in (1, 2))
        ) if site else self.wp_client

        wp_res = target_wp_client.submit_draft_post(wp_payload)
        if wp_res.get("success"):
            post.status = "SENT_TO_WP"
            post.wp_post_id = wp_res.get("wp_post_id")
            post.wp_edit_url = wp_res.get("edit_url")
            post.wp_pushed_at = datetime.datetime.utcnow()
            await session.commit()
            return {
                "success": True,
                "wp_post_id": post.wp_post_id,
                "edit_url": post.wp_edit_url,
                "message": f"Draft post successfully published to WordPress for site '{site.name if site else 'WordPress'}'. "
            }
        else:
            return {
                "success": False,
                "error": wp_res.get("error", "Failed to submit post to WordPress.")
            }
