"""Official Long Island snapshots and dated infrastructure notices."""
import json
import re
from datetime import datetime, timezone
from html import unescape
from urllib.parse import urljoin, urlsplit

PSEG = "https://www.psegliny.com/newsroom"
SCWA = "https://www.scwa.com/news/"
NWS = "https://api.weather.gov/alerts/active?zone=NYZ176,NYZ177,NYZ078,NYZ079,NYZ080,NYZ081"
NWS_HISTORY = "https://api.weather.gov/alerts?zone=NYZ176&limit=5"
NASSAU = ("Hewlett", "East Rockaway", "Lynbrook", "Oceanside", "Lake Success",
          "Malverne", "Freeport", "Hempstead", "Massapequa", "Glen Cove", "Port Washington", "New Hyde Park")
SUFFOLK = ("Southold", "North Fork", "Riverhead", "Huntington", "Brookhaven", "Islip",
           "Smithtown", "Babylon", "Southampton", "East Hampton", "Shelter Island",
           "Greenport", "Hauppauge", "Montauk", "Patchogue", "Sag Harbor", "Yaphank")
ZONES = {"NYZ176":"NASSAU", "NYZ177":"NASSAU", "NYZ078":"SUFFOLK",
         "NYZ079":"SUFFOLK", "NYZ080":"SUFFOLK", "NYZ081":"SUFFOLK"}


def text(markup):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def locations(value):
    places = []
    counties = []
    for county, names in (("NASSAU", NASSAU), ("SUFFOLK", SUFFOLK)):
        matched = [name for name in names if re.search(r"\b" + re.escape(name) + r"\b", value, re.I)]
        if matched or re.search(r"\b" + county + r" County\b", value, re.I):
            counties.append(county)
            places.extend(matched)
    return counties, places


def releases(download, record, source_start, publisher):
    electrical = publisher == "PSEG Long Island"
    index = PSEG if electrical else SCWA
    page = download(index).decode("utf-8", errors="replace")
    if electrical:
        pattern = (r'<a href="(https://www\.psegliny\.com/en/Newsroom/\d{4}/[^"]+)" class="link-white">\s*'
                   r'<p class="h4c">(.+?)</p>\s*<span class="h7d text-uppercase">([^<]+)</span>')
        topic = r"circuit|substation|distribution (?:line|grid)|storm.hardening|transmission line"
    else:
        pattern = (r'<a id="[^"]+_hypHeadline" href="(/[^"]+/)">(.+?)</a>\s*</h2>\s*'
                   r'<span id="[^"]+_spanPostDate"[^>]*>([^<]+)</span>')
        topic = r"(?:water main|treatment|pump station|booster station|water infrastructure).*(?:project|construct|install|replace|upgrade)|(?:project|construct|install|replace|upgrade).*water main"
    rows = re.findall(pattern,page,re.S)
    if not rows:
        raise ValueError("No dated official infrastructure releases found")
    for path, headline, day in rows:
        title = text(headline)
        published = datetime.strptime(text(day),"%B %d, %Y" if electrical else "%b %d, %Y").date()
        if not re.search(topic,title,re.I) or published < source_start(30):
            continue
        counties, places = locations(title if electrical else title.removeprefix("Suffolk County Water Authority"))
        if not counties:
            continue
        place = ", ".join(places or [county.title() + " County" for county in counties])
        if electrical:
            summary = "PSEG Long Island announced distribution reliability work in " + place + ". See the original notice for affected streets and the planned work window."
        else:
            summary = "Suffolk County Water Authority published a water infrastructure project update for " + place + ". See the original for the project phase, permit conditions and expected construction timing."
        yield record(title,urljoin(index,path),published.isoformat(),publisher,"Project announcement",3 if electrical else 2,
                     summary, regions=["LI","NY",*counties], localPlaces=places,
                     status="Announced project · check the original notice for field impacts",
                     _context="electrical distribution line work" if electrical else "water main and underground utility construction")


def weather(download, record, url=NWS, *, active=True):
    document = json.loads(download(url, accept="application/geo+json"))
    if document.get("type") != "FeatureCollection" or not isinstance(document.get("features"), list):
        raise ValueError("Unexpected NWS alert response")
    now = datetime.now(timezone.utc)
    for feature in document["features"]:
        item = feature["properties"]
        counties = sorted({ZONES[zone] for zone in item.get("geocode", {}).get("UGC", []) if zone in ZONES})
        if not counties or item.get("senderName") != "NWS Upton NY" or item.get("status") != "Actual" or item.get("messageType") == "Cancel":
            continue
        expiry = datetime.fromisoformat(item["expires"])
        if active and expiry <= now:
            continue
        original = feature["id"]
        parts = urlsplit(original)
        if parts.scheme != "https" or parts.hostname != "api.weather.gov" or not parts.path.startswith("/alerts/urn:"):
            raise ValueError("Unexpected NWS alert link")
        labels = ", ".join(county.title() for county in counties)
        yield record(item["event"] + " · " + labels, original, item["sent"][:10],"NWS New York/Upton","Weather alert",1,
                     "The National Weather Service issued this alert for " + labels + " forecast zones. Check the original for affected areas and timing.",
                     regions=["LI","NY",*counties], expires=item["expires"], weatherAlert=True,
                     status="Alert captured during the Hub’s daily check")
