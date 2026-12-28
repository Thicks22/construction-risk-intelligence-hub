"""Independent official regulatory checks sharing the Hub archive."""
import json
import re
import sys
from datetime import date, datetime, timedelta
from html import unescape
from urllib.parse import urlencode, urljoin, urlsplit
from zoneinfo import ZoneInfo
from relevance import acceptance_decision, count_rejection, record_monitoring
from source_reviews import incident_review, review_state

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


def verified_govinfo_alternative(article, source):
    """Return only the GovInfo text already cross-checked by verify().

    The exact edition/document path is intentionally required; no arbitrary
    publisher redirects or other sources qualify for this alternate.
    """
    if source["method"] != "Federal Register API" or not article.get("document"):
        return None
    number = article["document"]
    if not re.fullmatch(r"[0-9A-Za-z-]+", number):
        return None
    day = date.fromisoformat(article["date"])
    expected = f"https://www.govinfo.gov/content/pkg/FR-{day}/html/{number}.htm"
    if article.get("officialText") != expected:
        return None
    return dict(article, url=expected, federalRegisterUrl=article["url"])


def run(data, registry, download, record, stamp, enrich, *, profile, check_link, canonical, history):
    now = datetime.fromisoformat(stamp).astimezone(ZoneInfo("America/New_York"))
    today = now.date()
    checks = data.setdefault("priorityChecks",{})
    last_audit = data.get("regulatoryAudit")
    weekly = not last_audit or (today - date.fromisoformat(last_audit)).days >= 7
    entries = {canonical(item["url"]):item for item in data["articles"]}
    incident_reviews = data.setdefault("incidentReviews", {})
    documents = {item["document"]:item for item in entries.values() if item.get("document")}
    for source in registry["priorityRegulatory"]:
        name = source["name"]
        previous = checks.get(name,{})
        check = dict(previous, **source, checkedAt=stamp, count=0, error=None, ok=False, discovered=0,
                     collected=0, added=0, updated=0, excluded=0, duplicates=0, unverifiedLinks=0,
                     outOfScope=0, rejections={}, officialAlternates=0, tier="hourly regulatory")
        checks[name] = check
        start = today - timedelta(days=profile["acceptance"]["priorityAuditDays"] - 1 if weekly else 6)
        if previous.get("retryFrom"):
            start = min(start,date.fromisoformat(previous["retryFrom"]))
        if previous.get("lastSuccess"):
            start = min(start,date.fromisoformat(previous["lastSuccess"][:10])-timedelta(days=1))
        try:
            last_review = next((item for item in reversed(history) if item["name"] == name), None)
            if last_review and last_review["decision"] == "decline":
                check["error"] = "Source verification declined"
                continue
            if urlsplit(source["url"]).netloc != source["host"] or not source["url"].startswith("https://"):
                raise ValueError("Unrecognized source endpoint")
            errors = []
            for row in collect(source,start,download):
                check["discovered"] += 1
                day = date.fromisoformat(row["publication_date"])
                if not start <= day <= today:
                    check["outOfScope"] += 1
                    continue
                check["latest"] = max(check.get("latest",""),day.isoformat())
                title = row["title"]
                if not FIELD.search(title) or re.search("information collection|paperwork reduction|extension of approval",title,re.I):
                    check["outOfScope"] += 1
                    continue
                if source["method"]=="press" and not CHANGE.search(title):
                    check["outOfScope"] += 1
                    continue
                try:
                    article = verify(row,source,download,record,registry["regulatoryEvidence"])
                except (OSError,ValueError,KeyError) as error:
                    errors.append(f'{title[:90]} · {error}')
                    count_rejection(check,"unverifiedLink")
                    continue
                if not article:
                    check["outOfScope"] += 1
                    continue
                check["count"] += 1
                check["collected"] += 1
                old = entries.get(canonical(article["url"])) or documents.get(article.get("document"))
                if old and source["publisher"] == "U.S. Department of Transportation" and old.get("priorityRegulation"):
                    count_rejection(check,"duplicate")
                    continue
                if old and (old.get("curated") or old.get("featured") or all(old.get(k)==v for k,v in article.items())):
                    count_rejection(check,"duplicate")
                    continue
                enrich(article)
                alternate = verified_govinfo_alternative(article, source)
                # Keep a previously published, verified GovInfo URL stable.
                if old and alternate and old.get("url") == alternate["url"]:
                    article = alternate
                def accept(candidate):
                    # Allow this exact alternate only in the priority lane
                    # after verify() cross-checked the official document. Do
                    # not broaden the regular collector's publisher allowlist.
                    trusted = registry
                    if candidate.get("federalRegisterUrl"):
                        trusted = dict(registry, articlePublisherAliases={
                            **registry.get("articlePublisherAliases", {}),
                            name: [*registry.get("articlePublisherAliases", {}).get(name, []),
                                   "GovInfo · Federal Register"]})
                    return acceptance_decision(candidate, profile, trusted, name,
                        today=today, score=candidate["relevance"], check_link=check_link,
                        canonical=canonical, existing=entries.values(), check_duplicate=not bool(old))
                audit, verified, reason = accept(article)
                if reason == "unverifiedLink" and alternate and article["url"] != alternate["url"]:
                    # The original API detail and official GovInfo text already
                    # matched title/date/document number. Independently validate
                    # the exact official alternate URL through shared acceptance.
                    article = alternate
                    audit, verified, reason = accept(article)
                if reason:
                    count_rejection(check,reason)
                    if reason == "unverifiedLink":
                        errors.append(f'{title[:90]} · Original or official alternate link could not be verified')
                    continue
                article["url"] = verified
                if article.get("federalRegisterUrl"):
                    check["officialAlternates"] += 1
                if old and all(old.get(k) == v for k,v in article.items()):
                    count_rejection(check,"duplicate")
                    continue
                if not old and incident_review(article,"",history,incident_reviews,stamp):
                    count_rejection(check,"manualReview")
                    continue
                if old:
                    old_key = canonical(old["url"])
                    if old_key != canonical(verified) and article.get("federalRegisterUrl"):
                        # Keep the current acceptance publisher consistent with
                        # the new official link, without undoing a human review.
                        if old.get("acceptance", {}).get("decision") == "human-reviewed":
                            audit["decision"] = "human-reviewed"
                        article["acceptance"] = audit
                    old.update(article,updatedAt=stamp)
                    if old_key != canonical(verified):
                        entries.pop(old_key,None)
                        entries[canonical(verified)] = old
                    check["updated"] += 1
                else:
                    if any(request["inspectUrl"] == verified for request in incident_reviews.values()):
                        audit["decision"] = "human-reviewed"
                    article["acceptance"] = audit
                    article["retrievedAt"] = stamp
                    entries[canonical(verified)] = article
                    check["added"] += 1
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
    if incident_reviews:
        state, _ = review_state(incident_reviews,history,{})
        previous = data.get("sourceReviews", {})
        pending = [entry for entry in previous.get("pending",[]) if entry["name"] not in incident_reviews]
        data["sourceReviews"] = {"pending":[*pending,*state["pending"]], "history":state["history"]}
    if weekly:
        data["regulatoryAudit"] = today.isoformat()
    record_monitoring(data,checks.values(),stamp,"priority")
    data["articles"] = sorted(entries.values(),key=lambda item:item["date"],reverse=True)
