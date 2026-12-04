import asyncio
import logging
import datetime
import urllib.parse
import urllib.request
import re
import json
import xml.etree.ElementTree as ET
from typing import List, Dict, Any, Optional
import requests
from bs4 import BeautifulSoup
from backend.services.search_providers import SearchProvider

logger = logging.getLogger("publisher.free_search")

class FreeOnlineSearchProvider(SearchProvider):
    """
    100% Free Live Online Search Engine:
    Combines live NCBI PubMed Clinical E-Utilities (ESearch + ESummary + EFetch),
    Top Peer-Reviewed Medical Journal RSS Feeds (Nature, PLOS, BMC),
    Europe PMC Open Access REST API, and filtered DuckDuckGo News.
    
    Zero paid API keys needed; queries real-time verified sources and returns
    authentic clinical studies, trials, dates, journals, and full abstracts.
    """

    def __init__(self):
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
        }

    async def search(
        self,
        queries: List[str],
        lookback_days: int = 7,
        max_results: int = 5,
        domain_whitelist: Optional[List[str]] = None,
        domain_blocklist: Optional[List[str]] = None,
        domain_mode: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        return await asyncio.to_thread(
            self._sync_search,
            queries=queries,
            lookback_days=lookback_days,
            max_results=max_results,
            domain_whitelist=domain_whitelist,
            domain_blocklist=domain_blocklist,
            domain_mode=domain_mode
        )

    @staticmethod
    def _is_medical_query(query: str) -> bool:
        """Determines if a query belongs to clinical medicine, biotech, pharma, or healthcare."""
        q_lower = (query or "").lower()
        tokens = set(re.split(r'\W+', q_lower))
        medical_terms = {
            "cancer", "clinical", "patient", "patients", "cardiology", "cardiac",
            "oncology", "endoscopic", "endoscopy", "surgery", "surgical", "tumor",
            "biomarker", "biomarkers", "chemotherapy", "pathology", "hospital",
            "physician", "disease", "cardiovascular", "neurosurgery", "biologics",
            "mrna", "diabetic", "diabetes", "endocrinology", "nephrology", "genomics",
            "genomic", "crispr", "fda", "drug", "diagnostics", "diagnostic",
            "radiomics", "radiology", "imaging", "therapy", "therapeutic", "medical",
            "medicine", "health", "healthcare", "mental health", "telemedicine",
            "wearables", "dental", "dermatology", "orthopedic", "vaccine", "pharma",
            "biotech", "biotechnology", "microbiome", "actigraphy", "psychiatric",
            "prosthetics", "ergonomics", "infection", "pain", "neoplastic"
        }
        for term in medical_terms:
            if " " in term:
                if term in q_lower:
                    return True
            elif term in tokens:
                return True
        return False

    @classmethod
    def detect_domain_mode(
        cls,
        query: str,
        site_name: Optional[str] = None,
        site_description: Optional[str] = None,
        rules_name: Optional[str] = None,
        site_id: Optional[int] = None
    ) -> str:
        """
        Classify target domain as 'hr', 'medical', or 'tech_business'.
        Ensures newly added CIO/GRC/Tech/Finance/Custom sites never get medical PubMed routing.
        """
        site_ctx = f"{site_name or ''} {site_description or ''} {rules_name or ''}".lower()
        # Explicit site-level context first
        if any(k in site_ctx for k in ("thehrreview", "human resources", "workforce", "hr review", "hr tech", "people operations")) or re.search(r'\bhr\b', site_ctx):
            if not cls._is_medical_query(query):
                return "hr"
        if any(k in site_ctx for k in ("medhealth", "medline", "clinical", "medical", "pharma", "healthcare", "biotech")):
            if not cls._is_hr_workforce_query(query):
                return "medical"
        if site_id == 1:
            return "medical"
        if site_id == 2:
            return "hr"

        # Query-level fallback
        if cls._is_hr_workforce_query(query):
            return "hr"
        if cls._is_medical_query(query):
            return "medical"
        return "tech_business"

    @staticmethod
    def _is_hr_workforce_query(query: str) -> bool:
        """Determines if a query is within the HR, People, and Workforce Management domain."""
        q_lower = query.lower()
        # Strict exclusion for clinical/medical queries
        medical_indicators = {
            "cancer", "clinical", "patient", "cardiology", "oncology", "endoscopic",
            "surgery", "tumor", "biomarker", "chemotherapy", "pathology", "hospital",
            "physician", "disease", "cardiovascular", "neurosurgery", "biologics"
        }
        tokens = set(re.split(r'\W+', q_lower))
        if any(med in tokens or med in q_lower for med in medical_indicators):
            return False

        hr_keywords = {
            "hr", "human resources", "employee", "employees", "employer", "workforce", "workplace",
            "hiring", "recruitment", "recruiting", "onboarding", "talent", "payroll", "compensation",
            "benefits", "termination", "remote work", "hybrid work", "attendance", "absenteeism",
            "performance management", "applicant tracking", "ats", "staffing", "labor", "labour",
            "employment", "job", "career", "flsa", "eeoc", "osha", "peo", "rpo", "retention",
            "turnover", "severance", "headcount", "offboarding", "leave management", "work-life",
            "burnout", "corporate advisory", "woman leaders", "leadership", "diversity", "inclusion",
            "dei", "pre employment screening", "background screening", "employment verification",
            "hrms", "hcm", "learning management", "allocation", "pension", "retirement", "401k",
            "administration management", "applicant tracking systems", "change management",
            "compensation management", "corporate advisory", "diversity and inclusion management",
            "employee communication", "employee engagement", "employee expense management",
            "employee experience management", "employee health management", "employee learning management",
            "employee monitoring", "employee performance management", "employee satisfaction management",
            "employee training", "employee wellbeing", "employment law", "employment verification",
            "financial wellness", "hiring and onboarding", "hr reporting", "human capital management",
            "human resource management system", "human resources compliance", "labor allocation",
            "labour management", "payroll management", "payroll tax", "position management",
            "pre employment screening", "professional employer organization", "recruitment process outsourcing",
            "time and attendance management"
        }
        for kw in hr_keywords:
            if " " in kw:
                if kw in q_lower:
                    return True
            elif kw in tokens:
                return True
        return False

    def _sync_search(
        self,
        queries: List[str],
        lookback_days: int = 7,
        max_results: int = 5,
        domain_whitelist: Optional[List[str]] = None,
        domain_blocklist: Optional[List[str]] = None,
        domain_mode: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Executes multi-source domain-aware live search across queries:
        - 'hr': Targeted HR news (Bing News, HR Dive, WorkLife, Personnel Today, DDG HR).
        - 'medical': NCBI PubMed, Medical Journal Feeds, Europe PMC, Bing Medical, DDG Clinical.
        - 'tech_business': Bing News, Tech/GRC/Enterprise Feeds, clean DDG News.
        """
        results: List[Dict[str, Any]] = []
        seen_urls = set()

        for q in queries:
            if len(results) >= max_results * 2:
                break

            mode = domain_mode or self.detect_domain_mode(q)

            if mode == "hr":
                # 1. Real-time Bing News RSS (Global news web)
                bing_hr = self._search_bing_news(q, max_per_query=max_results)
                for r in bing_hr:
                    if r["url"] not in seen_urls:
                        seen_urls.add(r["url"])
                        results.append(r)

                # 2. Top HR Authority Industry Feeds (HR Dive, WorkLife, Personnel Today, etc.)
                if len(results) < max_results:
                    feeds_hr = self._search_top_hr_feeds(q, max_per_query=max_results)
                    for r in feeds_hr:
                        if r["url"] not in seen_urls:
                            seen_urls.add(r["url"])
                            results.append(r)

                # 3. Targeted DuckDuckGo news as additional fallback
                if len(results) < max_results:
                    targeted_hr = self._search_duckduckgo_targeted_hr(q, max_per_query=max_results)
                    for r in targeted_hr:
                        if r["url"] not in seen_urls:
                            seen_urls.add(r["url"])
                            results.append(r)
            elif mode == "tech_business":
                # 1. Real-time Bing News RSS
                bing_tech = self._search_bing_news(q, max_per_query=max_results)
                for r in bing_tech:
                    if r["url"] not in seen_urls:
                        seen_urls.add(r["url"])
                        results.append(r)

                # 2. Top Enterprise Tech, GRC, Security & Business Feeds
                if len(results) < max_results:
                    feeds_tech = self._search_top_tech_feeds(q, max_per_query=max_results)
                    for r in feeds_tech:
                        if r["url"] not in seen_urls:
                            seen_urls.add(r["url"])
                            results.append(r)

                # 3. Clean DuckDuckGo News Search (no clinical suffix)
                if len(results) < max_results:
                    ddg_tech = self._search_duckduckgo_news(q, max_per_query=max_results, is_hr=False, raw_query=True)
                    for r in ddg_tech:
                        if r["url"] not in seen_urls:
                            seen_urls.add(r["url"])
                            results.append(r)
            else:
                # 1. Live NCBI PubMed Clinical E-Utilities (Top clinical priority)
                pubmed_results = self._search_pubmed_clinical(q, max_per_query=max_results)
                for r in pubmed_results:
                    if r["url"] not in seen_urls:
                        seen_urls.add(r["url"])
                        results.append(r)

                # 2. Live Top Medical Journal Feeds
                if len(results) < max_results:
                    feed_results = self._search_top_journal_feeds(q, max_per_query=max_results)
                    for r in feed_results:
                        if r["url"] not in seen_urls:
                            seen_urls.add(r["url"])
                            results.append(r)

                # 3. Live Europe PMC Peer-Reviewed Articles Search
                if len(results) < max_results:
                    pmc_results = self._search_europe_pmc(q, max_per_query=max_results)
                    for r in pmc_results:
                        if r["url"] not in seen_urls:
                            seen_urls.add(r["url"])
                            results.append(r)

                # 4. Real-time Bing News for Medical / Clinical
                if len(results) < max_results:
                    bing_med = self._search_bing_news(f"{q} clinical OR trial OR medical", max_per_query=max_results)
                    for r in bing_med:
                        if r["url"] not in seen_urls:
                            seen_urls.add(r["url"])
                            results.append(r)

                # 5. Filtered DuckDuckGo News Search
                if len(results) < max_results:
                    ddg_results = self._search_duckduckgo_news(q, max_per_query=max_results, is_hr=False)
                    for r in ddg_results:
                        if r["url"] not in seen_urls:
                            seen_urls.add(r["url"])
                            results.append(r)

        # Apply domain whitelisting and blocklisting
        filtered = self.filter_domains(results, domain_whitelist, domain_blocklist)

        if not filtered and results:
            logger.info("Whitelist filtered all results; retaining top verified results")
            filtered = results

        return filtered[:max_results]

    def _search_pubmed_clinical(self, query: str, max_per_query: int = 4) -> List[Dict[str, Any]]:
        """
        Queries official NCBI PubMed E-Utilities:
        1. ESearch for recent peer-reviewed articles/trials
        2. ESummary for title, journal, pubdate, authors, and DOI
        3. EFetch for authentic full structured abstract text
        """
        items: List[Dict[str, Any]] = []
        try:
            current_year = datetime.datetime.utcnow().year
            prior_year = current_year - 1
            date_filter = f'("{current_year}"[Date - Publication] OR "{prior_year}"[Date - Publication])'
            clean_term = urllib.parse.quote(f"{query} AND {date_filter}")
            
            esearch_url = (
                f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?"
                f"db=pubmed&term={clean_term}&sort=pub_date&retmode=json&retmax={max_per_query}"
            )
            
            req = urllib.request.Request(esearch_url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                
            id_list = data.get("esearchresult", {}).get("idlist", [])
            if not id_list:
                # Fallback search without strict year filter
                fallback_term = urllib.parse.quote(query)
                esearch_url_fallback = (
                    f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?"
                    f"db=pubmed&term={fallback_term}&sort=pub_date&retmode=json&retmax={max_per_query}"
                )
                req_fb = urllib.request.Request(esearch_url_fallback, headers=self.headers)
                with urllib.request.urlopen(req_fb, timeout=10) as resp_fb:
                    data_fb = json.loads(resp_fb.read().decode("utf-8"))
                id_list = data_fb.get("esearchresult", {}).get("idlist", [])

            if not id_list:
                return items

            ids_str = ",".join(id_list)
            
            # Fetch metadata via ESummary
            esum_url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&id={ids_str}&retmode=json"
            req_sum = urllib.request.Request(esum_url, headers=self.headers)
            with urllib.request.urlopen(req_sum, timeout=10) as resp_sum:
                sum_data = json.loads(resp_sum.read().decode("utf-8")).get("result", {})

            # Fetch authentic abstract via EFetch
            abstracts: Dict[str, str] = {}
            try:
                efetch_url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id={ids_str}&retmode=xml"
                req_fetch = urllib.request.Request(efetch_url, headers=self.headers)
                with urllib.request.urlopen(req_fetch, timeout=10) as resp_fetch:
                    xml_root = ET.fromstring(resp_fetch.read())
                    for article in xml_root.findall(".//PubmedArticle"):
                        pmid_el = article.find(".//MedlineCitation/PMID")
                        if pmid_el is not None and pmid_el.text:
                            pmid_val = pmid_el.text.strip()
                            abs_parts = []
                            for el in article.findall(".//Abstract/AbstractText"):
                                label = el.attrib.get("Label", "")
                                text_val = (el.text or "").strip()
                                if text_val:
                                    if label:
                                        abs_parts.append(f"{label}: {text_val}")
                                    else:
                                        abs_parts.append(text_val)
                            if abs_parts:
                                abstracts[pmid_val] = "\n".join(abs_parts)
            except Exception as ef_err:
                logger.warning(f"PubMed EFetch failed for IDs {ids_str}: {ef_err}")

            for pmid in id_list:
                info = sum_data.get(pmid, {})
                raw_title = info.get("title", "").strip().rstrip(".")
                if not raw_title:
                    continue
                    
                journal = info.get("source", "Medical Journal")
                pub_date = info.get("pubdate", str(current_year))
                dois = [art.get("value") for art in info.get("articleids", []) if art.get("idtype") == "doi"]
                doi_str = dois[0] if dois else None
                
                article_url = f"https://doi.org/{doi_str}" if doi_str else f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
                abstract_text = abstracts.get(pmid, "")
                
                snippet = abstract_text if abstract_text else f"Clinical research paper published in {journal} ({pub_date}) examining {query}."

                items.append({
                    "title": raw_title,
                    "url": article_url,
                    "source": journal,
                    "source_domain": "pubmed.ncbi.nlm.nih.gov",
                    "snippet": snippet[:1500],
                    "publish_date": pub_date,
                    "is_peer_reviewed": True,
                    "pmid": pmid
                })

        except Exception as e:
            logger.warning(f"NCBI PubMed E-Utilities search failed for '{query}': {e}")

        return items

    def _search_top_journal_feeds(self, query: str, max_per_query: int = 3) -> List[Dict[str, Any]]:
        """
        Parses live RSS feeds from top peer-reviewed clinical journals:
        - Nature Medicine
        - NPJ Digital Medicine
        - PLOS Medicine
        - BioMed Central Medicine
        """
        items: List[Dict[str, Any]] = []
        feed_sources = [
            ("Nature Medicine", "https://www.nature.com/nm.rss"),
            ("Nature NPJ Digital Medicine", "https://www.nature.com/npjdigitalmed.rss"),
            ("PLOS Medicine", "https://journals.plos.org/plosmedicine/feed/atom"),
            ("BioMed Central Medicine", "https://bmcmedicine.biomedcentral.com/articles/most-recent/rss.xml")
        ]

        query_tokens = [tok.lower() for tok in re.split(r'\W+', query) if len(tok) > 2]

        for source_name, feed_url in feed_sources:
            if len(items) >= max_per_query:
                break
            try:
                resp = requests.get(feed_url, headers=self.headers, timeout=8)
                if resp.status_code != 200:
                    continue

                soup = BeautifulSoup(resp.content, "html.parser")
                entries = soup.find_all("item") or soup.find_all("entry")

                for entry in entries:
                    if len(items) >= max_per_query:
                        break

                    t_tag = entry.find("title")
                    title = t_tag.get_text().strip() if t_tag else ""
                    if not title:
                        continue

                    l_tag = entry.find("link")
                    link = ""
                    if l_tag:
                        link = l_tag.get("href") or l_tag.get_text().strip()
                    if not link.startswith("http"):
                        continue

                    d_tag = entry.find("description") or entry.find("summary") or entry.find("content")
                    desc = d_tag.get_text().strip() if d_tag else ""
                    clean_desc = re.sub(r'<[^>]+>', '', desc).strip()

                    # Check for keyword relevance
                    text_corpus = f"{title} {clean_desc}".lower()
                    if query_tokens and not any(tok in text_corpus for tok in query_tokens):
                        continue

                    domain = urllib.parse.urlparse(link).netloc.lower().replace("www.", "")

                    items.append({
                        "title": title,
                        "url": link,
                        "source": source_name,
                        "source_domain": domain,
                        "snippet": clean_desc[:1000] if clean_desc else f"Clinical investigation published in {source_name}.",
                        "publish_date": datetime.datetime.utcnow().isoformat()
                    })

            except Exception as e:
                logger.debug(f"Feed check failed for {source_name}: {e}")

        return items

    def _search_europe_pmc(self, query: str, max_per_query: int = 4) -> List[Dict[str, Any]]:
        """Queries Europe PMC open scientific REST API for current peer-reviewed research."""
        items: List[Dict[str, Any]] = []
        clean_q = urllib.parse.quote(f"{query} (SRC:MED OR SRC:PMC)")
        url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={clean_q}&format=json&pageSize={max_per_query}"

        try:
            resp = requests.get(url, headers=self.headers, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                results_list = data.get("resultList", {}).get("result", [])

                for item in results_list:
                    title = item.get("title", "").rstrip(".")
                    doi = item.get("doi")
                    pmid = item.get("pmid")
                    journal = item.get("journalTitle", "Medical Journal")
                    pub_year = item.get("pubYear", str(datetime.datetime.utcnow().year))

                    article_url = None
                    if doi:
                        article_url = f"https://doi.org/{doi}"
                    elif pmid:
                        article_url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"

                    if not article_url:
                        continue

                    snippet = item.get("abstractText") or f"Research published in {journal} ({pub_year}) analyzing {query}."
                    snippet = re.sub(r'<[^>]+>', '', snippet)

                    items.append({
                        "title": title,
                        "url": article_url,
                        "source": journal,
                        "source_domain": "europepmc.org",
                        "snippet": snippet[:1000],
                        "publish_date": f"{pub_year}-01-01T00:00:00",
                        "is_peer_reviewed": True
                    })
        except Exception as e:
            logger.warning(f"Europe PMC search failed for '{query}': {e}")

        return items

    def _search_bing_news(self, query: str, max_per_query: int = 4) -> List[Dict[str, Any]]:
        """
        Queries real-time Bing News RSS across global publishers.
        Unquotes target destination URLs from apiclick.aspx redirects.
        """
        items: List[Dict[str, Any]] = []
        clean_q = urllib.parse.quote(query)
        url = f"https://www.bing.com/news/search?q={clean_q}&format=rss"
        req = urllib.request.Request(url, headers=self.headers)
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                root = ET.fromstring(resp.read().decode("utf-8", errors="ignore"))
                for item in root.findall(".//item"):
                    if len(items) >= max_per_query:
                        break
                    title = item.find("title").text.strip() if item.find("title") is not None and item.find("title").text else ""
                    raw_link = item.find("link").text.strip() if item.find("link") is not None and item.find("link").text else ""
                    desc = item.find("description").text.strip() if item.find("description") is not None and item.find("description").text else ""
                    pub_date = item.find("pubDate").text.strip() if item.find("pubDate") is not None and item.find("pubDate").text else ""

                    if not raw_link or not title:
                        continue

                    url_match = re.search(r'url=([^&]+)', raw_link)
                    real_url = urllib.parse.unquote(url_match.group(1)) if url_match else raw_link

                    domain_match = re.search(r'https?://(?:www\.)?([^/]+)', real_url)
                    domain = domain_match.group(1) if domain_match else "news"

                    clean_desc = re.sub(r'<[^>]+>', '', desc).strip()
                    items.append({
                        "title": title,
                        "url": real_url,
                        "source": domain,
                        "source_domain": domain,
                        "snippet": clean_desc[:1000] if clean_desc else f"Current news report on {query}.",
                        "publish_date": pub_date or datetime.datetime.utcnow().isoformat()
                    })
        except Exception as e:
            logger.debug(f"Bing News search failed for '{query}': {e}")
        return items

    def _search_top_hr_feeds(self, query: str, max_per_query: int = 4) -> List[Dict[str, Any]]:
        """
        Monitors top authoritative Human Resources & Workforce publications RSS feeds.
        """
        feeds = [
            ("HR Dive", "https://www.hrdive.com/feeds/news/"),
            ("WorkLife", "https://www.worklife.news/feed/"),
            ("Personnel Today", "https://www.personneltoday.com/feed/"),
            ("HR Daily Advisor", "https://hrdailyadvisor.blr.com/feed/"),
            ("Workplace Insight", "https://workplaceinsight.net/feed/"),
            ("MIT Sloan Management", "https://sloanreview.mit.edu/feed/")
        ]
        items: List[Dict[str, Any]] = []
        seen = set()
        query_tokens = [t.lower() for t in re.split(r'\W+', query) if len(t) > 2]

        for source_name, feed_url in feeds:
            if len(items) >= max_per_query:
                break
            try:
                req = urllib.request.Request(feed_url, headers=self.headers)
                with urllib.request.urlopen(req, timeout=4) as resp:
                    root = ET.fromstring(resp.read())
                    for item in root.findall(".//item"):
                        title = item.find("title").text.strip() if item.find("title") is not None and item.find("title").text else ""
                        link = item.find("link").text.strip() if item.find("link") is not None and item.find("link").text else ""
                        desc = item.find("description").text.strip() if item.find("description") is not None and item.find("description").text else ""

                        if not link or link in seen or not title:
                            continue

                        text_to_check = (title + " " + desc).lower()
                        is_match = any(token in text_to_check for token in query_tokens) or (
                            "ai" in query.lower() and any(k in text_to_check for k in ("ai", "agent", "tech", "digital", "automation", "intelligence"))
                        )

                        if is_match:
                            seen.add(link)
                            clean_desc = re.sub(r'<[^>]+>', '', desc).strip()
                            items.append({
                                "title": title,
                                "url": link,
                                "source": source_name,
                                "source_domain": urllib.parse.urlparse(link).netloc,
                                "snippet": clean_desc[:1000] if clean_desc else f"Industry analysis from {source_name}.",
                                "publish_date": datetime.datetime.utcnow().isoformat()
                            })
                            if len(items) >= max_per_query:
                                break
            except Exception as e:
                logger.debug(f"HR feed {source_name} check failed: {e}")
                continue
        return items

    def _search_top_tech_feeds(self, query: str, max_per_query: int = 4) -> List[Dict[str, Any]]:
        """
        Monitors authoritative enterprise tech, cybersecurity, GRC, and business RSS feeds.
        """
        feeds = [
            ("CIO Dive", "https://www.ciodive.com/feeds/news/"),
            ("Cybersecurity Dive", "https://www.cybersecuritydive.com/feeds/news/"),
            ("Dark Reading", "https://www.darkreading.com/rss.xml"),
            ("BleepingComputer", "https://www.bleepingcomputer.com/feed/"),
            ("TechCrunch", "https://techcrunch.com/feed/"),
            ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab"),
        ]
        items: List[Dict[str, Any]] = []
        seen = set()
        query_tokens = [t.lower() for t in re.split(r'\W+', query) if len(t) > 2]

        for source_name, feed_url in feeds:
            if len(items) >= max_per_query:
                break
            try:
                req = urllib.request.Request(feed_url, headers=self.headers)
                with urllib.request.urlopen(req, timeout=4) as resp:
                    root = ET.fromstring(resp.read())
                    for item in root.findall(".//item"):
                        title = item.find("title").text.strip() if item.find("title") is not None and item.find("title").text else ""
                        link = item.find("link").text.strip() if item.find("link") is not None and item.find("link").text else ""
                        desc = item.find("description").text.strip() if item.find("description") is not None and item.find("description").text else ""

                        if not link or link in seen or not title:
                            continue

                        text_to_check = (title + " " + desc).lower()
                        if any(token in text_to_check for token in query_tokens):
                            seen.add(link)
                            clean_desc = re.sub(r'<[^>]+>', '', desc).strip()
                            items.append({
                                "title": title,
                                "url": link,
                                "source": source_name,
                                "source_domain": urllib.parse.urlparse(link).netloc,
                                "snippet": clean_desc[:1000] if clean_desc else f"Industry analysis from {source_name}.",
                                "publish_date": datetime.datetime.utcnow().isoformat()
                            })
                            if len(items) >= max_per_query:
                                break
            except Exception as e:
                logger.debug(f"Tech feed {source_name} check failed: {e}")
                continue
        return items

    def _search_duckduckgo_targeted_hr(self, query: str, max_per_query: int = 4) -> List[Dict[str, Any]]:
        """Queries DuckDuckGo specifically across top authority HR and workforce news outlets."""
        clean_kw = re.sub(r'[^a-zA-Z0-9\s]', '', query).strip()
        targeted_q = f'"{clean_kw}" site:shrm.org OR site:hrdive.com OR site:hrexecutive.com OR site:worklife.news OR site:personneltoday.com OR site:forbes.com'
        return self._search_duckduckgo_news(targeted_q, max_per_query=max_per_query, is_hr=True, raw_query=True)

    def _search_duckduckgo_news(
        self,
        query: str,
        max_per_query: int = 4,
        is_hr: bool = False,
        raw_query: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Scrapes live breaking news search results from DuckDuckGo HTML endpoint,
        filtering out generic directory, portal, and login pages.
        """
        items: List[Dict[str, Any]] = []
        url = "https://html.duckduckgo.com/html/"
        current_year = datetime.datetime.utcnow().year

        if raw_query:
            search_query_str = f"{query} {current_year}"
        elif is_hr or self._is_hr_workforce_query(query):
            search_query_str = f'"{query}" (HR OR workplace OR "human resources" OR workforce) {current_year}'
        else:
            search_query_str = f'"{query}" clinical trial OR FDA approval OR study {current_year}'

        data = {"q": search_query_str}

        # Directories and non-article paths to strictly exclude
        blocked_paths = [
            "/resources-information/", "/contact", "/about", "/directory",
            "/terms", "/privacy", "/faq", "/login", "/home", "search?",
            "/category/", "/tag/", "/index.html", "/jobs", "/careers"
        ]

        try:
            resp = requests.post(url, data=data, headers=self.headers, timeout=10)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                result_divs = soup.find_all("div", class_="result")

                for div in result_divs:
                    if len(items) >= max_per_query:
                        break

                    title_tag = div.find("a", class_="result__a")
                    snippet_tag = div.find("a", class_="result__snippet")

                    if not title_tag:
                        continue

                    title = title_tag.get_text().strip()
                    raw_href = title_tag.get("href", "")

                    actual_url = raw_href
                    if "uddg=" in raw_href:
                        try:
                            actual_url = urllib.parse.unquote(raw_href.split("uddg=")[1].split("&")[0])
                        except Exception:
                            actual_url = raw_href

                    if not actual_url.startswith("http"):
                        continue

                    parsed = urllib.parse.urlparse(actual_url)
                    domain = parsed.netloc.lower()
                    path = parsed.path.lower()

                    if any(bad in domain for bad in ["duckduckgo.com", "youtube.com", "facebook.com", "twitter.com", "instagram.com"]):
                        continue

                    if any(bad_path in path for bad_path in blocked_paths):
                        continue

                    snippet = snippet_tag.get_text().strip() if snippet_tag else ""
                    if len(snippet) < 30:
                        continue

                    items.append({
                        "title": title,
                        "url": actual_url,
                        "source": domain.replace("www.", ""),
                        "source_domain": domain.replace("www.", ""),
                        "snippet": snippet,
                        "publish_date": datetime.datetime.utcnow().isoformat()
                    })
        except Exception as e:
            logger.warning(f"DuckDuckGo live news search failed for '{query}': {e}")

        return items
