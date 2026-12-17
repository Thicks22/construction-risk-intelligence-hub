"""Collect serious field incidents without inferring dates, outcomes or findings."""
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
import re
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from long_island import locations, text

SUFFOLK = "https://suffolkpd.org/Alerts/Press-Releases"
POLICE = SUFFOLK + "/ArtMID/10029/ArticleID/15765/Man-Killed-in-Trench-Collapse"
NEWS12 = "https://longisland.news12.com/"
LOCAL = NEWS12 + "worker-killed-in-trench-collapse-while-working-on-sewer-line-in-kings-park"
LOCAL_DATED = NEWS12 + "2026/12/15/" + LOCAL.rsplit("/",1)[1]
GREATER = "https://greaterlongisland.com/kings-park-trench-collapse-mastic-man-killed/"
SOURCES = (
    ("Suffolk County Police", SUFFOLK, SUFFOLK + "/ctl/rss/mid/10029", "Official Authority", ("LI","NY","SUFFOLK")),
    ("Nassau County Police", "https://www.pdcn.org/CivicAlerts.aspx", "https://www.pdcn.org/RSSFeed.aspx?ModID=1", "Official Authority", ("LI","NY","NASSAU")),
    ("News 12 Long Island", NEWS12, NEWS12, "Local reporting", ("LI","NY")),
    ("Greater Long Island", "https://greaterlongisland.com/", "https://greaterlongisland.com/feed/", "Local reporting", ("LI","NY")),
    ("U.S. Virgin Islands Police", "https://vipd.vi.gov/news/", "https://vipd.vi.gov/news/feed/", "Official Authority", ("VI",)),
    ("U.S. Department of Labor · OSHA incident follow-up", "https://www.osha.gov/news/newsreleases", "https://www.osha.gov/news/newsreleases.xml", "Official Authority", ()),
)
HAZARDS = (
    (r"trench|cave[- ]in|excavation collapse","Trenching & Excavation",2),
    (r"electrocut|electric(?:al)? (?:contact|shock)|energized line|power line","Electrical Contact",3),
    (r"utility strike|struck (?:a |an )?(?:gas|water|utility) (?:line|main)|gas line (?:strike|ruptur)","Utility Strikes",2),
    (r"crane|rigging|hoist","Crane & Rigging",1),
    (r"roll(?:ed|s)? over|rollover|overturned","Equipment Rollover",1),
    (r"fell|falls?|falling","Falls",1),
    (r"caught[- ]between|pinned|crushed|entrap","Caught Between",1),
    (r"struck[- ]by|struck by|hit by|run over|backed over","Struck By",1),
    (r"work[- ]zone|roadwork zone","Work-Zone Crashes",4),
)
CONTEXT = re.compile(r"worker|crew|construction|contractor|utility|sewer[- ]line|jobsite|roadwork|work[- ]zone|excavat|plumb",re.I)
FATAL = re.compile(r"\b(?:killed|died|dead|fatally|fatalit\w*|fatal)\b",re.I)
SERIOUS = re.compile(r"critically injured|serious(?:ly)? injur|life[- ]threatening|hospitali[sz]ed",re.I)
RESCUE = re.compile(r"\b(?:rescu\w*|trapped)\b",re.I)
LEGAL = re.compile(r"lawsuit|alleg(?:e[ds]?|ations?)|cit(?:ed|ation)|final (?:report|findings?)",re.I)
MONTH = r"January|February|March|April|May|June|July|August|September|October|November|December"


def candidate(headline, description):
    body = headline + " " + description
    hazard = next(((label,category) for pattern,label,category in HAZARDS if re.search(pattern,body,re.I)),None)
    if not hazard or not (CONTEXT.search(body) or hazard[0] == "Trenching & Excavation"):
        return None
    if LEGAL.search(headline):
        severity = "Documented follow-up"
    elif FATAL.search(body):
        severity = "Fatality reported"
    elif SERIOUS.search(body):
        severity = "Serious injury reported"
    elif RESCUE.search(body):
        severity = "Rescue reported"
    else:
        return None
    return *hazard,severity


