"""Collect public, citywide NYC DOB notices and conservative compliance dates."""
import hashlib
import re
import subprocess
from datetime import date, datetime, timedelta
from html import unescape
from zoneinfo import ZoneInfo
from urllib.parse import quote, urljoin, urlsplit

ROOT = "https://www.nyc.gov"
BASE = ROOT + "/site/buildings/"
SOURCES = {
    "Buildings Bulletins and Construction Advisories": BASE + "codes/building-bulletins.page",
    "DOB Service Updates": BASE + "dob/service-updates.page",
    "Buildings News and Enforcement Bulletins": BASE + "dob/news-media.page",
    "DOB Weather Advisories": BASE + "dob/sign-up-for-weather-advisories.page",
}
WEATHER = BASE + "dob/weather-advisories.page"
DAY = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+20\d{2}"
MONTH_DAY = DAY.rsplit(",",1)[0]
ANCHOR = r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>'
AREAS = [
    (r"excavat|trench|wetland|erosion|pavement|foundation|underpin|stormwater", "Civil and excavation",
     "Review the affected site and filing requirements before advancing civil work."),
    (r"electric|high.voltage", "Electrical work",
     "Have the electrical lead check the work or filing against the published DOB requirements."),
    (r"crane|hoist|derrick", "Cranes and hoists",
     "Have the lifting supervisor review the notice before scheduling affected lifting or equipment work."),
    (r"site safety|construction safety|sidewalk shed|cold.form|demolition|superintendent|scaffold", "Site safety",
     "Review the affected site-safety controls with the superintendent before work."),
    (r"permit|licen[cs]|\bfilings?\b|inspection|dob now", "Permits, filings and inspections",
     "Have the filing or inspection lead check which applications or work the notice covers."),
]
DATE_RULE = re.compile(rf"\b(Starting|Beginning|Effective|On or before|no later than)\s+({DAY})",re.I)


def clean(value):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())


def iso(value):
    return datetime.strptime(clean(value), "%B %d, %Y").date().isoformat()


def official(base, href):
    url = urljoin(base, quote(unescape(href), safe="/:%#?=&+"))
    parts = urlsplit(url)
    return url if parts.scheme == "https" and parts.hostname in {"nyc.gov","www.nyc.gov","www1.nyc.gov"} else None


def links(doc):
    return [(href, clean(title)) for href,title in re.findall(ANCHOR,doc,re.S) if clean(title)]


def find_link(page, endpoint, suffix):
    url = next((official(endpoint,href) for href,_ in links(page) if href.endswith("/" + suffix)), None)
    if not url:
        raise ValueError("The official DOB index link was not found.")
    return url


def get_text(download, url):
    return download(url).decode("utf-8",errors="replace")


def pdf_text(download, url):
    data = download(url,accept="application/pdf")
    if not data.startswith(b"%PDF-"):
        raise ValueError("The official link did not return a PDF.")
    result = subprocess.run(["pdftotext","-layout","-","-"],input=data,capture_output=True,check=True,timeout=15)
    text = result.stdout.decode("utf-8",errors="replace")
    if not text.strip():
        raise ValueError("DOB PDF has no usable text layer.")
    return text, hashlib.sha256(data).hexdigest()


def affected(text):
    return [(name,action) for term,name,action in AREAS if re.search(term,text,re.I)]


def notice(title,url,published,kind,text, **fields):
    work = affected(text)
    if not work:
        return None
    return dict(id=hashlib.sha256(url.encode()).hexdigest()[:16],title=title,url=url,date=published,
                kind=kind,scope="New York City",work=[item[0] for item in work],action=work[0][1],**fields)


