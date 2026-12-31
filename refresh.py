"""Refresh the source-linked archive using only the Python standard library."""
import json
from html.parser import HTMLParser
import os
from contextvars import ContextVar
import re
import sys
import time
import xml.etree.ElementTree as ET
from relevance import operational_relevance, acceptance_decision, count_rejection, publisher_identity, record_monitoring
from field_applicability import field_applicability
import long_island
import regulatory
from source_reviews import load_history, review_state, incident_review, recheck_published_articles
from subcontractor_due_diligence import block_unstaged_subcontractor, collect as collect_subcontractors
from incident_watch import collect as collect_incidents
from dob_notices import collect as collect_dob_notices
from safety_statistics import collect as collect_statistics
from datetime import date, datetime, timedelta, timezone
from html import escape, unescape
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urljoin, urlencode, urlsplit, urlunsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DATA = Path(__file__).parent / "site" / "data.js"
PREFIX = "window.HUB_DATA = "
CPSC_API = "https://www.saferproducts.gov/RestWebServices/Recall"
FR = "https://www.federalregister.gov/api/v1/documents"
OSHA = "https://www.osha.gov/news/newsreleases.xml"
UTILITY_DIVE = "https://www.utilitydive.com/feeds/news/"
DIVE = "https://www.constructiondive.com/feeds/news/"
SAFETY_MAGAZINE = "https://www.safetyandhealthmagazine.com/rss"
DOL_RELEASES = "https://www.dol.gov/rss/releases.xml"
NIOSH_BULLETINS = "https://www.cdc.gov/niosh/bulletin/newest.html"
VI_PUBLIC_WORKS = "https://dpw.vi.gov/feed/"
VI_LABOR = "https://www.vidol.gov/feed/"
WAPA_INDEX = "https://www.viwapa.vi/news-information/press-releases"
DPNR_API = "https://dpnr.vi.gov/wp-json/wp/v2/"
DPNR_FIELDS = "?per_page=40&_fields=date,link,title,excerpt,content"
CPWR_UPDATE = "https://www.cpwr.com/news-and-events/cpwr-updates/"
EHS_CONSTRUCTION = "https://www.ehstoday.com/__rss/website-scheduled-content.xml?" + urlencode({
    "input": '{"sectionAlias":"construction"}',
})
VI_SOURCE = "https://stthomassource.com/feed/"
USVI_OFFICIAL = {
    "Virgin Islands Water and Power Authority", "USVI DPNR · Public notices", "USVI DPNR · Press releases",
    "Virgin Islands Department of Public Works",
}
USVI_LOCAL = "Virgin Islands Source"
SAFETY_TRADE = {"EHS Today · Construction", "Safety+Health"}
USVI_FOCUSED = USVI_OFFICIAL | {USVI_LOCAL}
TOPIC_FILTERED = USVI_FOCUSED | {"CPWR Update", "EHS Today · Construction"}
SAFETY_PRIORITY = re.compile(
    r"excavat|trench|utility strikes?|electri(?:cal|cution)|power lines?|fleet|work[- ]zones?|"
    r"heavy equipment|lift(?:ing|s)|rigging|cranes?|falls?\b|fall protection|heat (?:stress|illness|standard|exposure)|"
    r"struck[- ]by|caught[- /]in|jobsite safety|construction safety|safety for construction", re.I)
USVI_TOPICS = (
    (4, r"(?:road|lane|street) closures?|traffic advisories|traffic advisory|roadwork|detours?|road repairs?"),
    (2, r"(?:power|water|rolling|rotating|rotational) outages?|reduced outages|generation (?:restoration|capacity|initiatives|challenges)|"
        r"power supply|undergrounding|water mains?|electrical grid|drinking.water|clean.water|water service interruption"),
    (7, r"flood(?:ing|waters?)|storm damage|storm impacts?|storm surge|zoning map|building permits?|construction permits?|"
        r"coastal zone management|\bCZM (?:committee|permit)|environmental (?:impact|notice|permit)|"
        r"(?:port|dock|terminal|harbor|ferry).{0,35}(?:closure|disruption|renovat|repair)|"
        r"(?:renovat|repair).{0,35}(?:docks?|piers?)|boat ramps?|construction (?:halted|suspended)|material deliver(?:y|ies)|infrastructure (?:project|improvement|work)|infrastructure law"),
)
WCB_INDEX = "https://www.wcb.ny.gov/content/main/SubjectNos/subjectNos.jsp"
DOB_INDEX = "https://www.nyc.gov/site/buildings/dob/weather-advisories.page"
NYSDOT_INDEX = "https://dot.ny.gov/news"
DOB_ENFORCEMENT = "https://www.nyc.gov/site/buildings/dob/press-releases.page"
NYC_DOT = "https://www.nyc.gov/html/dot/html/about/pr_main.shtml"
NYSDOL_APPRENTICESHIP = "https://dol.ny.gov/apprenticeship/apprenticeship-announcements"
USVI_GOVERNOR = "https://www.vi.gov/feed/"
TRAVELERS = "https://www.travelers.com/resources/business-industries/construction"
AXA_XL = "https://axaxl.com/fast-fast-forward"
NYBC_REPORTS = "https://buildingcongress.com/wp-json/wp/v2/report?per_page=12&_fields=date,link,title"
LABOR_CATEGORY = "Union & Labor Intelligence"
FHWA_FEED = "https://highways.dot.gov/taxonomy/term/206/feed"
COMPETITIVE_FEEDS = {
    "Engineering News-Record": ("https://www.enr.com/rss/articles", "Industry Journalism"),
    "AGC Construction Risk Insights": ("https://news.agc.org/feed/", "Labor & Industry Stakeholder"),
    "RegScan": ("https://www.regscan.com/feed/", "Commercial research"),
}
PROFILE = Path(__file__).with_name("operational-profile.json")
SOURCE_DIRECTORY = Path(__file__).with_name("sources.json")
CURATED_ARTICLES = Path(__file__).with_name("curated-articles.json")
REGIONS = {
    "STT": "St. Thomas", "STX": "St. Croix", "STJ": "St. John", "VIT": "Territory-wide", "US": "Federal United States",
    "LI": "Long Island", "NASSAU": "Nassau County", "SUFFOLK": "Suffolk County", "NYC": "New York City", "NY": "New York",
    "NJ": "New Jersey", "CT": "Connecticut", "VI": "U.S. Virgin Islands",
    "FL": "Florida", "PA": "Pennsylvania",
    "MA": "Massachusetts", "OH": "Ohio",
    "GA": "Georgia", "ME": "Maine",
}
INSURANCE_JOURNAL = "https://www.insurancejournal.com/rss/news/"
INSURANCE_FEEDS = {
    "Insurance Journal": INSURANCE_JOURNAL,
    "Business Insurance · Construction": "https://www.businessinsurance.com/topic/construction/feed/",
    "Commercial Risk · Construction": "https://www.commercialriskonline.com/construction-risk-manager-cat/feed/",
}
WORK_ZONE_ENFORCEMENT = re.compile(
    r"\bAWZSE\b|1180[-–‑]e\b|"
    r"(?:work[- ]?zone|highway construction|highway worker|NYSDOT|MTA bridges? and tunnels?).{0,85}"
    r"(?:speed camer|photo enforc|speed enforc|speeding penalt|registered.owner liabilit)|"
    r"(?:speed camer|automated traffic enforc|photo enforc).{0,85}(?:work[- ]?zone|highway work)",
    re.I,
)
LEGAL_PROCEEDING = r"\b(?:negligence|lawsuit|wrongful.death|court|indemnity|litigation|sues?|suing|sued)\b"
CONSTRUCTION_TOPIC = r"\b(?:construction|contractors?|subcontractors?|builders?|excavation|roadwork|infrastructure|jobsite|data cent(?:er|re)s?|project delivery|new.home warranty)\b"
INSURANCE_TOPIC = r"\b(?:insurance|insurers?|insured|underwriting|casualty|workers.? compensation|surety|liability|claims?|builder.?s risk|risk transfer|wrap.up|OCIP|CCIP|coverage|warranty|indemnity|defects?)\b"
OSHA_ALIASES = {
    "/news/newsreleases/chicago/20261022": "/news/newsreleases/chicago/20261021",
    "/news/newsreleases/new-york-city/20261016": "/news/newsreleases/new-york-city/20261013",
}
CATEGORIES = [
    "OSHA regulations and enforcement", "Construction safety",
    "Utility infrastructure and excavation", "Electrical safety",
    "Fleet safety and DOT regulations", "Insurance and workers' compensation",
    "Construction litigation and contractor liability", "New York and USVI regulatory developments",
    "Emerging technology and safety equipment", "Industry research and best practices",
]
PATTERNS = {
    3: r"electrical|arc flash|power generation|power line|electric shock",
    2: r"excavat|trench|pipeline|underground utilit|utility strike|damage prevention",
    4: r"commercial motor vehicle|truck driver|hours.of.service|fleet safety|motor carrier|cdl",
    5: r"workers. compensation|insurance|surety",
    6: r"liability|litigation|lawsuit|negligence",
    7: r"new york|virgin islands|nyc dob|fdny",
    8: r"wearable|robotic|sensor|protective equipment|ppe",
    9: r"research|best practices|study|survey",
    1: r"fall protection|scaffold|silica|heat illness|jobsite safety|crane|asbestos|hard hat|construction safety",
}
IMPACTS = [
    "Safety and compliance teams can use the source to check which tasks and employers are in scope.",
    "Site supervisors can compare the issue with their pre-task planning and field inspections.",
    "Civil and utility teams can compare the issue with excavation plans, utility coordination and field inspections.",
    "Electrical contractors can check whether the publication affects their energized-work procedures, protective equipment or recordkeeping.",
    "Fleet managers can check applicability to their vehicles, drivers and operating records.",
    "Risk teams can review potential implications for coverage, claims and subcontractor requirements.",
    "Contractors can review the publication for implications for contract terms and risk allocation.",
    "Teams working in New York or the USVI can check jurisdiction and project applicability with the issuer.",
    "Safety and procurement teams can assess the equipment or method against site hazards and applicable requirements.",
    "Safety leads can assess whether the evidence applies to their crews and work methods.",
]
AGENCIES = {
    "occupational-safety-and-health-administration": ("OSHA", "construction"),
    "federal-motor-carrier-safety-administration": ("FMCSA", "commercial motor vehicle"),
    "pipeline-and-hazardous-materials-safety-administration": ("PHMSA", "damage prevention"),
    "transportation-department": ("U.S. Department of Transportation", "work zone safety"),
    "environmental-protection-agency": ("EPA", "construction stormwater"),
    "coast-guard": ("U.S. Coast Guard", "marine construction"),
}
KINDS = {"Rule": "Final rule", "Proposed Rule": "Proposed rule", "Notice": "Regulatory notice"}

