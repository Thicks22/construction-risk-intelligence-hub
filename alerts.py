"""Isolated official alert feed. Only allow-listed error messages reach output."""
from datetime import date, datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import unescape
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
CFG = json.loads((ROOT / "site-alerts.json").read_text())
HOME = "https://thicks22.github.io/construction-risk-intelligence-hub/"
FR = "https://www.federalregister.gov/api/v1/documents.json"
HEADERS = {"User-Agent": f"HG-Hub-Alerts/1.0 (+{HOME})"}
ATOM = "http://www.w3.org/2005/Atom"
ET.register_namespace("", ATOM)


def read(url):
    with urlopen(Request(url, headers=HEADERS), timeout=20) as response:
        if urlsplit(response.url).netloc != urlsplit(url).netloc or not response.url.startswith("https://"):
            raise ValueError
        return response.read()


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text or "")).split())


def item(uid, agency, kind, title, day, url, summary, deadlines=None):
    result = dict(id=uid, agency=agency, type=kind, title=clean(title),
                  date=date.fromisoformat(day).isoformat(), url=url, deadlines=deadlines or {})
    if not result["title"]:
        raise ValueError
    abstract = clean(summary)
    if abstract and abstract != result["title"]:
        result["summary"] = abstract if len(abstract) <= 320 else abstract[:317].rsplit(" ", 1)[0] + "…"
    if agency in CFG["tags"]:
        result["tag"] = CFG["tags"][agency]
    return result


def classify(row):
    slugs = {a.get("slug") for a in row["agencies"]}
    agency = next((v for k,v in CFG["agencies"].items() if k in slugs), None)
    kind = CFG["types"].get(row["type"])
    if not agency or not kind:
        return None
    text = clean(row["title"] + " " + (row.get("abstract") or ""))
    dates = {k: date.fromisoformat(row[f]).isoformat() for k,f in
             (("effective","effective_on"), ("comment","comments_close_on")) if row.get(f)}
    match = re.search(CFG["compliance"], text, re.I)
    if match:
        dates["compliance"] = datetime.strptime(match[1], "%B %d, %Y").date().isoformat()
    comments = re.search(CFG["comments"], text, re.I)
    if agency != "MSHA":
        if agency == "DOL" and not re.search(CFG["employer"], text, re.I):
            return None
        if row["type"] == "Notice" and not (dates or comments or
                (agency == "OSHA" and re.search(CFG["notice"], text, re.I))):
            return None
    if comments and row["type"] == "Notice":
        kind = "Comment period"
    url = row["html_url"]
    number = row["document_number"]
    if not re.fullmatch(r"https://(?:www\.)?federalregister\.gov/documents/\d{4}/\d{2}/\d{2}/"
                        + re.escape(number) + r"(?:/[^?#]*)?", url):
        raise ValueError
    return item("fr-" + number, agency, kind, row["title"], row["publication_date"],
                url, row.get("abstract"), dates)


def register(slug, start):
    fields = "agencies type title abstract publication_date effective_on comments_close_on html_url document_number"
    for page in range(1, 31):
        query = {"conditions[agencies][]": slug, "conditions[publication_date][gte]": start,
                 "conditions[type][]": ["RULE","PRORULE","NOTICE"], "fields[]": fields.split(),
                 "per_page": 100, "page": page, "order": "newest"}
        data = json.loads(read(FR + "?" + urlencode(query, doseq=True)))
        if data.get("count") == 0 and not data.get("results"):
            return
        if not isinstance(data["results"], list):
            raise ValueError
        for row in data["results"]:
            alert = classify(row)
            if alert:
                yield alert
        if page >= data["total_pages"]:
            return
    raise ValueError


def news(publisher, url):
    root = ET.fromstring(read(url))
    if root.find("channel") is None:
        raise ValueError
    for row in root.findall("channel/item"):
        link = row.findtext("link").strip().replace("http://", "https://", 1)
        prefix = {"OSHA": "https://www.osha.gov/news/newsreleases/",
                  "DOL": "https://www.dol.gov/newsroom/releases/"}[publisher]
        if not link.startswith(prefix) or urlsplit(link).query:
            raise ValueError
        agency = "MSHA" if "/msha/" in link else "OSHA" if "/osha/" in link else publisher
        day = parsedate_to_datetime(row.findtext("pubDate")).date()
        desc = clean(row.findtext("description"))
        if desc in (day.strftime("%B %d, %Y"), day.strftime("%B %d, %Y").replace(" 0", " ")):
            desc = ""
        title = clean(row.findtext("title"))
        identity = day.isoformat() + re.sub(r"[^a-z0-9]", "", title.lower())
        yield item("news-" + sha256(identity.encode()).hexdigest(), agency, CFG["newsType"],
                   title, day.isoformat(), link, desc)