def table_notices(page, endpoint, now):
    hits = 0
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>",page,re.S):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>",row,re.S)
        if len(cells) != 4:
            continue
        day = re.search(DAY + r"|\b\d{2}-\d{2}-20\d{2}\b",clean(cells[0]))
        if not day:
            continue
        hits += 1
        published = (datetime.strptime(day[0],"%m-%d-%Y").date().isoformat()
                     if "-" in day[0] else iso(day[0]))
        if date.fromisoformat(published) < now - timedelta(days=380) or published > now.isoformat():
            continue
        # The advisory label column differs from the building bulletin column.
        advisory = "/construction-advisories.page" in endpoint
        status = clean(cells[1])
        if re.search(r"rescinded|superseded by",status,re.I):
            continue
        options = [(u,t) for u,t in links(cells[2] if advisory else cells[1])
                   if u.endswith(".pdf") and (advisory or re.search(r"bb_20\d\d-\d{3}\.pdf$",u))]
        if not options:
            continue
        path,title = options[0]
        url = official(endpoint,path)
        text = clean(cells[-1])
        if not url or not affected(title + " " + text):
            continue
        replaces = [] if advisory else [official(endpoint,href) for href,_ in links(cells[1])
            if href != path and re.search(r"bb_20\d\d-\d{3}\.pdf$",href)] if "supersedes" in status.lower() else []
        n = notice(title,url,published,"Construction advisory" if advisory else "Buildings bulletin",title + " " + text,
                   replaces=[item for item in replaces if item])
        if n:
            yield n
    if not hits:
        raise ValueError("The official bulletin table no longer contains recognizable dated rows.")


def service_items(page):
    matches = re.findall(r'<p>\s*<a href="(/assets/buildings/pdf/[^"]+)">(.*?)</a>\s*<br\s*/?>(.*?)</p>',page,re.S)
    if not matches:
        raise ValueError("The public service index no longer contains recognizable notices.")
    eligible = [(href, clean(title), clean(summary)) for href,title,summary in matches
                if affected(clean(title)) and not re.search(
                    r"damaged license card|cooling tower system registration|ancillary dwelling units",
                    clean(title),re.I)]
    return list(dict.fromkeys(eligible))[:18]


def service_item(download, endpoint, href, title, summary, today):
    url = official(endpoint,href)
    document, digest = pdf_text(download,url)
    first_page = document.split("\f",1)[0]
    # A date printed before SERVICE NOTICE is the issue date, not a date inferred from the index month.
    header = re.search(rf"({DAY})\s+SERVICE NOTICE", first_page,re.I)
    if not header:
        raise ValueError("Confirm the issue date from the public service notice.")
    published = iso(header[1])
    if published > today.isoformat():
        raise ValueError("The published date is in the future; check the posting.")
    text = clean(document)
    n = notice(title,url,published,"Service update",title + " " + summary,contentHash=digest)
    if not n:
        return None
    # Only the first clearly labeled date in the official index lead can be promoted.
    date_ = DATE_RULE.match(summary) or DATE_RULE.search(title)
    if date_ and clean(date_[2]).casefold() in text.casefold():
        n["dateKind"] = "Filing deadline" if date_[1].lower() in {"on or before","no later than"} else "Effective date"
        n["complianceDate"] = iso(date_[2])
    elif date_:
        raise ValueError("The service index date does not match the PDF; verify which date applies.")
    elif re.search(r"\bcoming soon|\bpropos(?:ed|al)|\bwill (?:launch|be required|take effect)",title,re.I):
        n["watch"] = True
        n["watchStatus"] = "Proposed" if re.search(r"\bpropos(?:ed|al)",title,re.I) else "Agency announcement"
    elif re.search(r"\bdeadline|effective date|postponed|extension requests",title,re.I) and not date_:
        raise ValueError("Confirm the specific deadline and scope before calendar publication.")
    if url.endswith("/bisopen_ap-sn.pdf") and n.get("complianceDate"):
        n["action"] = "Check open BIS Options filings for covered license types and submit affected applications in DOB NOW: Licensing."
    if url.endswith("/elecrel-fol-sn.pdf") and n.get("complianceDate"):
        n["action"] = "Track electrical permit expiration and renew in DOB NOW: Build before the permit lapses."
    return n


def weather_item(published, url, page):
    lead = re.search(r"<p[^>]*>([^<]*The New York City area.*?)(?:</p>)",page,re.I | re.S)
    context = clean(lead[1]) if lead else ""
    title = next((clean(raw) for raw in re.findall(r"<strong>(.*?)</strong>",page,re.S)
                  if "DEPARTMENT OF BUILDINGS ADVISES" in clean(raw).upper()),None)
    if not title:
        raise ValueError("The advisory title could not be verified.")
    same_day = re.search(rf"starting[^.]*?({MONTH_DAY}),?\s+and continuing throughout the day", context, re.I)
    end = None
    if same_day:
        end = iso(same_day[1] + ", " + published[:4])
        if not 0 <= (date.fromisoformat(end)-date.fromisoformat(published)).days <= 7:
            end = None
    result = dict(id=hashlib.sha256(url.encode()).hexdigest()[:16],title=title,url=url,date=published,
                  kind="Weather advisory",scope="New York City",work=["Site safety","Cranes and hoists"],
                  action="Secure loose materials and have the crane or hoist supervisor check the published weather precautions.",
                  activeFrom=end,activeThrough=end)
    return result


