"""Queue source and record reviews before publishing company-specific research."""
import hashlib
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from long_island import text
from source_reviews import review_state, trusted_endpoint

REGISTRY = Path(__file__).with_name("subcontractor-sources.json")
CATEGORY = "Subcontractor Due Diligence"
FIELDS = "id,date,modified,link,title,content"
STATUSES = {"Allegations", "Charges filed", "Contested citation", "Final agency action",
            "Final findings", "Settlement", "Guilty plea", "Conviction", "Dismissed", "Reversed"}
ISSUES = (
    ("Procurement or payroll fraud", r"procurement fraud|payroll fraud|wage theft|prevailing wage|falsif.{0,25}payroll|contract.{0,35}fraud"),
    ("Insurance or workers’ compensation fraud", r"(?:insurance|workers.? compensation).{0,30}fraud"),
    ("Licensing, permit or debarment", r"licen[cs].{0,40}(?:revok|restrict|suspend)|permit.{0,35}(?:revok|suspend)|debar"),
    ("Jobsite safety enforcement", r"(?:osha|safety).{0,45}(?:citation|penalt|violation|enforcement)"),
    ("Falsified safety records", r"falsif.{0,45}(?:safety|training)|fraudulent (?:safety|training)"),
    ("Defective work and safety hazards", r"defect.{0,75}(?:unsafe|hazard|risk to safety)"),
)
COMPANY_SUFFIX = re.compile(r"\b(?:llc|l\.l\.c\.|corp(?:oration)?|inc(?:orporated)?|ltd|limited|company)\b",re.I)


def load_registry():
    return json.loads(REGISTRY.read_text())


def issue_for(value):
    if not re.search(r"\bsubcontract(?:or|ing)s?\b",value,re.I):
        return None
    if not re.search(r"construction|building|electrical|excavat|jobsite|school renovation|utility|roofing",value,re.I):
        return None
    return next((issue for issue,pattern in ISSUES if re.search(pattern,value,re.I)),None)


def signature(post):
    fields = [post["id"],post["date"],post["modified"],post["link"],
              text(post["title"]["rendered"]),text(post["content"]["rendered"])]
    return hashlib.sha256(json.dumps(fields,ensure_ascii=False).encode()).hexdigest()


def request(source, url, reason, now, scope="existing", **details):
    return dict(category=CATEGORY,website=source["website"],inspectUrl=url,reason=reason,
                flaggedAt=now,scope=scope,**details)


def recorded_decision(name, item, history):
    queue, _ = review_state({name:item},[],{})
    review_id = queue["pending"][0]["id"]
    return next((entry for entry in reversed(history)
                 if entry["id"] == review_id),None)


def candidate_request(source, url, now, reason=None):
    return request(source,url,reason or
        "Check the original agency or court record for the exact company, project, publication date and latest case status. Stage the verified record before approving it.",now,approvalReady=False)


def validate_post(staged, post, source, operating, check_link):
    body = text(post["content"]["rendered"])
    title = text(post["title"]["rendered"])
    publication = post["date"][:10]
    date.fromisoformat(publication)
    date.fromisoformat(staged["verifiedDate"])
    if (staged["publicationDate"] != publication or staged["sha256"] != signature(post) or
            staged["url"] != post["link"] or staged["title"] != title):
        raise ValueError("The official document differs from the staged publication or was amended. Verify the current version.")
    if (staged["jurisdiction"] not in operating or staged["status"] not in STATUSES or
            staged["issue"] not in {label for label,_ in ISSUES} or not issue_for(title+" "+body)):
        raise ValueError("Confirm the operating jurisdiction, qualifying issue and case status.")
    identity = staged["identityEvidence"]
    if (not re.match(re.escape(staged["company"]) + r"\s*[,;(:]",identity,re.I) or
            identity.casefold() not in body.casefold() or staged["evidence"].casefold() not in body.casefold()):
        raise ValueError("The exact company name or supporting project language did not match the official document.")
    if (urlsplit(staged["url"]).scheme != "https" or
            urlsplit(staged["url"]).hostname != urlsplit(source["website"]).hostname or
            check_link(staged["url"]).rstrip("/") != staged["url"].rstrip("/")):
        raise ValueError("Confirm the original publication link and publisher.")
    return dict(staged,title=title,publicationDate=publication,publisher=source["publisher"],
                recordId=str(post["id"]),modified=post["modified"][:10])


def block_unstaged_subcontractor(article, context, now):
    subject = " ".join([article["title"],article["summary"],context])
    if not (COMPANY_SUFFIX.search(subject) and issue_for(subject)):
        return None
    url = article["url"]
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.netloc:
        return None
    key = CATEGORY + " · intake " + hashlib.sha256(url.encode()).hexdigest()[:12]
    return key,candidate_request({"website":f"https://{parts.netloc}/"},url,now)