def collect(previous, stamp, today):
    try:
        start = today.replace(year=today.year - 1).isoformat()
    except ValueError:  # February 29
        start = today.replace(year=today.year - 1, day=28).isoformat()
    entries = {a["id"]:a for a in previous.get("alerts", []) if start <= a["date"] <= today.isoformat()}
    checks = previous.get("checks", {})
    def check(name, url, fetch):
        status = checks.setdefault(name, {})
        status.update(checkedAt=stamp, url=url, ok=False, count=0)
        try:
            records = {r["id"]:r for r in fetch() if start <= r["date"] <= today.isoformat()}
            if any(entries.get(k) != v for k,v in records.items()):
                status["lastContentAt"] = stamp
            entries.update(records)
            status.update(ok=True, lastSuccess=stamp, count=len(records), error=None)
        except Exception as exc:
            error = f"HTTP {exc.code} request failed" if isinstance(exc, HTTPError) else (
                "Connection failed" if isinstance(exc, OSError) else "Invalid response")
            status.update(lastFailure=stamp, error=error, lastError=error)
            print(name, error)

    for slug, agency in CFG["agencies"].items():
        name = "Federal Register · " + agency
        last = checks.get(name, {}).get("lastSuccess")
        since = max(start, (date.fromisoformat(last[:10]) - timedelta(days=7)).isoformat()) if last else start
        check(name, "https://www.federalregister.gov/agencies/" + slug, lambda: register(slug, since))
    for agency, url in CFG["news"].items():
        check(agency + " news", url, lambda: news(agency, url))

    # Both DOL v4 OpenAPI contracts specify query authentication only.
    # Fail closed. Do not send a secret via an undocumented header or URL.
    reason = "not configured"
    if "DOL_API_KEY" in os.environ and os.environ["DOL_API_KEY"]:
        reason = "Disabled · DOL documents query authentication only"
    checks["OSHA enforcement"] = dict(ok=None, error=reason,
        url="https://dataportal.dol.gov/datasets/" + str(CFG["enforcement"]["inspection"]))
    return dict(checks=checks, updated=stamp,
                alerts=sorted(entries.values(), key=lambda a:(a["date"], a["id"]), reverse=True))


def atom(data):
    def add(parent, tag, text=None, **attrs):
        node = ET.SubElement(parent, "{" + ATOM + "}" + tag, attrs)
        node.text = text
        return node
    feed = ET.Element("{" + ATOM + "}feed")
    add(feed, "title", "Official OSHA & DOL Alerts")
    add(feed, "id", HOME + "alerts.xml")
    add(feed, "link", rel="self", href=HOME + "alerts.xml")
    add(feed, "updated", data["updated"])
    add(add(feed, "author"), "name", "HG Construction Risk Intelligence Hub")
    for alert in data["alerts"]:
        entry = add(feed, "entry")
        add(entry, "id", HOME + "alerts.xml#" + alert["id"])
        add(entry, "title", alert["title"])
        add(entry, "updated", alert["date"] + "T00:00:00Z")
        add(entry, "link", href=alert["url"])
        add(entry, "category", term=alert["agency"])
        if alert.get("summary"):
            add(entry, "summary", alert["summary"])
    return ET.tostring(feed, encoding="utf-8", xml_declaration=True)


def notifications(state, alerts, enabled, send):
    seen = set(state.get("seen", []))
    for alert in alerts:
        uid = alert["id"]
        if enabled and "seen" in state and uid not in seen:
            try:
                send(alert)
            except Exception:
                print("GitHub Issues · notification failed")
                continue
        seen.add(uid)
    return {"seen": sorted(seen)}


def issue(alert):
    body = "\n\n".join(filter(None, (alert["agency"], alert["date"], alert["url"], alert.get("summary"))))
    url = "https://api.github.com/repos/Thicks22/construction-risk-intelligence-hub/issues"
    request = Request(url, json.dumps(dict(title=alert["title"], body=body, labels=["alert"])).encode(),
                      {**HEADERS, "Authorization":"Bearer " + os.environ["GITHUB_TOKEN"],
                       "Content-Type":"application/json"})
    with urlopen(request, timeout=15):
        pass


def main():
    def load(name):
        path = SITE / name
        return json.loads(path.read_text()) if path.exists() else {}
    now = datetime.now(timezone.utc)
    data = collect(load("alerts.json"), now.isoformat(timespec="seconds"),
                   now.astimezone(ZoneInfo("America/New_York")).date())
    # Fail closed before publishing unexpected credential-shaped source content.
    raw = json.dumps(data)
    if re.search(r"(?i)[?&]x-api-key=", raw):
        raise ValueError
    for token in re.findall(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])", raw):
        if all(re.search(pattern,token) for pattern in ("[a-z]", "[A-Z]", "[0-9]")):
            raise ValueError
    xml = atom(data)
    ET.fromstring(xml)
    state = notifications(load("alerts-state.json"), data["alerts"], CFG["issues"], issue)
    for name, value in (("alerts.json",data), ("alerts-state.json",state), ("alerts.xml",xml)):
        temp = ROOT / (name + ".tmp")
        temp.write_bytes(value if isinstance(value,bytes) else (json.dumps(value, indent=2) + "\n").encode())
        temp.replace(SITE / name)
    print("Official alerts", len(data["alerts"]))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("Official alerts · generation failed")
        raise SystemExit(1) from None