def download(url, accept=None, *, timeout=20, retry_delays=(2,)):
    request = Request(url, headers={"User-Agent": "ConstructionRiskHub/1.0 source monitor"})
    if accept:
        request.add_header("Accept", accept)
    for attempt in range(len(retry_delays) + 1):
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.read(8_000_000)
        except (URLError, TimeoutError) as error:
            if attempt == len(retry_delays) or (isinstance(error, HTTPError) and error.code not in {429, 500, 502, 503, 504}):
                raise
            delay = retry_delays[attempt]
            print(f"Retrying {url} in {delay}s after {error}", file=sys.stderr)
            time.sleep(delay)

# Exact matching current official publications for retired public links.
PUBLISHER_URL_REPAIRS = {
    "https://www.dot.ny.gov/news/press-releases/2026/2026-07-202":
        "https://dot.ny.gov/news/state-department-transportation-announces-major-enhancement-highway-safety-expansion-automated",
    "https://www.dot.ny.gov/news/press-releases/2026/2026-09-04":
        "https://www.governor.ny.gov/news/governor-hochul-suspends-construction-related-lane-closures-labor-day-weekend-1",
    "https://www.viwapa.vi/news-information/press-releases/press-release-details/2026/12/16/wapa-confirms-resolution-of-frederiksted-drinking-water-quality-concern":
        "https://www.viwapa.vi/docs/default-source/press-releases/2026/press-release-%2812.16.26%29-wapa-confirms-resolution-of-frederiksted-drinking-water-quality-concern.pdf",
}

def canonical(url):
    parts = urlsplit(PUBLISHER_URL_REPAIRS.get(url, url))
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("Expected an HTTPS source link")
    path = parts.path.replace("/index.php/", "/").rstrip("/")
    if parts.hostname == "www.osha.gov":
        path = OSHA_ALIASES.get(path, path)
    return urlunsplit(("https", parts.netloc.lower(), path, "", ""))


def publisher_url(url):
    url = PUBLISHER_URL_REPAIRS.get(url.strip(), url.strip())
    parts = urlsplit(url)
    if parts.hostname == "www.osha.gov" and parts.path.replace("/index.php/", "/").rstrip("/") in OSHA_ALIASES:
        return canonical(url)
    return url.strip()

def repair_archived_links(article):
    original = article["url"]
    if original in PUBLISHER_URL_REPAIRS:
        article["url"] = publisher_url(original)
        article["previousPublisherUrl"] = original
        if original == "https://www.dot.ny.gov/news/press-releases/2026/2026-09-04":
            article["title"] = "Governor Hochul Suspends Construction-Related Lane Closures for Labor Day Weekend"
    if article.get("relatedSources"):
        article["relatedSources"] = [[label, publisher_url(url)] for label, url in article["relatedSources"]]
    if article.get("alternateUrls"):
        article["alternateUrls"] = list(dict.fromkeys(publisher_url(url) for url in article["alternateUrls"]))


def category_for(text, default=0):
    return next((key for key, pattern in PATTERNS.items() if re.search(pattern, text, re.I)), default)

def record(title, url, published, source, kind, category, summary, **fields):
    date.fromisoformat(published)
    return dict(title=title, url=publisher_url(url), date=published, source=source, kind=kind,
                category=CATEGORIES[category], summary=summary, impact=IMPACTS[category], **fields)

# Keep each adapter's normal history window and extend it across source outages.
SOURCE_WATERMARK = ContextVar("source_watermark", default=None)


def source_start(days):
    baseline = date.today() - timedelta(days=days)
    last_success = SOURCE_WATERMARK.get()
    if not last_success:
        return baseline
    overlap = datetime.fromisoformat(last_success).astimezone(ZoneInfo("America/New_York")).date()
    return min(baseline, overlap - timedelta(days=1))


def utc_stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def federal_register_pages(params):
    page = 1
    while True:
        url = FR + ".json?" + urlencode([*params, ("page", page)])
        payload = json.loads(download(url))
        if not isinstance(payload.get("results"), list):
            raise ValueError("Unexpected Federal Register result")
        yield from payload["results"]
        if page >= payload.get("total_pages", 0):
            return
        page += 1


def register(slug, agency, term, excavation=False):
    fields = ["title", "publication_date", "html_url", "type", "document_number",
              "effective_on", "comments_close_on", "cfr_references"]
    params = [("conditions[agencies][]", slug), ("conditions[term]", term),
              ("conditions[publication_date][gte]", source_start(365 if excavation else 90).isoformat()),
              ("order", "newest"), ("per_page", "100")]
    params.extend(("fields[]", field) for field in fields)
    items = federal_register_pages(params)
    for item in items:
        title = item["title"]
        kind = KINDS.get(item["type"])
        category = category_for(title, 4 if agency == "FMCSA" else 0)
        if agency in {"EPA", "U.S. Coast Guard"}:
            terms = (r"construction|stormwater|storm water" if agency == "EPA" else
                     r"construction|dredg|bridge|barge|waterfront|work zone")
            if not re.search(terms,title,re.I):
                continue
            if category == 0:
                category = 9 if agency == "EPA" else 2
        if agency == "FMCSA" and not re.search(PATTERNS[4], title, re.I):
            continue
        if agency == "FMCSA" and re.search(r"exemption|waiver", title, re.I) and not re.search(r"construction|concrete|asphalt|roadwork", title, re.I):
            continue
        if excavation:
            if not re.search(r"advisory bulletin.*(?:excavation damage|damage prevention|safe digging)", title, re.I):
                continue
            category = 2
        if not kind or (category == 0 and not re.search(r"construction|contractor|work zone", title, re.I)):
            continue
        standard = "; ".join(f'{ref["title"]} CFR {ref["part"]}' for ref in (item.get("cfr_references") or []))
        action = "seeks public input on" if kind == "Proposed rule" else "published a " + kind.lower() + " concerning"
        topic = title.removeprefix("Agency Information Collection Activities; ").rstrip(".").strip()
        summary = f"{agency} {action} {topic}."
        if item.get("comments_close_on"):
            summary += " The publication lists a public comment deadline."
        yield record(title, item["html_url"], item["publication_date"], agency, kind, category, summary,
                     standard=standard, effective=item.get("effective_on"), comment=item.get("comments_close_on"),
                     **({"traffic": "Fleet regulation"} if agency == "FMCSA" else {}),
                     **({"desk": "environment", "regions": ["US"]} if agency == "EPA" else
                        {"desk": "marine", "regions": ["US"]} if agency == "U.S. Coast Guard" else {"regions": ["US"]}),
                     document=item["document_number"])

def regions_for(title, description="", source=""):
    context = title + " " + description
    codes = []
    usvi_source = source in USVI_FOCUSED
    for code, island in (("STT", "Thomas"), ("STX", "Croix"), ("STJ", "John")):
        if code == "STJ" and not (usvi_source or re.search(r"Virgin Islands|St\.\s*(?:Thomas|Croix)", context, re.I)):
            continue
        if re.search(r"\b(?:St\.\s*|St\s+|Saint\s+)" + island + r"\b", context, re.I):
            codes.extend([code, "VI"])
    if usvi_source:
        codes.append("VI")
        if re.search(r"\b(?:territory[- ]wide|across the territory|all three islands)\b", title, re.I):
            codes.append("VIT")
    if source in ("Virgin Islands Department of Labor", "Virgin Islands Department of Public Works", "Government of the U.S. Virgin Islands"):
        codes.append("VI")
    if re.search(r"\b(?:Long Island|Nassau County|Suffolk County, N\.?Y\.?)\b", title + " " + description, re.I):
        codes.extend(["LI", "NY"])
    if re.search(r"\b(?:New York City|NYC|Brooklyn|the Bronx|Manhattan|Staten Island)\b", title + " " + description, re.I):
        codes.extend(["NYC", "NY"])
    for code, name in REGIONS.items():
        name = name.removeprefix("U.S. ")
        if code in {"STJ", "VIT"}:
            continue
        if code == "SUFFOLK" and re.search(r"\bSuffolk County,? (?:Massachusetts|MA)\b", title, re.I):
            continue
        if (re.search(r"\b" + name + r"\b", title, re.I)
                or re.match(r"^[^–—\n]{1,60},\s*" + code + r"\s*[–—-]", description.strip())):
            codes.append(code)
    if set(codes).intersection({"NASSAU", "SUFFOLK"}):
        codes.extend(["LI", "NY"])
    return list(dict.fromkeys(codes))


def competitive_fields(title, context, work_zone):
    for pattern, category, desk in (
        (r"work[- ]zone|motor carrier|commercial (?:auto|vehicl)|fleet", 4, ""),
        (r"stormwater|environmental permit|Section 106|critical habitat", 7, "environment"),
        (r"marine construction|barge|dredg|waterfront", 1, "marine"),
        (r"job openings|construction employment|construction spending|permitting reform|subcontractor prequalification", 9, "market"),
        (r"helmet|fall protection|construction sites?|collapse|construction safety", 1, ""),
        (r"construction.*(?:contract|risk)|contractor liability", 6, ""),
    ):
        if re.search(pattern, title, re.I):
            return category, desk
    return (4 if work_zone else category_for(context, 9)), ""


def clean_text(value):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())


def usvi_item(title, url, published, source, context=""):
    category = next((code for code, pattern in USVI_TOPICS if re.search(pattern, title, re.I)), None)
    if category is None:
        return None
    regions = regions_for(title, context, source)
    scope = ", ".join(REGIONS[code] for code in regions)
    official = source in USVI_OFFICIAL
    kind = "Official notice" if official else "Local reporting"
    action = {4: "road restrictions or work", 2: "utility service or infrastructure",
              7: "a regional infrastructure, permitting or environmental development"}[category]
    summary = f"{source} {'issued a notice' if official else 'reported'} about {action}. See the original for the affected locations and details."
    return record(title, url, published, source, kind, category, summary, regions=regions, jurisdiction=scope,
                  **({"traffic": "Travel advisory"} if category == 4 else {}))