def collect(download, previous, checked, today=None):
    today = today or datetime.fromisoformat(checked).astimezone(ZoneInfo("America/New_York")).date()
    records = dict((r["url"],r) for r in previous.get("records",[]))
    prior = previous.get("reviewRequests",{})
    reviews, checks = {}, {}
    def flag(name,source,url,reason):
        old = prior.get(name,{})
        reviews[name] = dict(category="NYC DOB Notices",website=source,inspectUrl=url,reason=reason,scope="existing",
                             flaggedAt=old["flaggedAt"] if old.get("reason")==reason and old.get("inspectUrl")==url else checked)

    def save(item):
        if not item or not item["url"]:
            return
        before = records.get(item["url"],{})
        if {k:v for k,v in before.items() if k not in {"updatedAt","superseded"}} != item:
            item["updatedAt"] = checked
        elif before.get("updatedAt"):
            item["updatedAt"] = before["updatedAt"]
        records[item["url"]] = item

    for name,url in SOURCES.items():
        changed = {key: value.get("updatedAt") for key, value in records.items()}
        incomplete = 0
        status = {"name":name,"url":url,"lastChecked":checked}
        before = previous.get("checks",{}).get(name,{})
        status["lastContentAt"] = before.get("lastContentAt")
        status["lastSuccess"] = before.get("lastSuccess")
        try:
            page = get_text(download,url)
            if name.startswith("Buildings Bulletins"):
                for target in ("building-bulletins-current.page","construction-advisories.page"):
                    listing = find_link(page,url,target)
                    for item in table_notices(get_text(download,listing),listing,today):
                        try:
                            _, item["contentHash"] = pdf_text(download,item["url"])
                            save(item)
                        except (OSError,ValueError,subprocess.SubprocessError):
                            incomplete += 1
                            flag("NYC DOB · " + item["title"],url,item["url"],
                                 "Confirm the official bulletin document and its applicability.")
            elif name == "DOB Service Updates":
                for href,title,summary in service_items(page):
                    addr = official(url,href)
                    if not addr:
                        continue
                    try:
                        save(service_item(download,url,href,title,summary,today))
                    except (ValueError,OSError,subprocess.SubprocessError) as error:
                        incomplete += 1
                        if isinstance(error,ValueError) and addr in records:
                            records[addr]["superseded"] = True
                        flag("NYC DOB · " + title,url,addr,str(error))
            elif name.startswith("Buildings News"):
                press = find_link(page,url,"press-releases.page")
                archive = find_link(page,url,"enforcement-action-bulletins.page")
                body = get_text(download,press)
                rows = re.findall(rf"<strong>({DAY})</strong>(?:(?!</li>).)*?<a href=\"(/assets/buildings/pdf/[^\"]+_enforcement_action_bulletin\.pdf)\">([^<]+)</a>",body,re.S)
                if not rows:
                    raise ValueError("The press index did not contain dated enforcement bulletins.")
                for rawday,href,title in re.findall(
                    rf'<li><strong>({DAY})</strong>(?:(?!</li>).)*?<a href="([^"]+)">([^<]+)</a>',body,re.S
                ):
                    title = clean(title)
                    published = iso(rawday)
                    if date.fromisoformat(published) < today - timedelta(days=180):
                        continue
                    if not re.search(r"sidewalk shed design|fraudulent construction safety training|construction safety inspections?|crane inspections?",title,re.I):
                        continue
                    addr = official(press,href)
                    if not addr:
                        continue
                    try:
                        article = clean(get_text(download,addr))
                        if title.casefold() not in article.casefold():
                            raise ValueError("Confirm the official announcement title and applicability.")
                        item = notice(title,addr,published,"Agency announcement",title)
                        if item and "sidewalk shed design" in title.lower():
                            item.update(watch=True,watchStatus="Agency announcement",
                                        action="Have the site-safety and procurement leads monitor DOB’s next steps on the new shed designs before specifying equipment.")
                        save(item)
                    except (OSError,ValueError):
                        incomplete += 1
                        flag("NYC DOB · " + title,url,addr,"Confirm the official announcement title and applicability.")
                for rawday,href,title in rows[:4]:
                    addr = official(press,href)
                    try:
                        document,digest = pdf_text(download,addr)
                        if re.search(r"unsafe high-voltage wiring installed and unsecured electrical",clean(document),re.I):
                            save(dict(id=hashlib.sha256(addr.encode()).hexdigest()[:16],title=clean(title),url=addr,
                                      date=iso(rawday),kind="Enforcement bulletin",scope="New York City",work=["Electrical work","Site safety"],
                                      action="Inspect temporary wiring for proper protection and secure it before energizing or releasing the area.",
                                      lesson=True,contentHash=digest))
                        else:
                            flag("NYC DOB · " + clean(title),url,addr,
                                 "Review the public enforcement bulletin for an applicable field lesson before adding it to the weekly brief.")
                    except (OSError,ValueError,subprocess.SubprocessError):
                        incomplete += 1
                        flag("NYC DOB · " + clean(title),url,addr,"Review the public bulletin; its text could not be verified.")
                for href,title in links(get_text(download,archive)):
                    month = re.search(r"Bulletin:\s*([A-Za-z]+)\s+(20\d{2})",title)
                    file_date = re.search(r"/(\d{2})(\d{2})_enforcement_action_bulletin",href)
                    if not month or not file_date:
                        continue
                    dated = datetime.strptime(month[1]+" "+ month[2],"%B %Y")
                    if dated.date() >= today - timedelta(days=120) and dated.strftime("%m%y") != "".join(file_date.groups()):
                        flag("NYC DOB · "+title,archive,official(archive,href),
                             "DOB’s archive month does not match the linked PDF month; verify the correct bulletin.")
            else:
                if "weather" not in page.lower():
                    raise ValueError("The DOB weather signup page could not be verified.")
                body = get_text(download,WEATHER)
                rows = re.findall(rf'<li>\s*<strong>({DAY})\s*-</strong>\s*<a href="(/site/buildings/dob/pr-weather-advisory-[^"]+)">',body,re.S)
                if not rows:
                    raise ValueError("The public weather archive did not contain dated advisory links.")
                for rawday,href in rows[:4]:
                    issued = iso(rawday)
                    addr = official(WEATHER,href)
                    try:
                        item = weather_item(issued,addr,get_text(download,addr))
                        if not item["activeThrough"] and date.fromisoformat(issued) >= today - timedelta(days=2):
                            flag("NYC DOB weather advisory · "+issued,WEATHER,addr,"Confirm the advisory end time before showing it as urgent.")
                        save(item)
                    except (ValueError,OSError):
                        incomplete += 1
                        flag("NYC DOB weather advisory · "+issued,WEATHER,addr,"Confirm the official alert text and active window.")
            count = sum(value.get("updatedAt") != changed.get(key) for key,value in records.items())
            if incomplete:
                status.update(outcome="Partial check",detail=f"{incomplete} notices could not be verified; see the review queue.")
            else:
                status.update(outcome="Checked · " + ("new or updated verified notices" if count else "no qualifying changes"),
                              lastSuccess=checked)
                if count:
                    status["lastContentAt"] = checked
        except (ValueError,OSError) as error:
            status["outcome"] = "Unavailable"
            status["detail"] = str(error)
            for key, request in prior.items():
                if request.get("website")==url:
                    reviews.setdefault(key,request)
            if isinstance(error,ValueError):
                flag("NYC DOB · "+name,url,url,str(error))
        checks[name] = status
        print(f"NYC DOB {name}: {status['outcome']}" + (f" ({status['detail']})" if "detail" in status else ""),flush=True)
    for item in records.values():
        for url in item.get("replaces",[]):
            if url in records:
                records[url]["superseded"] = True
    return dict(records=sorted(records.values(),key=lambda r:(r["date"],r["title"]),reverse=True),checks=checks,
                reviewRequests=reviews,lastChecked=checked)
