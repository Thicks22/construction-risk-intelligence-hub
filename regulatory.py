"""Independent official regulatory checks sharing the Hub archive."""
import json
import re
import sys
from datetime import date, datetime, timedelta
from html import unescape
from urllib.parse import urlencode, urljoin, urlsplit
from zoneinfo import ZoneInfo

FIELD = re.compile(r"walkaround|worker representative|workplace inspection|construction|excavat|trench|pipeline safety|damage prevention|commercial motor vehicle|hours of service|work zone|electrical safety|fire sprinkler|NFPA 25\b|ANSI Z359|fall protection|heat injury|contractor liability|workers.? compensation|crane safety|hazard communication|equipment recall|respiratory protection|lockout|confined space|electrical work|safe digging", re.I)
CHANGE = re.compile(r"rule|standard|requirement|amend|guidance|inspection|policy|enforcement|court|vacat|advisory|recall|safety alert|compliance|effective date|directive|interpretation", re.I)
COURT = re.compile(r"court|judgment|injunction|vacat(?:ed|es|ur)|striking down", re.I)


def plain(value):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())


def index_rows(page, method):
    if method == "press":
        pattern = r'<time datetime="([\d-]{10})[^"]*">[^<]*</time>\s*-\s*</strong><a href="([^"]+)"[^>]*>.*?</a>\s*-\s*(.*?)</span>'
    elif method == "directive":
        pattern = r'<td>([\d/]+)</td>\s*<td>\s*<a href="([^"]+)"[^>]*>(.*?)</a>'
    else:
        pattern = r'<time datetime="([\d-]{10})[^"]*">[^<]*</time>\s*</td>\s*<td[^>]*>\s*<a href="([^"]+)"[^>]*>(.*?)</a>'
    matches = re.findall(pattern, page, re.S)
    if not matches:
        raise ValueError("No recognizable dated entries")
    for day, path, title in matches:
        if "/" in day:
            day = datetime.strptime(day, "%m/%d/%Y").date().isoformat()
        yield dict(publication_date=day, html_url=urljoin("https://www.osha.gov", path.replace(
            "http://www.osha.gov/", "https://www.osha.gov/")), title=plain(title))


def collect(source, start, download):
    if source["method"] != "Federal Register API":
        yield from index_rows(download(source["url"]).decode(), source["method"])
        return
    for page in range(1, 21):
        query = urlencode({"conditions[agencies][]":source["agency"],"conditions[publication_date][gte]":start,
                           "order":"newest","per_page":100,"page":page})
        result = json.loads(download(source["url"]+"?"+query))
        if not isinstance(result["results"],list):
            raise ValueError("Unexpected Federal Register response")
        yield from result["results"]
        if page >= result["total_pages"]:
            return
    raise ValueError("Federal Register pagination limit reached")


def verify(row, source, download, record, evidence):
    title, url = row["title"], row["html_url"]
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != source["host"]:
        raise ValueError("Unexpected publisher URL")
    if row.get("document_number"):
        detail_url = source["url"].removesuffix(".json") + "/" + row["document_number"] + ".json"
        full = json.loads(download(detail_url))
        if any(row[k] != full[k] for k in ("document_number","title","html_url","publication_date")):
            raise ValueError("Official metadata mismatch")
        row = full
        number = row["document_number"]
        day = date.fromisoformat(row["publication_date"])
        if not re.fullmatch(r"[0-9A-Za-z-]+",number):
            raise ValueError("Invalid Federal Register identifier")
        official = f"https://www.govinfo.gov/content/pkg/FR-{day}/html/{number}.htm"
        body = plain(download(official).decode(errors="replace"))
        if f"FR Doc No: {number}]" not in body or day.strftime("%B %d, %Y").replace(" 0"," ") not in body:
            raise ValueError("GovInfo edition or document number mismatch")
    else:
        body = plain(download(url).decode(errors="replace"))
    normalized = lambda text: re.sub(r"[^a-z0-9]", "", text.casefold())
    if not title or normalized(title) not in normalized(body):
        raise ValueError("Original headline could not be confirmed")
    day = row["publication_date"]
    if source["method"] == "press" and date.fromisoformat(day).strftime("%B %d, %Y").replace(" 0"," ") not in body:
        raise ValueError("Release date could not be confirmed")
    kind = {"Rule":"Final rule","Proposed Rule":"Proposed rule","Notice":"Regulatory notice"}.get(row.get("type"))
    if source["method"] in ("interpretation","directive"):
        kind = "Guidance" if source["method"] == "interpretation" else "Enforcement directive"
    if not kind and re.search("safety alert|safety advisory",title,re.I):
        kind = "Safety advisory"
    if not kind and re.search("cites|penalties|cited",title,re.I):
        kind = "Enforcement action"
    detail = evidence.get(url)
    if COURT.search(title):
        if not detail or detail["date"] != day or detail["title"] != title or detail["proof"] not in body:
            raise ValueError("Verify court disposition and any stay against the order")
        kind = "Court ruling"
    if not kind:
        return None
    category = 4 if re.search("motor vehicle|fleet|work zone|hours of service",title,re.I) else 2 if re.search("pipeline|excavat|utility",title,re.I) else 3 if "electrical" in title.lower() else 0
    summary = detail["summary"] if detail else f'{source["publisher"]} published a {kind.lower()} concerning {title.rstrip(".")}.'
    item = record(title,url,day,source["publisher"],kind,category,summary,regions=["US"],
                  jurisdiction="U.S. federal",regulatoryWatch=True,regulatoryStatus=kind,priorityRegulation=True)
    if row.get("action"):
        item["status"] = plain(row["action"])
    if detail:
        item.update(standard=detail["standard"],status=detail["status"],relatedSources=[["Court order",detail["order"]]])
    if kind in ("Final rule","Safety advisory","Court ruling","Enforcement directive"):
        item.update(priority="High",significance="Action Required")
    if row.get("document_number"):
        item["document"] = row["document_number"]
        item["officialText"] = official
        code = "; ".join(f'{r["title"]} CFR {r["part"]}' for r in row.get("cfr_references") or [])
        if code:
            item["standard"] = code
        for field,key in (("effective_on","effective"),("comments_close_on","comment")):
            if row.get(field):
                item[key] = date.fromisoformat(row[field]).isoformat()
    return item