def wapa_releases(url):
    page = download(url).decode("utf-8", errors="replace")
    rows = re.findall(r'<a\b[^>]*href="([^"]*/press-release-details/(\d{4})/(\d{2})/(\d{2})/[^"]+)"[^>]*>(.*?)</a>', page, re.S)
    if not rows:
        raise ValueError("WAPA newsroom did not contain dated releases")
    for path, year, month, day, title in rows:
        published = f"{year}-{month}-{day}"
        if source_start(90) <= date.fromisoformat(published) <= date.today():
            article = usvi_item(clean_text(title), urljoin(url, unescape(path)), published, "Virgin Islands Water and Power Authority")
            if article:
                yield article


def dpnr_releases(url, source):
    rows = json.loads(download(url, accept="application/json"))
    if not isinstance(rows, list):
        raise ValueError("DPNR API did not return a list")
    for item in rows:
        published = date.fromisoformat(item["date"][:10])
        if source_start(90) <= published <= date.today():
            article = usvi_item(clean_text(item["title"]["rendered"]), item["link"], published.isoformat(), source)
            if article:
                yield article


def cpwr_issues(url):
    page = download(url).decode("utf-8", errors="replace")
    editions = re.findall(r'<h4 class="heading-text">(\d{4})</h4>(.*?)(?=<h4 class="heading-text">|$)', page, re.S)
    if not editions:
        raise ValueError("CPWR archive did not contain issue years")
    for year, listings in editions:
        for path, label in re.findall(r'<a href="(/update_newsletter/[^"]+)"[^>]*>(.*?)</a>', listings, re.S):
            title = clean_text(label)
            month, separator, subject = title.partition(":")
            if not separator or not SAFETY_PRIORITY.search(subject):
                continue
            try:
                published = datetime.strptime(f"{year} {month}", "%Y %B").date()
            except ValueError:
                continue
            if source_start(180) <= published <= date.today():
                yield record(subject.strip(), urljoin(url, path), published.isoformat(), "CPWR Update",
                             "Research update", 1, "CPWR shares construction safety research and prevention resources on this topic.",
                             datePrecision="month", safetyTrend=True)


def rss(url, source, stats=None):
    channel = ET.fromstring(download(url)).find("channel")
    if channel is None:
        raise ValueError("RSS response did not contain a channel")
    for item in channel.findall("item"):
        if stats is not None:
            stats["discovered"] += 1
        title = item.findtext("title", "").strip()
        description = unescape(re.sub(r"<[^>]*>", " ", item.findtext("description", "")))
        url = item.findtext("link", "").strip()
        context = title + " " + description
        if source == USVI_LOCAL:
            # Prefer reported stories to event promotions, contributed releases and announcements.
            author = item.findtext("{http://purl.org/dc/elements/1.1/}creator", "").strip()
            if not author or re.search(r"press release|^(?:VI|Virgin Islands) Source$|authority|department", author, re.I):
                continue
            try:
                published = parsedate_to_datetime(item.findtext("pubDate", "")).date()
                canonical(url)
            except (ValueError, TypeError):
                continue
            if source_start(90) <= published <= date.today():
                lead = re.split(r"(?<!St)(?<!U.S)\.\s+(?=[A-Z])", clean_text(description), maxsplit=1)[0]
                article = usvi_item(title, url.split("?", 1)[0], published.isoformat(), source, lead)
                if article:
                    article["author"] = author
                    yield article
            continue
        work_zone = bool(WORK_ZONE_ENFORCEMENT.search(context))
        if source == "U.S. Department of Labor · OSHA":
            if "/releases/osha/" not in url.lower():
                continue
            if url.startswith("http://www.dol.gov/"):
                url = "https://" + url.removeprefix("http://")
        is_osha = source in ("OSHA", "U.S. Department of Labor · OSHA")
        if is_osha and not work_zone and not re.search(r"construction|contractor|excavat|trench|roofing|scaffold", title, re.I):
            continue
        category = category_for(title, 0 if is_osha else -1)
        if source == "LaborPress":
            if not re.search(CONSTRUCTION_TOPIC + r"|\b(?:building trades|apprenticeship|labor broker|prevailing wage)\b", context, re.I):
                continue
            if not re.search(r"labor|union|wage|safety|fraud|training|apprentice|contract|worker", context, re.I):
                continue
            category = category_for(context, 9)
        if source == "Virgin Islands Department of Public Works":
            if not re.search(r"\b(?:lane closures?|road closures?|detours?|traffic advisories|traffic advisory)\b", title, re.I):
                continue
            category = 4
        if source == "Government of the U.S. Virgin Islands":
            if urlsplit(url).hostname not in {"vi.gov", "www.vi.gov"} or not re.search(r"funding for WAPA infrastructure|utility (?:construction|repair)|"
                             r"(?:road|lane) closures?.*(?:construction|repair)|construction permit", title, re.I):
                continue
            category = 2 if re.search(r"utility|WAPA", title, re.I) else 7
        if source == "Federal Highway Administration":
            if not work_zone and not re.search(r"work.zone|roadway safety|commercial vehicle|road construction|highway safety", title, re.I):
                continue
            category = 4
        if source in SAFETY_TRADE:
            if not (work_zone or SAFETY_PRIORITY.search(context) or re.search(r"walkaround|workplace inspection|osha (?:standard|guidance|rule)|hazard communication|respiratory protection|confined space|fire watch", context, re.I)):
                continue
            category = category_for(title, 1)
        if source == "Virgin Islands Department of Labor":
            if not re.search(r"workers. compensation|occupational safety|VIDOSH|workplace safety|construction", title, re.I):
                continue
            category = 5 if re.search(r"workers. compensation", title, re.I) else 7
        if source in INSURANCE_FEEDS:
            topic_text = title + " " + re.sub(r"<[^>]*>", " ", item.findtext("description", ""))
            if not work_zone and not (re.search(CONSTRUCTION_TOPIC, topic_text, re.I) and
                    (re.search(INSURANCE_TOPIC, topic_text, re.I) or re.search(LEGAL_PROCEEDING, title, re.I) or
                     (source == "Commercial Risk · Construction" and re.search(r"\b(?:climate exposures|data cent(?:er|re) facility)\b", title, re.I)))):
                continue
            if re.search(r"^the BI top 10|\b(?:hires|promotes|appoints|taps|names)\b", title, re.I):
                continue
            category = 6 if re.search(LEGAL_PROCEEDING, title, re.I) else 5
        if source == "Construction Dive":
            if re.search(CONSTRUCTION_TOPIC, context, re.I) and re.search(LEGAL_PROCEEDING, title, re.I):
                category = 6
            elif category == -1 and re.search(CONSTRUCTION_TOPIC, context, re.I):
                category = category_for(context, -1)
        if source == "Utility Dive":
            if not work_zone and not re.search(
                    r"utility strike|underground damage|excavat|trench|811\b|electrical contact|"
                    r"transmission (?:line|construction)|grid construction|worker safety|substation construction",
                    context, re.I):
                continue
            category = category_for(context, 2)
        desk = ""
        if source in COMPETITIVE_FEEDS:
            category, desk = competitive_fields(title,context,work_zone)
        if work_zone:
            category = 4
        if category == -1:
            continue
        if is_osha:
            if re.search(r"\bcites?\b|violations|penalt|settlement|fines", title, re.I):
                kind = "Enforcement action"
            elif re.search(r"guidance|urges|reminds|safety practices", title, re.I):
                kind = "Guidance"
            else:
                kind = "Agency news"
        else:
            kind = "Industry news"
        if source in SAFETY_TRADE or source == "LaborPress":
            kind = "Trade coverage"
        if not is_osha and category == 6:
            kind = "Litigation reporting"
        if source in {"Virgin Islands Department of Labor", "Government of the U.S. Virgin Islands"}:
            kind = "Agency news"
        topic = CATEGORIES[category].lower()
        if kind == "Enforcement action":
            summary = f"OSHA published an enforcement release involving {topic}. The release describes the agency’s findings and any proposed penalties."
        elif kind == "Guidance":
            summary = f"OSHA published safety guidance related to {topic}."
        else:
            summary = f"{source} reported a development related to {topic}. The original publication provides the details."
        try:
            published = parsedate_to_datetime(item.findtext("pubDate", "")).date().isoformat()
            if (source in INSURANCE_FEEDS or source in COMPETITIVE_FEEDS or source in {"Federal Highway Administration", "Utility Dive", "Government of the U.S. Virgin Islands"}) and date.fromisoformat(published) < source_start(90):
                continue
            if source == "EHS Today · Construction" and not source_start(365) <= date.fromisoformat(published) <= date.today():
                continue
            canonical(url)
        except (ValueError, TypeError):
            continue
        regions = regions_for(title, description, source)
        jurisdiction = ", ".join(REGIONS[code] for code in regions)
        if not jurisdiction:
            jurisdiction = "U.S. federal" if is_osha else "See original reporting"
        traffic = {"traffic": "Travel advisory"} if source == "Federal Highway Administration" else {}
        if work_zone:
            traffic.update(traffic="Work-zone enforcement", regulatoryWatch=True,
                           extraCategories=[CATEGORIES[1]])
        if source == "Virgin Islands Department of Public Works":
            kind = "Agency notice"
            summary = "Public Works issued a traffic notice. See the original for locations, timing and current restrictions."
            traffic["traffic"] = "Construction delays" if re.search(r"construction|paving|roadwork|repair|lane closure", title + " " + description, re.I) else "Travel advisory"
        investigation = kind == "Enforcement action" and re.search(
            r"investigat|cave.in|collapse|fatal|electrocut", title + " " + description, re.I)
        if investigation:
            traffic["caseStudy"] = True
        if source in COMPETITIVE_FEEDS:
            if not title or re.search(r"^sponsored|\b(?:webinar|register now|appoints|people on the move|course lineup|get them recognized)\b", title, re.I):
                continue
            traffic.update(desk=desk)
            if re.search(r"interpretation.*helmet", title, re.I) and source.startswith("AGC"):
                kind = "Industry analysis"
                category = 0
                summary = "AGC discussed how employers should evaluate workplace head hazards when choosing Type II helmets."
                traffic.update(
                    regulatoryWatch=True, standard="29 CFR 1910.132",
                    relatedSources=[["OSHA’s original interpretation", "https://www.osha.gov/laws-regs/standardinterpretations/2026-08-17"]])
            elif re.search(r"^Workplace injuries and illnesses fall", title, re.I):
                category = 1
                summary = "AGC reported that the latest Bureau of Labor Statistics release showed a third straight annual decline in workplace injuries and illnesses."
            elif re.search(r"subcontractor prequalification", title, re.I):
                category = 5
                summary = "ENR examined objections to fees charged for platforms that contractors use to prequalify subcontractors."
            elif re.search(r"permitting reform", title, re.I):
                summary = f"{source} reported that the U.S. House passed an infrastructure permitting reform bill. Check the legislative record for subsequent action."
                traffic.update(regulatoryWatch=True)
            elif re.search(r"qualified and certified.*crane", title, re.I):
                category = 1
                summary = "ENR examined how crane operator qualifications and certification relate to contractor responsibilities."
            elif desk == "market" and re.search(r"job openings|employment", title, re.I):
                summary = f"{source} reported on recently released U.S. construction labor data."
            elif re.search(r"Brooklyn.*collapse", title, re.I):
                summary = ("ENR reported safety violations at additional New York City sites following the Brooklyn collapse."
                           if "violations" in title.lower() else
                           "ENR reported on investigators’ examination of what had been built at the excavation site. The investigation is ongoing.")
                traffic.update(caseStudy=True, status="Investigation reporting")
        article = record(title, url, published, source, kind, category, summary, **traffic,
                         jurisdiction=jurisdiction, regions=regions)
        if source == "LaborPress":
            article["extraCategories"] = list(dict.fromkeys([*article.get("extraCategories", []), LABOR_CATEGORY]))
        article["_context"] = description
        yield article