def incident_day(headline, description, published):
    body = headline + " " + description
    match = re.search(r"\b(" + MONTH + r")\s+(\d{1,2}),?\s+(20\d\d)\b",body,re.I)
    if match:
        try:
            return datetime.strptime(" ".join(match.groups()),"%B %d %Y").date().isoformat()
        except ValueError:
            return None
    if re.search(r"\bthis (?:morning|afternoon|evening)\b|\bearlier today\b",body,re.I):
        return published


def incident_place(headline, description, scope, regions_for):
    context = headline + " " + description
    counties,places = locations(headline)
    if re.search(r"\bKings Park\b",context,re.I):
        return "Kings Park, Suffolk County, Long Island", ["LI","SUFFOLK","NY"]
    regions = list(dict.fromkeys([*scope,*counties,*regions_for(headline,description)]))
    if places:
        return ", ".join(places + [c.title()+" County" for c in counties]),regions
    town = re.search(r"\b(?:collapse|crash|incident|work|rescued|injured|killed) in ([A-Z][a-z]+(?: [A-Z][a-z]+){0,2})(?=[.,;]|$| after| while| on\b| this\b)",context)
    if town and any(code not in {"US","NY"} for code in regions):
        county = next((c.title()+" County" for c in regions if c in {"NASSAU","SUFFOLK"}),None)
        return ", ".join(dict.fromkeys(filter(None,[town[1],county]))),regions
    return None,regions


def feed_rows(download, name, website, endpoint):
    raw = download(endpoint)
    if name != "News 12 Long Island":
        channel = ET.fromstring(raw).find("channel")
        if channel is None or not channel.findall("item"):
            raise ValueError("No RSS items returned")
        for item in channel.findall("item"):
            try:
                zone = ZoneInfo("America/St_Thomas" if name == "U.S. Virgin Islands Police" else "America/New_York")
                issued = parsedate_to_datetime(item.findtext("pubDate",""))
                published = issued.astimezone(zone).date().isoformat() if issued.tzinfo else issued.date().isoformat()
            except (ValueError,TypeError,OverflowError):
                continue
            yield text(item.findtext("title","")),text(item.findtext("description","")),item.findtext("link","").split("?",1)[0],published
        return
    page = raw.decode(errors="replace")
    links = list(dict.fromkeys(re.findall(r'href="(/(?:20\d\d/\d\d/\d\d/)?[-a-z0-9]+)"',page)))
    if not links:
        raise ValueError("No News 12 article paths returned")
    for path in (path for path in links if candidate(path.replace("-"," "),"")):
        url = urljoin(website,path)
        story = download(url).decode(errors="replace")
        published = re.search(r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})',story)
        title = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"',story,re.I)
        description = re.search(r'<meta[^>]+property="og:description"[^>]+content="([^"]+)"',story,re.I)
        if not published:
            published = re.search(r'rel="canonical"[^>]*href="https://longisland\.news12\.com/(20\d\d/\d\d/\d\d)/',story)
        if not published:
            published = re.search(r'^/(20\d\d/\d\d/\d\d)/',path)
        if published and title:
            yield text(title[1]),text(description[1]) if description else "",url,published[1].replace("/","-")


def kings_park(record):
    item = record("Worker dies in Kings Park trench collapse",POLICE,"2026-12-15","Suffolk County Police",
        "Incident report",2,
        "Suffolk County Police said a worker died after a trench collapsed during sewer-line work on Main Street in Kings Park. The department is investigating and said OSHA was notified.",
        caseStudy=True,curated=True,priority="High",status="Police investigation ongoing · OSHA notified",
        incidentDate="2026-12-15",incidentHazard="Trenching & Excavation",incidentOutcome="One worker died",
        incidentPlace="Kings Park, Suffolk County, Long Island",incidentSevere=True,incidentPrimary=True,
        regions=["LI","SUFFOLK","NY"],localPlaces=["Kings Park","Suffolk County","Long Island"],
        relatedSources=[["News 12 Long Island coverage",LOCAL],["Greater Long Island coverage",GREATER]],
        alternateUrls=[LOCAL,LOCAL_DATED,GREATER])
    item["impact"] = "Field takeaway · Have the competent person inspect the excavation and verify cave-in protection before anyone enters."
    return item