def run(data, registry, download, record, stamp, enrich):
    now = datetime.fromisoformat(stamp).astimezone(ZoneInfo("America/New_York"))
    today = now.date()
    checks = data.setdefault("priorityChecks",{})
    weekly = now.weekday() == 6 and data.get("regulatoryAudit") != today.isoformat()
    entries = {item["url"]:item for item in data["articles"]}
    documents = {item["document"]:item for item in entries.values() if item.get("document")}
    for source in registry["priorityRegulatory"]:
        name = source["name"]
        previous = checks.get(name,{})
        check = dict(previous, **source, checkedAt=stamp, count=0, error=None, ok=False)
        checks[name] = check
        start = today - timedelta(days=29 if weekly else 6)
        if previous.get("retryFrom"):
            start = min(start,date.fromisoformat(previous["retryFrom"]))
        if previous.get("lastSuccess"):
            start = min(start,date.fromisoformat(previous["lastSuccess"][:10])-timedelta(days=1))
        try:
            if urlsplit(source["url"]).netloc != source["host"] or not source["url"].startswith("https://"):
                raise ValueError("Unrecognized source endpoint")
            errors = []
            for row in collect(source,start,download):
                day = date.fromisoformat(row["publication_date"])
                if not start <= day <= today:
                    continue
                check["latest"] = max(check.get("latest",""),day.isoformat())
                title = row["title"]
                if not FIELD.search(title) or re.search("information collection|paperwork reduction|extension of approval",title,re.I):
                    continue
                if source["method"]=="press" and not CHANGE.search(title):
                    continue
                try:
                    article = verify(row,source,download,record,registry["regulatoryEvidence"])
                except (OSError,ValueError,KeyError) as error:
                    errors.append(f'{title[:90]} · {error}')
                    continue
                if not article:
                    continue
                check["count"] += 1
                old = entries.get(article["url"]) or documents.get(article.get("document"))
                if old and source["publisher"] == "U.S. Department of Transportation" and old.get("priorityRegulation"):
                    continue
                if old and (old.get("curated") or old.get("featured") or all(old.get(k)==v for k,v in article.items())):
                    continue
                enrich(article)
                if old:
                    old.update(article,updatedAt=stamp)
                else:
                    article["retrievedAt"] = stamp
                    entries[article["url"]] = article
                    if article.get("document"):
                        documents[article["document"]] = article
                check["lastContentAt"] = stamp
            if errors:
                raise ValueError(" | ".join(errors[:3]))
            check.pop("retryFrom",None)
            check.update(ok=True,lastSuccess=stamp)
        except Exception as error:
            check["retryFrom"] = start.isoformat()
            check["error"] = str(error) or type(error).__name__
            print(name,check["error"],file=sys.stderr)
    if weekly:
        data["regulatoryAudit"] = today.isoformat()
    data["articles"] = sorted(entries.values(),key=lambda item:item["date"],reverse=True)