def publisher_feed(page_url, source, stats=None):
    class FeedLinks(HTMLParser):
        def __init__(self):
            super().__init__()
            self.urls = []
        def handle_starttag(self, tag, attrs):
            values = dict(attrs)
            if (tag == "link" and "alternate" in values.get("rel", "").split()
                    and values.get("type") == "application/rss+xml" and values.get("href")):
                self.urls.append(urljoin(page_url, values["href"]))
    parser = FeedLinks()
    parser.feed(download(page_url).decode(errors="replace"))
    host = urlsplit(page_url).netloc
    urls = [url for url in parser.urls if urlsplit(url).scheme == "https" and urlsplit(url).netloc == host]
    if not urls:
        raise ValueError("Publisher did not advertise a same-host RSS feed")
    # Prefer the specific category's feed over the general feed if advertised.
    endpoint = next((url for url in urls if urlsplit(url).path.startswith(urlsplit(page_url).path)), urls[0])
    yield from rss(endpoint, source, stats=stats)


def inaccessible_html(body):
    """An HTML 200 can still represent a publisher security or error screen.
    Match visible page headings, not incidental CAPTCHA scripts in real articles.
    """
    text = body.decode("utf-8", errors="replace")
    headings = re.findall(r"<(?:title|h1)\b[^>]*>(.*?)</(?:title|h1)>", text, re.I | re.S)
    for heading in headings:
        label = unescape(re.sub(r"<[^>]+>", "", heading)).strip()
        if re.search(r"^(?:just a moment\b|attention required\b|access denied\b|request blocked\b|vercel security checkpoint\b|security check(?:point)?\b|verify (?:that )?you are human\b|checking your browser\b|404\b|page not found\b|file or directory not found\b|error: the request could not be satisfied\b)", label, re.I):
            return True
    return False


def original_article(url):
    request = Request(url, headers={"User-Agent": "ConstructionRiskHub/1.0 link verification", "Accept": "text/html,application/pdf;q=0.9,*/*;q=0.1"})
    with urlopen(request, timeout=15) as response:
        final = response.geturl()
        allowed = {"text/html", "application/pdf", "application/xhtml+xml"}
        if urlsplit(url).hostname == "api.weather.gov" and urlsplit(url).path.startswith("/alerts/urn:"):
            allowed.update({"application/geo+json", "application/ld+json", "application/json"})
        if response.headers.get_content_type() not in allowed:
            raise ValueError(f"Unexpected article content type: {url}")
        if urlsplit(url).path.lower().endswith(".pdf"):
            if response.read(5) != b"%PDF-":
                raise ValueError(f"Expected a PDF report: {url}")
        elif response.headers.get_content_type() in {"text/html", "application/xhtml+xml"}:
            if inaccessible_html(response.read(64_000)):
                raise ValueError(f"Publisher returned a verification or error page: {url}")
    canonical(final)
    incoming = urlsplit(url)
    resolved = urlsplit(final)
    if (resolved.hostname or "").removeprefix("www.") != (incoming.hostname or "").removeprefix("www."):
        raise ValueError(f"Article redirected outside its publisher: {url}")
    if resolved.path.rstrip("/") != incoming.path.rstrip("/"):
        raise ValueError(f"Article redirected to a different path: {url}")
    return final


def local_notices(url, source):
    page = download(url, accept="text/html").decode("utf-8", errors="replace")
    if source == "New York State Department of Transportation":
        pattern = (r'class="field_wc_seo_title"><a href="(/news/[^"]+)"[^>]*>(.*?)</a></div>\s*'
                   r'<div class="field_wc_publish_date"><b>([^<]+)</b>')
        rows = [(day, path, title) for path, title, day in re.findall(pattern, page, re.S)]
    elif source == "NYC Department of Buildings":
        pattern = r'<li>\s*<strong>([A-Za-z]+ \d{1,2}, \d{4})\s*-</strong>\s*<a href="(/site/buildings/dob/pr-weather-advisory-[^"]+)">([^<]+)</a>'
        rows = re.findall(pattern, page)
    else:
        pattern = r'<a href="(/content/main/SubjectNos/sn[^"]+\.jsp)">[^<]+</a>\s*\(([A-Za-z]+ \d{1,2}, \d{4})\)<br\s*/?>\s*(.*?)</li>'
        rows = [(day, path, headline) for path, day, headline in re.findall(pattern, page, re.S)]
    if not rows:
        raise ValueError("Official index did not contain dated notices")
    for day, path, headline in rows:
        published = datetime.strptime(day, "%B %d, %Y").date()
        if not source_start(90) <= published <= date.today():
            continue
        title = unescape(re.sub(r"<[^>]+>", "", headline)).strip()
        if not title:
            continue
        fields = {}
        if source == "New York State Department of Transportation":
            if WORK_ZONE_ENFORCEMENT.search(title):
                fields.update(traffic="Work-zone enforcement", regulatoryWatch=True, extraCategories=[CATEGORIES[1]])
            elif re.search(r"lane clos|road clos|detour|travel advis|reopening of (?:state )?route", title, re.I):
                fields.update(traffic="Travel advisory", _context="highway work and roadway traffic restrictions")
            else:
                continue
            category, kind, priority = 4, "Agency notice", "Moderate"
            summary = "NYSDOT published this notice. See the original for affected locations, timing and operating instructions."
            regions = regions_for(title)
            counties, places = long_island.locations(title)
            if counties:
                regions.extend(["LI", *counties])
                fields["localPlaces"] = places
            if "NY" not in regions:
                regions.append("NY")
        elif source == "NYC Department of Buildings":
            if not re.search(r"contractor|construction|crane", title, re.I):
                continue
            category, kind = 1, "Agency guidance"
            summary = "NYC Buildings issued this weather advisory for construction sites. Review the original notice for the conditions and precautions it describes."
            priority = "Moderate"
            regions = ["NYC", "NY"]
        else:
            if not re.search(r"construction|assessment rate|workers.? compensation insurance|third.party recovery", title, re.I):
                continue
            category, kind = 5, "Official bulletin"
            if "construction employees" in title.lower():
                summary = "The Board announced adopted amendments to New York paid family leave regulations for construction employees."
            elif "assessment rate" in title.lower():
                summary = "The Board announced its statewide workers’ compensation assessment rate for the year specified in the bulletin."
            else:
                summary = "The Board issued this bulletin on a workers’ compensation compliance topic. See the original for scope and applicability."
            priority = "High" if "construction employees" in title.lower() else "Moderate"
            regions = ["NY"]
        publisher = source
        original = urljoin(url, path)
        if url == NYSDOT_INDEX and path.startswith("/news/governor-hochul-"):
            # NYSDOT syndicates these releases under the Governor's identical article path.
            original = urljoin("https://www.governor.ny.gov/", path)
            publisher = "New York Governor’s Office"
            summary = "The Governor’s Office published this notice through the NYSDOT news index. See the original for affected locations and timing."
        yield record(title, original, published.isoformat(), publisher, kind, category,
                     summary, regions=regions, priority=priority, **fields)


def clean_html(value):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())