def collect(download, record, regions_for, previous, today, now, reviews):
    records = [kings_park(record)]
    checks = []
    for name,website,url,classification,scope in SOURCES:
        check = {"name":name,"website":website,"url":url,"classification":classification,"coverage":"Industry Incident Watch",
                 "method":"Publisher headlines and article metadata" if name == "News 12 Long Island" else "RSS",
                 "checkedAt":now,"lastSuccess":previous.get(name,{}).get("lastSuccess"),"discovered":0,"added":0,"updated":0,"duplicates":0,"excluded":0}
        try:
            for headline,description,original,published in feed_rows(download,name,website,url):
                check["discovered"] += 1
                hosts = {"www.osha.gov","www.dol.gov"} if name.startswith("U.S. Department of Labor") else {urlsplit(website).hostname}
                if (urlsplit(original).scheme != "https" or urlsplit(original).hostname not in hosts or
                        not (today - timedelta(days=30) <= date.fromisoformat(published) <= today)):
                    continue
                if original in {POLICE,LOCAL,LOCAL_DATED,GREATER}:
                    check["duplicates"] += 1
                    continue
                match = candidate(headline,description)
                if not match:
                    check["excluded"] += 1
                    continue
                hazard,category,severity = match
                place,regions = incident_place(headline,description,scope,regions_for)
                operating = any(code not in {"US","NY"} for code in regions)
                day = incident_day(headline,description,published)
                if not operating and not scope:
                    continue
                if not (place and day):
                    key = "Incident Watch · " + headline[:170]
                    reviews[key] = {"category":"Industry Incident Watch","website":website,"inspectUrl":original,
                        "reason":"Confirm the incident date, location, outcome and any attributed investigation or legal status against the original publication.",
                        "scope":"existing","flaggedAt":previous.get(name,{}).get("checkedAt",now)}
                    continue
                if day > today.isoformat():
                    continue
                data = download(original)
                if not data or not re.search(rb"<(?:html|body)\b",data[:65536],re.I):
                    continue
                status = "Investigation reported as ongoing" if re.search(r"investigat",description,re.I) else "Investigation status not stated in the source summary"
                kind = "Incident report"
                if severity == "Documented follow-up":
                    if re.search(r"final (?:report|findings?)",headline,re.I) and classification == "Official Authority":
                        kind = "Final findings"
                    elif re.search(r"cit(?:ed|ation)",headline,re.I) and classification == "Official Authority":
                        kind = "Agency citation"
                    else:
                        kind = "Reported allegations"
                    status = kind + " · attributed to " + name
                check["added"] += 1
                records.append(record(headline,original,published,name,kind,category,
                    f"{name} reported a {hazard.lower()} incident in {place}. {severity}.",
                    caseStudy=True,priority="High",status=status,incidentDate=day,incidentHazard=hazard,
                    incidentOutcome=severity,incidentPlace=place,
                    incidentSevere=severity in {"Fatality reported","Serious injury reported"},incidentPrimary=classification=="Official Authority",
                    regions=regions,localPlaces=[place]))
            check.update(ok=True,lastSuccess=now,outcome="updated" if check["added"] else "no-updates",collected=check["added"])
        except (OSError, ValueError, ET.ParseError) as error:
            check.update(ok=False,outcome="fetch-failed" if isinstance(error,OSError) else "parse-failed",error=str(error))
            reviews[name+" · incident coverage"] = {"category":"Industry Incident Watch","website":website,"inspectUrl":url,
                 "reason":"Verify the public incident endpoint and access from the scheduled runner.","scope":"existing","flaggedAt":now}
        checks.append(check)
    return records,checks