def collect(download, check_link, history, profile, now, today, config=None, *, publisher_registry=None, prior_articles=()):
    config = config if config is not None else load_registry()
    operating = set(profile["primaryRegions"]) - {"US"}
    # Roll back one calendar year, including February 29 in a leap year.
    cutoff = today.replace(year=today.year-1,day=28 if (today.month,today.day)==(2,29) else today.day).isoformat()
    keyed = {}
    requests = {}
    checks = []
    for source_id,source in config["sources"].items():
        publisher = source["publisher"]
        name = CATEGORY + " · " + publisher
        source_review = request(source,source["endpoint"],
            "Verify the publisher, official endpoint, jurisdiction and original record links before enabling this source.",now,"new")
        registry = publisher_registry or {}
        if name in registry.get("manualChecks", {}):
            continue
        trusted = trusted_endpoint(registry, name, source["website"], source["endpoint"], history)
        if not trusted:
            requests[name] = source_review
        source_decision = recorded_decision(name,source_review,history)
        if not trusted and (not source_decision or source_decision["decision"] != "approve"):
            continue
        staged = [item for item in config["records"] if item["source"] == source_id]
        newest = {}
        for item in sorted(staged,key=lambda entry: (entry["publicationDate"],entry["verifiedDate"])):
            newest[(item["matterId"],item["company"].casefold())] = item
        records = {}
        check = dict(name=name,url=source["endpoint"],website=source["website"],coverage=CATEGORY,
                     classification="Official Authority",method="Publisher WordPress API",checkedAt=now)

        def log_failure(error, outcome):
            check.pop("lastSuccess", None)
            check.update(ok=False,outcome=outcome,error=str(error))
            print(f"{name}: {outcome}: {error}", file=sys.stderr)

        try:
            query = urlencode({"search":"subcontractor","per_page":50,"_fields":FIELDS})
            listing = json.loads(download(source["endpoint"]+"?"+query,timeout=12,retry_delays=()))
            if not isinstance(listing,list):
                raise ValueError("Unexpected publisher response")
            records = {str(post["id"]):post for post in listing}
            check.update(ok=True,lastSuccess=now,outcome="no-updates",discovered=len(records))
        except OSError as error:
            log_failure(error, "fetch-failed")
        except (ValueError,KeyError,TypeError) as error:
            log_failure(error, "parse-failed")
        checks.append(check)
        blocked = set()
        staged_ids = {str(item["postId"]) for item in staged}
        for item in newest.values():
            url = item["url"]
            post_id = str(item["postId"])
            case = (source_id,item["matterId"],item["company"].casefold())
            key = CATEGORY + " · record " + source_id + "/" + post_id
            try:
                post = records.get(post_id)
                if post is None:
                    post = json.loads(download(source["endpoint"]+"/"+post_id+"?"+urlencode({"_fields":FIELDS}),
                                               timeout=12,retry_delays=()))
                    records[post_id] = post
                verified = validate_post(item,post,source,operating,check_link)
            except (OSError, json.JSONDecodeError) as error:
                # An unavailable or malformed response establishes neither a revision nor a new record.
                log_failure(error,"parse-failed" if isinstance(error, ValueError) else "fetch-failed")
                cached = next((entry for entry in prior_articles if entry["publisher"] == publisher
                               and entry["url"] == url and entry["company"] == item["company"]
                               and entry["matterId"] == item["matterId"]
                               and (entry["publicationDate"] >= cutoff or item.get("activeOrderThrough", "") >= today.isoformat())), None)
                if cached:
                    keyed[case] = cached
                continue
            except (ValueError,KeyError,TypeError) as error:
                blocked.add(case)
                requests[key] = candidate_request(source,url,now,str(error))
                continue
            revision = hashlib.sha256(json.dumps(item,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
            review = request(source,url,
                "Confirm the staged legal name, project, case status and later corrections against the official document. Edition "+revision+".",
                now,approvalReady=True,verifiedDate=item["verifiedDate"],supportingLink=url)
            decision = recorded_decision(key,review,history)
            if not trusted:
                requests[key] = review
            # Trusted publishers still need a staged record that passes every article-level check.
            if ((decision and decision["decision"] == "decline") or (not trusted and not decision)
                    or verified["publicationDate"] > today.isoformat()):
                blocked.add(case)
                continue
            if (verified["publicationDate"] < cutoff and
                    verified.get("activeOrderThrough","") < today.isoformat()):
                continue
            if decision:
                verified["verifiedDate"] = decision["reviewedAt"][:10]
            previous = keyed.get(case)
            if previous is None or (verified["publicationDate"],verified["modified"]) > (previous["publicationDate"],previous["modified"]):
                keyed[case] = verified
        for post_id,post in records.items():
            if post_id in staged_ids:
                continue
            try:
                url = post["link"]
                published = date.fromisoformat(post["date"][:10]).isoformat()
                if (urlsplit(url).scheme != "https" or urlsplit(url).hostname != urlsplit(source["website"]).hostname or
                        not cutoff <= published <= today.isoformat()):
                    continue
                subject = text(post["title"]["rendered"]+" "+post["content"]["rendered"])
            except (KeyError,TypeError,ValueError) as error:
                log_failure(error,"parse-failed")
                continue
            if not issue_for(subject):
                continue
            key = CATEGORY + " · record " + source_id + "/" + post_id
            requests[key] = candidate_request(source,url,now)
        for case in blocked:
            keyed.pop(case,None)
    articles = sorted(keyed.values(),key=lambda item:(item["jurisdiction"] not in {"LI","NYC","VI","STT","STX"},
                                                      -date.fromisoformat(item["publicationDate"]).toordinal()))
    private = {"sha256","evidence","identityEvidence","source","activeOrderThrough"}
    return [{key:value for key,value in item.items() if key not in private} for item in articles],requests,checks