def dated_notices(url, source):
    page = download(url).decode("utf-8", errors="replace")
    date_text = r"[A-Za-z]+ \d{1,2}, \d{4}"
    if url == DOB_ENFORCEMENT:
        rows = re.findall(
            rf'<strong>({date_text})</strong>(?:(?!</li>).)*?'
            r'<a href="(/assets/buildings/pdf/[^"]+_enforcement_action_bulletin\.pdf)">([^<]+)</a>',
            page, re.S)
        fields = dict(regions=["NYC"], regulatoryWatch=True, safetyTrend=True,
                      _context="enforcement of safety requirements at construction sites")
        topic, kind = 1, "Enforcement action"
        summary = "NYC Buildings published its monthly enforcement bulletin. See the original for enforcement actions and related site safety findings."
    elif url == NYSDOL_APPRENTICESHIP:
        entries = re.findall(
            rf'<a href="(/news/[^"]+)">\s*([^<]+)</a>\s*</div>\s*'
            rf'<div class="news-date-fieldwrapper">\s*<div class="news-listing-date">\s*({date_text})'
            r'(?:(?!</article>).)*?<div class="webny-card-teaser">\s*Opening Date (\d{1,2}/\d{1,2}/\d{2,4})',
            page, re.S | re.I)
        if not entries:
            raise ValueError("Apprenticeship index did not contain dated announcements")
        rows = [(day, path, f"Apprenticeship recruitment: {clean_html(title)} (opens {opens})")
                for path, title, day, opens in entries
                if re.search(r"roofers?|bricklayers?|carpenters?|electricians?|pipefitters?|plumbers?|"
                             r"iron workers?|ironworkers?|operating engineers?|steamfitters?|"
                             r"sheet metal|construction|painters?|glaziers?|laborers", title, re.I)]
        fields = dict(regions=["NY"], extraCategories=[LABOR_CATEGORY])
        topic, kind = 9, "Agency apprenticeship notice"
        summary = "New York State Department of Labor published a building trades apprenticeship recruitment notice with application dates and eligibility requirements."
    else:
        sections = re.findall(rf'<h2>({date_text})</h2>(.*?)(?=<h2>|\Z)', page, re.S)
        if not sections:
            raise ValueError("NYC DOT index did not contain dated releases")
        rows = [(day, path, title)
                for day, section in sections
                for path, title in re.findall(r'<h3>\s*<a href="(\.\./pr\d{4}/[^"]+\.shtml)">(.+?)</a>', section, re.S)
                if re.search(r"work[- ]zones?|lane closures?|construction detours?|road closures?", clean_html(title), re.I)]
        fields = dict(regions=["NYC"], traffic="Work-zone safety", extraCategories=[CATEGORIES[1]])
        topic, kind = 4, "Agency notice"
        summary = "NYC DOT published a work-zone notice. See the original for the affected operations or safety instructions."
    if url == DOB_ENFORCEMENT and not rows:
        raise ValueError("Official index did not contain dated notices")
    lookback = 365 if url == NYC_DOT else 90
    for day, path, title in rows:
        published = datetime.strptime(day, "%B %d, %Y").date()
        if source_start(lookback) <= published <= date.today():
            yield record(clean_html(title), urljoin(url, path), published.isoformat(),
                         source, kind, topic, summary, **fields)


def insurer_guidance(index, source):
    page = download(index).decode("utf-8", errors="replace")
    if source == "Travelers":
        prefix = "/resources/business-industries/construction/"
        publication = r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})"'
        topic = r"liability|pollution|claims?|loss|risk|water.damage|safety|defects?|fall|trench"
    else:
        prefix = "/fast-fast-forward/articles/"
        publication = r'<p[^>]+itemprop="datePublished"[^>]*>\s*([A-Za-z]+ \d{1,2}, \d{4})'
        topic = r"construction|contractor|builders.?risk"
    paths = dict.fromkeys(re.findall(r'href="(' + re.escape(prefix) + r'[^"?#]+)"', page))
    if not paths:
        raise ValueError("Insurer index did not contain article links")
    candidates = [path for path in paths if re.search(topic, path, re.I) and not
                  re.search(r"webinar|podcast|sponsor|insurance-program|award|survey-sign-up", path, re.I)]
    failures = []
    for path in candidates[:30]:
        url = urljoin(index, path)
        try:
            article = download(url).decode("utf-8", errors="replace")
        except OSError as error:
            failures.append(error)
            continue
        day = re.search(publication, article)
        title = re.search(r'<meta\s+(?:property|name)="og:title"[^>]*?\scontent="([^"]+)"', article, re.I)
        if not day or not title:
            continue
        published = (date.fromisoformat(day[1]) if source == "Travelers"
                     else datetime.strptime(day[1], "%B %d, %Y").date())
        if source_start(365) <= published <= date.today():
            headline = re.sub(r" \| Travelers(?: Insurance)?$", "", clean_html(title[1]))
            yield record(headline, url, published.isoformat(), source, "Insurer guidance", 5,
                         "The insurer published construction risk and loss-control guidance. See the original for the exposures and practices it discusses.",
                         jurisdiction="See original guidance",
                         _context="construction insurance liability risk management loss prevention")
    if candidates and len(failures) == min(len(candidates), 30):
        raise failures[0]


def building_congress_reports():
    rows = json.loads(download(NYBC_REPORTS, accept="application/json"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("New York Building Congress API did not contain reports")
    for item in rows:
        title = clean_html(item["title"]["rendered"])
        url = item["link"]
        published = date.fromisoformat(item["date"][:10])
        if (urlsplit(url).hostname == "buildingcongress.com" and urlsplit(url).path.startswith("/report/")
                and source_start(365) <= published <= date.today()
                and re.search(r"construction outlook|workforce snapshot|construction employment", title, re.I)):
            yield record(title, url, published.isoformat(), "New York Building Congress",
                         "Industry research", 9,
                         "The New York Building Congress published a construction outlook or workforce report. See the original for spending and employment estimates.",
                         regions=["NYC", "NY"], desk="market", extraCategories=[LABOR_CATEGORY],
                         _context="construction workforce and construction employment")


def cpsc_endpoint():
    return CPSC_API + "?" + urlencode({"format": "json", "RecallDateStart": source_start(90).isoformat()})


def cpsc_recalls():
    since = source_start(90)
    rows = json.loads(download(cpsc_endpoint(), timeout=15, retry_delays=(2, 5)))
    if not isinstance(rows, list):
        raise ValueError("Unexpected CPSC recall response")
    for item in rows:
        title = item.get("Title", "")
        url = item.get("URL", "")
        products = item.get("Products") or []
        types = " ".join(product.get("Type", "") for product in products)
        if not re.search(r"ladder|scaffold|aerial lift|hard hat|respirator|"
                         r"(?:cordless|electric|power) (?:drill|saw|grinder)|"
                         r"fall protection harness|pressure washer", title + " " + types, re.I):
            continue
        if urlsplit(url).hostname != "www.cpsc.gov" or not urlsplit(url).path.startswith("/Recalls/"):
            continue
        published = date.fromisoformat(item["RecallDate"][:10])
        if not since <= published <= date.today():
            continue
        names = [product.get("Name") for product in products if product.get("Name")]
        models = [product.get("Model") for product in products if product.get("Model")]
        hazard = " ".join(h.get("Name", "") for h in item.get("Hazards", []))
        summary = "CPSC issued a product recall"
        if names:
            summary += " covering " + "; ".join(names)
        if models:
            summary += " (models listed by CPSC: " + ", ".join(models) + ")"
        summary += "."
        for expression, label in [(r"electrocution|electric shock", "electrical shock"),
                                  (r"fall hazard|falling", "a fall hazard"),
                                  (r"fire hazard|overheat", "a fire hazard")]:
            if re.search(expression,hazard,re.I):
                summary += f" The notice identifies {label}."
                break
        article = record(title,url,published.isoformat(),"CPSC","Equipment recall",8,summary,
                         desk="equipment-recalls", priority="High", significance="Action Required", regions=["US"],
                         status="CPSC recall " + str(item.get("RecallNumber", "")))
        article["impact"] = "Equipment and Safety teams should compare inventory against the agency’s model and date details, isolate confirmed matches as directed, and follow the published remedy."
        yield article


def niosh_bulletins():
    origin = "https://www.cdc.gov"
    page = download(NIOSH_BULLETINS).decode("utf-8")
    paths = dict.fromkeys(re.findall(r'href="(/niosh/bulletin/\d{4}/[^"/]+\.html)"', page))
    if not paths:
        raise ValueError("NIOSH bulletin index did not contain article links")
    for path in paths:
        if not re.search(r"construction|falls-stand-down|trench|excavat|silica", path, re.I):
            continue
        publication = download(origin + path).decode("utf-8")
        title = re.search(r'<meta property="og:title" content="([^"]+)"', publication)
        published = re.search(r'<meta property="cdc:first_published" content="([^"]+)"', publication)
        if not title:
            raise ValueError(f"NIOSH bulletin is missing its title: {path}")
        if published:
            day = datetime.strptime(published[1], "%B %d, %Y").date().isoformat()
        else:
            listed = re.search(r'class="cdc-block-link" href="' + re.escape(path) +
                               r'">[^<]+</a></div>.*?<time class="dfe-curated-link__date">([^<]+)</time>',
                               page, re.S)
            if not listed:
                raise ValueError(f"NIOSH bulletin is missing its publication date: {path}")
            day = datetime.strptime(listed[1].replace("Sept ", "Sep "), "%b %d, %Y").date().isoformat()
        headline = unescape(title[1])
        yield record(headline, origin + path, day, "NIOSH", "Research and prevention",
                     category_for(headline, 9),
                     "NIOSH published a research or prevention bulletin on this construction safety topic. See the original bulletin for its findings and recommendations.",
                     safetyTrend=True, jurisdiction="U.S. federal")


def render_traffic_page(articles):
    path = DATA.with_name("traffic.html")
    start, end = "<!-- traffic:begin -->", "<!-- traffic:end -->"
    before, rest = path.read_text().split(start, 1)
    _, after = rest.split(end, 1)
    today = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    cards = []
    for article in articles:
        if not article.get("traffic"):
            continue
        url = article["url"]
        canonical(url)
        locations = ", ".join(REGIONS.get(code, code) for code in article.get("regions", []))
        period = "Past notice · " if article.get("trafficUntil", today) < today else ""
        published = date.fromisoformat(article["date"]).strftime("%b %d, %Y")
        byline = " · ".join(filter(None, (article["traffic"], locations, article["source"], published)))
        status = f'<p class="meta">{escape(article["status"])}</p>' if article.get("status") else ""
        related = "".join(f'<li><a href="{escape(link)}">{escape(label)}</a></li>'
                          for label, link in article.get("relatedSources", []) if urlsplit(link).scheme == "https")
        sources = f'<ul>{related}</ul>' if related else ""
        cards.append(
            f'<article class="headline" data-topic="{escape(article["traffic"])}">'
            f'<h3><a href="{escape(url)}">{escape(article["title"])}</a></h3>'
            f'<p class="meta">{escape(period + byline)}</p>'
            f'<p>{escape(article["summary"])}</p>{status}{sources}</article>'
        )
    rebuilt = before + start + "\n" + "\n".join(cards) + "\n" + end + after
    lead_start, lead_end = "<!-- traffic:lead:begin -->", "<!-- traffic:lead:end -->"
    if lead_start in rebuilt:
        before_lead, remainder = rebuilt.split(lead_start,1)
        _, after_lead = remainder.split(lead_end,1)
        lead = cards[0] if cards else "<p>No road-risk briefs available.</p>"
        rebuilt = before_lead + lead_start + "\n" + lead + "\n" + lead_end + after_lead
    temporary = path.with_suffix(".tmp")
    temporary.write_text(rebuilt)
    temporary.replace(path)


def normalized_title(title):
    return " ".join(re.findall(r"\w+", unescape(title).casefold()))


LI_PUBLISHERS = {
    "PSEG Long Island": (long_island.PSEG, "Long Island electrical distribution"),
    "NWS New York/Upton": (long_island.NWS, "Nassau and Suffolk weather alerts"),
}


def long_island_notices(publisher):
    if publisher == "NWS New York/Upton":
        return long_island.weather(download, record)
    return long_island.releases(download, record, source_start, publisher)


def verify_long_island_sample(publisher, records):
    historical = (list(long_island.weather(download, record, long_island.NWS_HISTORY, active=False))
                  if publisher == "NWS New York/Upton" and not records else records)
    if not historical:
        raise ValueError(f"{publisher}: no dated Long Island examples")
    sample = historical[0]
    original_article(sample["url"])
    print(publisher, sample["date"], sample["regions"], sample["url"], flush=True)


def verify_long_island():
    for publisher in LI_PUBLISHERS:
        verify_long_island_sample(publisher, list(long_island_notices(publisher)))


def merge_curated_articles(data, profile, registry, history, now):
    """Add individually source-verified selections without overwriting the archive.

    These are dated editorial links, not feed detections or regulatory approvals.
    The normal source acceptance and sensitive-reporting review rules remain in
    force for automated collection. Seed candidates also respect editorial
    holds and previously declined sources.
    """
    candidates = json.loads(CURATED_ARTICLES.read_text())
    articles = data["articles"]
    existing = [*articles, *data.get("editorialBackfill", {}).values()]
    known_urls = {canonical(url) for item in existing
                  for url in [item["url"], *item.get("alternateUrls", [])]}
    known_titles = {normalized_title(item["title"]) for item in existing}
    targets = {canonical(url) for url in profile["acceptance"].get("recheckPublishedUrls", ())}
    decisions = {item["name"]: item for item in history}
    declined = {name for name, item in decisions.items() if item["decision"] == "decline"}
    pending = data.get("sourceReviews", {}).get("pending", ())
    held = {item["name"] for item in pending if item.get("scope") == "new"}
    held_urls = {canonical(item["inspectUrl"]) for item in pending if (item.get("inspectUrl") or "").startswith("https://")}
    held_urls.update(canonical(item["inspectUrl"]) for item in decisions.values()
                     if item["decision"] == "decline" and (item.get("inspectUrl") or "").startswith("https://"))
    for candidate in candidates:
        article = dict(candidate)
        key = canonical(article["url"])
        title = normalized_title(article["title"])
        if key in known_urls or title in known_titles or key in targets or key in held_urls:
            continue
        if (article["source"] in declined | held
                or not publisher_identity(registry, article["source"], article["url"])):
            continue
        if article["category"] not in CATEGORIES or any(c not in CATEGORIES for c in article.get("extraCategories", [])):
            raise ValueError(f"Unknown curated article category: {article['title']}")
        if date.fromisoformat(article["date"]) > datetime.fromisoformat(now).astimezone(ZoneInfo("America/New_York")).date():
            continue
        if incident_review(article, article["summary"], history, data.setdefault("incidentReviews", {}), now):
            continue
        authority = 7 if article["kind"] == "Broker analysis" else 10
        relevance = operational_relevance(article, profile, authority, article["summary"])
        article.update(curated=True, retrievedAt=now, relevance=relevance,
                       relevanceSignals=relevance["areas"], fieldApplicability=field_applicability(article),
                       acceptance={"decision":"curated", "version":profile["acceptance"]["version"],
                                   "score":relevance["score"], "explanation":relevance["explanation"],
                                   "publisher":article["source"]})
        articles.append(article)
        known_urls.add(key)
        known_titles.add(title)
    articles.sort(key=lambda article: article["date"], reverse=True)


def refresh(*, industry_only=False):
    data = json.loads(DATA.read_text().removeprefix(PREFIX).removesuffix(";\n"))
    profile = json.loads(PROFILE.read_text())
    registry = json.loads(SOURCE_DIRECTORY.read_text())
    history = load_history()
    merge_curated_articles(data, profile, registry, history, utc_stamp())
    latest = {}
    editorial_targets = {canonical(url) for url in profile["acceptance"].get("recheckPublishedUrls", ())}
    for article in data["articles"]:
        original = article["url"]
        repair_archived_links(article)
        article["url"] = publisher_url(article["url"])
        inferred = regions_for(article["title"], article.get("jurisdiction", ""), article["source"])
        article["regions"] = list(dict.fromkeys(article.get("regions", []) + inferred + (["US"] if article.get("document") or article.get("jurisdiction") == "U.S. federal" else [])))
        authority = article.get("relevance", {}).get("components", {}).get("authority",
                    10 if article.get("document") or article["source"] in {"NTSB", "CPSC", "OSHA", "EPA", "NYC Department of Buildings"} else 7)
        article["relevance"] = operational_relevance(article, profile, authority)
        if "fieldApplicability" not in article:
            article["fieldApplicability"] = field_applicability(article)
        latest.setdefault(canonical(original), article)
    alternate_urls = {canonical(url) for article in latest.values() for url in article.get("alternateUrls", [])}
    identifiers = {article["document"] for article in latest.values() if article.get("document")}
    old_checks = {check["name"]: check for check in [*data.get("pausedSources", []), *data.get("manualChecks", []), *data["sources"]]}
    if industry_only:
        map_snapshot = DATA.with_name("work-zone-cameras.geojson")
        map_reviews = json.loads(map_snapshot.read_text()).get("reviewRequests", {}) if map_snapshot.exists() else {}
        dob_reviews = data.get("dobNotices", {}).get("reviewRequests", {})
        incident_reviews = data.get("incidentReviews", {})
        incident_records, incident_checks = [], []
        subcontractor_reviews = data.get("subcontractorReviews", {})
        subcontractor_checks = []
    else:
        data["statistics"] = collect_statistics(data.get("statistics", {}), history, download, utc_stamp())
        map_snapshot = DATA.with_name("work-zone-cameras.geojson")
        map_data = json.loads(map_snapshot.read_text()) if map_snapshot.exists() else {}
        map_reviews = map_data.get("reviewRequests", {})
        data["trafficSourceChecks"] = {
            **({"work-zone schedule": map_data["schedule"]} if map_data.get("schedule") else {}),
            **{name: layer["metadata"] for name, layer in map_data.get("layers", {}).items()},
        }
        data["dobNotices"] = collect_dob_notices(download, data.get("dobNotices", {}), utc_stamp())
        dob_reviews = data["dobNotices"]["reviewRequests"]
        incident_reviews = dict(data.get("incidentReviews", {}))
        incident_records, incident_checks = collect_incidents(
            download, record, regions_for, old_checks,
            datetime.now(ZoneInfo("America/New_York")).date(), utc_stamp(), incident_reviews,
        )
        data["incidentReviews"] = incident_reviews
        data["subcontractors"], subcontractor_reviews, subcontractor_checks = collect_subcontractors(
            download,original_article,history,profile,utc_stamp(),datetime.now(ZoneInfo("America/New_York")).date(),
            publisher_registry=registry, prior_articles=data.get("subcontractors", []),
        )
        data["subcontractorReviews"] = subcontractor_reviews
    review_requests = {**subcontractor_reviews, **incident_reviews, **dob_reviews, **registry.get("verificationRequests", {}), **data["statistics"]["reviewRequests"], **map_reviews}
    dob_success_by_url = {entry["url"]: entry for entry in data["dobNotices"]["checks"].values()}
    data["sourceReviews"], held_sources = review_state(review_requests, history, {
        **old_checks, **{name: dob_success_by_url.get(request["website"], {}) for name, request in dob_reviews.items()},
    })
    manual = registry.get("manualChecks", {})
    data["manualChecks"] = [
        {**old_checks.get(name, {}), **entry, "name": name, "outcome": "manual"}
        for name, entry in manual.items()
    ]
    jobs = [(f"Federal Register · {agency}", FR + ".json", register, (slug, agency, term))
            for slug, (agency, term) in AGENCIES.items()]
    jobs += [("OSHA news releases", OSHA, rss, (OSHA, "OSHA")),
             ("Construction Dive", DIVE, rss, (DIVE, "Construction Dive")),
             ("Utility Dive", UTILITY_DIVE, rss, (UTILITY_DIVE, "Utility Dive"))]
    jobs += [(name, url, rss, (url, name)) for name, url in INSURANCE_FEEDS.items()]
    jobs += [(name, url, rss, (url, name)) for name, url in (
        ("Safety+Health", SAFETY_MAGAZINE), ("U.S. Department of Labor · OSHA", DOL_RELEASES),
        ("Virgin Islands Department of Labor", VI_LABOR),
        ("Virgin Islands Department of Public Works", VI_PUBLIC_WORKS),
    )]
    jobs.append(("NIOSH Science Bulletins", NIOSH_BULLETINS, niosh_bulletins, ()))
    jobs.extend([
        ("New York State Department of Transportation", NYSDOT_INDEX, local_notices, (NYSDOT_INDEX, "New York State Department of Transportation")),
        ("NYC Department of Buildings", DOB_INDEX, local_notices, (DOB_INDEX, "NYC Department of Buildings")),
        ("New York State Workers’ Compensation Board", WCB_INDEX, local_notices, (WCB_INDEX, "New York State Workers’ Compensation Board")),
        ("Federal Highway Administration", FHWA_FEED, rss, (FHWA_FEED, "Federal Highway Administration")),
    ])
    jobs.append(("CPSC Recalls", CPSC_API + "?format=json", cpsc_recalls, ()))
    jobs += [(name,url,rss,(url,name)) for name,(url,_) in COMPETITIVE_FEEDS.items()]
    additional = [
        ("NYC Buildings enforcement bulletins", DOB_ENFORCEMENT, dated_notices,
         (DOB_ENFORCEMENT, "NYC Department of Buildings"), "Official Authority", "Health & Safety / Regulatory Watch", "Dated enforcement index"),
        ("NYC DOT", NYC_DOT, dated_notices, (NYC_DOT, "NYC DOT"),
         "Official Authority", "Traffic & Road Risk", "Dated work-zone notices"),
        ("New York State Department of Labor", NYSDOL_APPRENTICESHIP, dated_notices,
         (NYSDOL_APPRENTICESHIP, "New York State Department of Labor"), "Official Authority", "Union & Labor Intelligence", "Dated apprenticeship index"),
        ("Government of the U.S. Virgin Islands", USVI_GOVERNOR, rss, (USVI_GOVERNOR, "Government of the U.S. Virgin Islands"),
         "Official Authority", "Regional / Utility infrastructure", "RSS"),
        ("Travelers", TRAVELERS, insurer_guidance, (TRAVELERS, "Travelers"),
         "Insurer guidance", "Insurance & Claims", "Construction index and article metadata"),
        ("AXA XL", AXA_XL, insurer_guidance, (AXA_XL, "AXA XL"),
         "Insurer guidance", "Insurance & Claims", "Fast Fast Forward index and article metadata"),
        ("New York Building Congress", NYBC_REPORTS, building_congress_reports, (),
         "Industry research", "Union & Labor Intelligence", "WordPress reports API"),
        ("Federal Register · PHMSA excavation advisories", FR + ".json", register,
         ("pipeline-and-hazardous-materials-safety-administration", "PHMSA", "excavation damage", True),
         "Official Authority", "Utility infrastructure & excavation", "Federal Register API"),
    ]
    additional += [
        ("Virgin Islands Water and Power Authority", WAPA_INDEX, wapa_releases, (WAPA_INDEX,),
         "Official Authority", "USVI utility and infrastructure notices", "Dated publisher newsroom"),
        *[(name, DPNR_API + route + DPNR_FIELDS, dpnr_releases, (DPNR_API + route + DPNR_FIELDS, name),
           "Official Authority", "USVI environmental and permitting notices", "WordPress REST API")
          for name, route in (("USVI DPNR · Public notices", "public_notices"), ("USVI DPNR · Press releases", "press_releases"))],
        (USVI_LOCAL, VI_SOURCE, rss, (VI_SOURCE, USVI_LOCAL), "Local reporting", "USVI infrastructure and disruptions", "RSS"),
        ("EHS Today · Construction", EHS_CONSTRUCTION, rss, (EHS_CONSTRUCTION, "EHS Today · Construction"),
         "Trade coverage", "Construction safety", "Construction RSS"),
        ("CPWR Update", CPWR_UPDATE, cpwr_issues, (CPWR_UPDATE,), "Research organization", "Construction safety", "Dated newsletter archive"),
    ]
    additional += [(publisher,url,long_island_notices,(publisher,), "Official publisher",coverage,
                    "Official alerts API" if publisher == "NWS New York/Upton" else "Dated publisher newsroom")
                   for publisher,(url,coverage) in LI_PUBLISHERS.items()]
    additional.append(("LaborPress", "https://www.laborpress.org/category/blue-collar-buzz/", publisher_feed,
                       ("https://www.laborpress.org/category/blue-collar-buzz/", "LaborPress"),
                       "Trade coverage", "Construction trades and labor", "Publisher-advertised RSS discovery"))
    jobs.extend(entry[:4] for entry in additional)
    data["reviewHolds"] = held_sources
    data["pausedSources"] = [
        {**old_checks.get(name, {}), "name": name,
         "website": review_requests[name]["website"], "hold": reason}
        for name, reason in held_sources.items() if name not in manual and name not in data["statistics"]["reviewRequests"] and name not in map_reviews and name not in dob_reviews and name not in incident_reviews and name not in subcontractor_reviews
    ]
    # Priority regulatory indexes already run every hour. During the intermediate
    # collection pass check industry and regional feeds; research/stats stay daily.
    daily_only = {"CPWR Update", "New York Building Congress", "NIOSH Science Bulletins"}
    declined = {entry["name"]:entry["decision"] for entry in history}
    jobs = [job for job in jobs if job[0] not in manual and job[0] not in held_sources
            and declined.get(job[0]) != "decline"
            and (not industry_only or (job[2] is not register and job[0] not in daily_only))]
    additional_metadata = {entry[0]: (entry[1], *entry[4:]) for entry in additional}
    additional_metadata.update({
        name: (website, *additional_metadata[name][1:])
        for name, website in {
            "USVI DPNR · Public notices": "https://dpnr.vi.gov/public-notices/",
            "USVI DPNR · Press releases": "https://dpnr.vi.gov/press-releases/",
            USVI_LOCAL: "https://stthomassource.com/",
            "EHS Today · Construction": "https://www.ehstoday.com/construction",
        }.items()
    })
    data["operations"] = [area["name"] for area in profile["areas"]]
    data["referenceSources"] = registry["reference"]
    data["trustedPublishers"] = registry.get("trustedPublishers", {})
    data["regions"] = REGIONS
    source_metadata = {
        "CPSC Recalls": ("https://www.cpsc.gov/Recalls", "Equipment recalls"),
        "OSHA news releases": ("https://www.osha.gov/", "Health & Safety"),
        "U.S. Department of Labor · OSHA": ("https://www.dol.gov/newsroom/releases/OSHA", "Health & Safety"),
        "NIOSH Science Bulletins": ("https://www.cdc.gov/niosh/", "Health & Safety"),
        "Utility Dive": ("https://www.utilitydive.com/", "Utility infrastructure & excavation"),
        "Construction Dive": ("https://www.constructiondive.com/", "Construction risk"),
        "Safety+Health": ("https://www.safetyandhealthmagazine.com/", "Health & Safety"),
        "Insurance Journal": ("https://www.insurancejournal.com/", "Insurance & Claims"),
        "Business Insurance · Construction": ("https://www.businessinsurance.com/", "Insurance & Claims"),
        "Commercial Risk · Construction": ("https://www.commercialriskonline.com/", "Insurance & Claims"),
        "Virgin Islands Department of Labor": ("https://www.vidol.gov/", "Regional"),
        "Virgin Islands Department of Public Works": ("https://dpw.vi.gov/", "Traffic & Road Risk"),
        "New York State Department of Transportation": ("https://www.dot.ny.gov/", "Traffic & Road Risk"),
        "NYC Department of Buildings": ("https://www.nyc.gov/site/buildings/", "Health & Safety"),
        "New York State Workers’ Compensation Board": ("https://www.wcb.ny.gov/", "Insurance & Claims"),
        "Federal Highway Administration": ("https://highways.dot.gov/", "Traffic & Road Risk"),
    }
    source_metadata.update({
        "Engineering News-Record": ("https://www.enr.com/rss", "Infrastructure & contractor risk"),
        "AGC Construction Risk Insights": ("https://www.agc.org/industry-priorities/risk-management", "Construction risk & safety"),
        "RegScan": ("https://www.regscan.com/", "Regulatory compliance"),
    })
    checks = []
    now = utc_stamp()
    today = datetime.now(ZoneInfo("America/New_York")).date()
    for name, url, fetch, args in jobs:
        prior = old_checks.get(name, {})
        check = dict(name=name, url=url, checkedAt=utc_stamp(), ok=False, lastSuccess=prior.get("lastSuccess"),
                     lastContentAt=prior.get("lastContentAt"))
        watermark = prior.get("coverageSince", prior.get("lastSuccess"))
        check["coverageSince"] = watermark
        website, coverage = source_metadata.get(name, ("https://www.federalregister.gov/", "Regulatory Watch"))
        classification = "Official Authority"
        if name == "Safety+Health":
            classification = "Trade coverage"
        elif name in INSURANCE_FEEDS or name in {"Construction Dive", "Utility Dive"}:
            classification = "Industry Journalism"
        elif name == "NIOSH Science Bulletins":
            classification = "Specialist & Research Organization"
        if name in COMPETITIVE_FEEDS:
            classification = COMPETITIVE_FEEDS[name][1]
        method = "RSS" if fetch is rss else "Federal Register API" if fetch is register else "CPSC recall API" if fetch is cpsc_recalls else "Official publication index"
        if name in additional_metadata:
            website, classification, coverage, method = additional_metadata[name]
        check.update(website=website, coverage=coverage, classification=classification, method=method,
                     tier="daily research" if name in daily_only else "priority regulatory" if fetch is register else "six-hour industry and regional",
                     rejections={})
        token = SOURCE_WATERMARK.set(watermark)
        try:
            if fetch is cpsc_recalls:
                check["url"] = cpsc_endpoint()
            check.update(discovered=0, collected=0, added=0, updated=0, excluded=0, duplicates=0)
            records = list(fetch(*args,stats=check) if fetch in {rss,publisher_feed} else fetch(*args))
            check["discoveryScope"] = "feed items" if fetch in {rss,publisher_feed} else "adapter candidates"
            if fetch not in {rss,publisher_feed}:
                check["discovered"] = len(records)
            check.update(collected=len(records), outOfScope=check["discovered"] - len(records))
            for article in records:
                context = article.pop("_context", "")
                if not publisher_identity(registry, name, article["url"]):
                    count_rejection(check, "untrustedPublisher")
                    continue
                key = canonical(article["url"])
                previous = latest.get(key)
                authority = 10 if classification in {"Official Authority", "Official publisher"} else 8 if classification in {"Industry Journalism", "Trade coverage", "Local reporting"} else 7
                relevance = operational_relevance(article, profile, authority, context)
                if previous:
                    # An archived article is not a new publication. Only verify
                    # changed official metadata before updating the original.
                    material = ("effective", "comment", "regulatoryStatus", "standard", "status",
                                "trafficUntil", "trafficFrom")
                    if previous.get("retrievedAt") and not previous.get("featured") and not previous.get("curated"):
                        material += ("title", "kind")
                        if article.get("document") or article["kind"] == "Equipment recall":
                            material += ("summary",)
                    changes = {field:article[field] for field in material if field in article and
                               (article[field] or previous.get(field)) and previous.get(field) != article[field]}
                    if changes and previous["source"] == article["source"]:
                        audit, verified, reason = acceptance_decision(article, profile, registry, name,
                            today=today, score=relevance, check_link=original_article,
                            canonical=canonical, check_duplicate=False)
                        if reason:
                            count_rejection(check, reason)
                        else:
                            previous.update(changes, updatedAt=now)
                            check["updated"] += 1
                    else:
                        count_rejection(check, "duplicate")
                    continue
                if key in alternate_urls or (article.get("document") and article["document"] in identifiers):
                    count_rejection(check, "duplicate")
                    continue
                audit, verified, reason = acceptance_decision(article, profile, registry, name,
                    today=today, score=relevance, check_link=original_article, canonical=canonical,
                    existing=latest.values())
                if reason:
                    count_rejection(check, reason)
                    continue
                article["url"] = verified
                if article["category"] == CATEGORIES[6]:
                    pending = block_unstaged_subcontractor(article, context, now)
                    if pending:
                        name_pending, request_pending = pending
                        subcontractor_reviews[name_pending] = request_pending
                        count_rejection(check, "manualReview")
                        continue
                review_key = canonical(verified)
                review_article = {**article, "url": review_key} if review_key in editorial_targets else article
                if incident_review(review_article, context, history, incident_reviews, now,
                                   force=review_key in editorial_targets):
                    count_rejection(check, "manualReview")
                    continue
                article["fieldApplicability"] = field_applicability(article, context)
                article["relevance"] = relevance
                article["relevanceSignals"] = relevance["areas"]
                article["relevanceImpactSignal"] = relevance["components"]["impact"] == 25
                if any(request["inspectUrl"] == review_article["url"] for request in incident_reviews.values()):
                    audit["decision"] = "human-reviewed"
                article["acceptance"] = audit
                article["retrievedAt"] = now
                latest[canonical(verified)] = article
                check["added"] += 1
                if article.get("document"):
                    identifiers.add(article["document"])
            if name == "NWS New York/Upton":
                data["activeWeather"] = [latest[canonical(a["url"])]["url"]
                                         for a in records if canonical(a["url"]) in latest]
                check["activeItems"] = len(data["activeWeather"])
            outcome = ("updated" if check["added"] or check["updated"] else
                       "links-unverified" if check.get("unverifiedLinks") else "no-updates")
            check.update(ok=True, lastSuccess=utc_stamp(), outcome=outcome)
            if check["added"] or check["updated"]:
                check["lastContentAt"] = now
            if not check.get("unverifiedLinks"):
                check["coverageSince"] = check["checkedAt"]
        except Exception as error:
            print(f"{name} ({check['url']}): {type(error).__name__}: {error}", file=sys.stderr)
            if isinstance(error, HTTPError):
                check.update(outcome="fetch-failed", error=f"HTTP {error.code}")
            elif isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError):
                check.update(outcome="fetch-failed", error="Request timed out")
            elif isinstance(error, OSError):
                check.update(outcome="fetch-failed", error=type(error).__name__)
            elif isinstance(error, (ET.ParseError, ValueError)):
                check.update(outcome="parse-failed", error=type(error).__name__)
            else:
                check.update(outcome="processing-failed", error=type(error).__name__)
        finally:
            SOURCE_WATERMARK.reset(token)
        checks.append(check)
    new_incident_sources = set()
    for article in incident_records:
        key = canonical(article["url"])
        prior = latest.get(key)
        if not article.get("curated") and not prior:
            incident_check = next((c for c in incident_checks if c["name"] == article["source"]), None)
            score = operational_relevance(article, profile, 10 if article.get("incidentPrimary") else 8)
            audit, verified, reason = acceptance_decision(article, profile, registry, article["source"],
                today=today, score=score, check_link=original_article, canonical=canonical,
                existing=latest.values())
            if not reason and incident_review(article, "", history, incident_reviews, now, force=True):
                reason = "manualReview"
            if reason:
                if incident_check is not None:
                    incident_check["added"] = max(0, incident_check.get("added",0) - 1)
                    count_rejection(incident_check, reason)
                continue
            article["url"] = verified
            article["acceptance"] = {**audit, "decision":"human-reviewed"}
        elif prior and not article.get("curated"):
            if incident_check := next((c for c in incident_checks if c["name"] == article["source"]), None):
                incident_check["added"] = max(0, incident_check.get("added",0) - 1)
                count_rejection(incident_check, "duplicate")
            continue
        aliases = set(map(canonical, article.get("alternateUrls", [])))
        matches = [item for item in latest.values() if item.get("incidentDate") == article["incidentDate"]
                   and item.get("incidentPlace") == article["incidentPlace"]
                   and item.get("incidentHazard") == article["incidentHazard"]
                   and canonical(item["url"]) != key]
        if len(matches) == 1:
            peer = matches[0]
            if peer.get("incidentPrimary") or not article.get("incidentPrimary"):
                reference = [article["kind"] + " · " + article["source"],article["url"]]
                if not any(canonical(url) == key for _,url in peer.setdefault("relatedSources",[])):
                    peer["relatedSources"].append(reference)
                    peer.setdefault("alternateUrls",[]).append(article["url"])
                if article["kind"] != "Incident report":
                    update = {"title":article["title"],"date":article["date"],"kind":article["kind"],
                              "source":article["source"],"url":article["url"]}
                    entries = peer.setdefault("incidentUpdates",[])
                    if update not in entries:
                        entries.append(update)
                latest.pop(key,None)
                continue
            aliases.add(canonical(peer["url"]))
        related = [*article.get("relatedSources",[]), *(prior or {}).get("relatedSources",[])]
        for alias in aliases:
            replaced = latest.pop(alias,None)
            if replaced:
                related.append([replaced["source"],replaced["url"]])
        article["relatedSources"] = list({canonical(url):[name,url] for name,url in related if canonical(url) != key}.values())
        article["alternateUrls"] = list(dict.fromkeys([*article.get("alternateUrls",[]), *(url for _,url in article["relatedSources"])]))
        if prior and prior.get("incidentUpdates"):
            article["incidentUpdates"] = prior["incidentUpdates"]
        article["fieldApplicability"] = field_applicability(article)
        article["relevance"] = operational_relevance(article, profile, 10 if article.get("incidentPrimary") else 8)
        if prior:
            article["retrievedAt"] = prior.get("retrievedAt")
        elif not article.get("curated") and any(
                check["name"] == article["source"] and check["ok"] for check in incident_checks):
            article["retrievedAt"] = now
            new_incident_sources.add(article["source"])
        latest[key] = article
    for check in [*incident_checks,*subcontractor_checks]:
        previous = old_checks.get(check["name"],{})
        check["lastSuccess"] = check.get("lastSuccess") or previous.get("lastSuccess")
        check["lastContentAt"] = now if check["name"] in new_incident_sources else previous.get("lastContentAt")
    checks.extend([*incident_checks,*subcontractor_checks])
    if subcontractor_reviews or incident_reviews:
        review_requests.update(subcontractor_reviews)
        review_requests.update(incident_reviews)
        data["sourceReviews"], _ = review_state(review_requests,history,{
            **old_checks, **{name: dob_success_by_url.get(request["website"], {}) for name, request in dob_reviews.items()},
        })
    completed = utc_stamp()
    current_checks = list(checks)
    if industry_only:
        checked_names = {c["name"] for c in checks}
        checks = [*checks, *(c for c in data["sources"] if c["name"] not in checked_names)]
    record_monitoring(data, current_checks, completed, "regular")
    monitoring = data.setdefault("monitoring", {})
    monitoring.update(lastIndustryAttempt=completed, intervalHours=profile["acceptance"]["industryIntervalHours"],
                      acceptanceVersion=profile["acceptance"]["version"],
                      minimumScore=profile["acceptance"]["minimumScore"],
                      windowDays=profile["acceptance"]["publicationWindowDays"])
    if not industry_only:
        monitoring["lastFullAttempt"] = completed
    data.update(articles=sorted(latest.values(), key=lambda article: article["date"], reverse=True),
                sources=checks, lastAttempt=completed, lastCompleted=completed,
                refreshRun=os.environ.get("GITHUB_RUN_ID"))
    if any(check["ok"] for check in current_checks):
        data["previousSuccess"] = data.get("lastSuccess")
        data["lastSuccess"] = completed
    refresh_priority(data, registry, profile)
    print(f"{len(latest)} archived articles, {sum(check['ok'] for check in checks)}/{len(checks)} sources succeeded")
    succeeded = sum(check["ok"] for check in checks)
    if not succeeded:
        return 1
    return 0 if succeeded == len(checks) else 2


def refresh_priority(data, registry, profile):
    def enrich(article):
        article["relevance"] = operational_relevance(article,profile,10)
        article["fieldApplicability"] = field_applicability(article)

    now = utc_stamp()
    for article in data["articles"]:
        repair_archived_links(article)
    history = load_history()
    merge_curated_articles(data, profile, registry, history, now)
    recheck_published_articles(data, profile["acceptance"].get("recheckPublishedUrls", ()),
                               history, now, canonical)
    regulatory.run(data,registry,download,record,now,enrich,
                   profile=profile, check_link=original_article, canonical=canonical,
                   history=history)
    data["priorityRun"] = os.environ.get("GITHUB_RUN_ID")
    data.setdefault("monitoring", {})["lastPriorityAttempt"] = utc_stamp()
    temporary = DATA.with_suffix(".tmp")
    temporary.write_text(PREFIX + json.dumps(data, ensure_ascii=True, indent=2) + ";\n")
    temporary.replace(DATA)
    render_traffic_page(data["articles"])

if __name__ == "__main__":
    if sys.argv[1:] == ["--priority"]:
        snapshot = json.loads(DATA.read_text().removeprefix(PREFIX).removesuffix(";\n"))
        profile = json.loads(PROFILE.read_text())
        last = snapshot.get("monitoring", {}).get("lastIndustryAttempt") or snapshot.get("lastCompleted")
        if not last or datetime.now(timezone.utc) - datetime.fromisoformat(last) >= timedelta(hours=profile["acceptance"]["industryIntervalHours"]):
            refresh(industry_only=True)
        else:
            refresh_priority(snapshot,json.loads(SOURCE_DIRECTORY.read_text()),profile)
    elif sys.argv[1:] == ["--verify-long-island"]:
        verify_long_island()
    else:
        sys.exit(refresh())
