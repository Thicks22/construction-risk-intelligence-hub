"""NYSDOT WZDx 4.1 via the USDOT feed registry (69qe-yiui)."""
import base64
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

OUTPUT = Path(__file__).parent / "site/work-zones-live.json"
ENDPOINT = "https://nysdot.carsprogram.org/carsapi_v1/api/wzdx"
SOURCE = "https://511ny.org/"
NY = ZoneInfo("America/New_York")
MAX_AGE = timedelta(days=30)
MAX_BYTES = 2_000_000
# County names from NY Open Data 8wqk-8put. Only explicit county references.
COUNTIES = ['Albany', 'Allegany', 'Bronx', 'Broome', 'Cattaraugus', 'Cayuga', 'Chautauqua', 'Chemung', 'Chenango', 'Clinton', 'Columbia', 'Cortland', 'Delaware', 'Dutchess', 'Erie', 'Essex', 'Franklin', 'Fulton', 'Genesee', 'Greene', 'Hamilton', 'Herkimer', 'Jefferson', 'Kings', 'Lewis', 'Livingston', 'Madison', 'Monroe', 'Montgomery', 'Nassau', 'New York', 'Niagara', 'Oneida', 'Onondaga', 'Ontario', 'Orange', 'Orleans', 'Oswego', 'Otsego', 'Putnam', 'Queens', 'Rensselaer', 'Richmond', 'Rockland', 'Saratoga', 'Schenectady', 'Schoharie', 'Schuyler', 'Seneca', 'St. Lawrence', 'Steuben', 'Suffolk', 'Sullivan', 'Tioga', 'Tompkins', 'Ulster', 'Warren', 'Washington', 'Wayne', 'Westchester', 'Wyoming', 'Yates']


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request_feed(secret):
    # The registered provider challenges with Basic realm CARS API.
    # Do not send a legacy API token to a different host or guess a query parameter.
    if os.environ.get("NY511_CARS_APPROVED") != "true" or not all(secret.partition(":")[::2]):
        return None, "511NY · approved CARS credentials required"
    try:
        auth = base64.b64encode(secret.encode()).decode()
        req = Request(ENDPOINT, headers={
            "User-Agent": "HG-Hub-WorkZones/1.0 (+https://thicks22.github.io/construction-risk-intelligence-hub/)",
            "Authorization": "Basic " + auth})
        with build_opener(NoRedirect()).open(req, timeout=25) as res:
            payload = res.read(24_000_001)
        if len(payload) > 24_000_000:
            return None, "511NY · response too large"
        if any(v in payload for v in (secret.encode(),auth.encode(),secret.partition(":")[2].encode())):
            return None, "511NY · unexpected response"
        return json.loads(payload), None
    except HTTPError as exc:
        return None, f"511NY · HTTP {int(exc.code)} request failed"
    except Exception:
        return None, "511NY · request or response failed"


def instant(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError
    return t.astimezone(timezone.utc)


def geometry(g):
    # Keep source vertices, remove elevation and consecutive duplicates only.
    if g["type"] not in ("LineString", "MultiPoint"):
        raise ValueError
    points = []
    for xy in g["coordinates"]:
        x,y = xy[:2]
        if not (-79.77 <= x <= -71.85 and 40.47 <= y <= 45.02):
            raise ValueError
        if not points or points[-1] != [x,y]:
            points.append([x,y])
    if len(points) < 2:
        raise ValueError
    return dict(type=g["type"],coordinates=points)


def event(row, now):
    p = row["properties"]
    core = p["core_details"]
    if core["event_type"] != "work-zone":
        return None
    start,end,updated = map(instant,(p["start_date"],p["end_date"],core["update_date"]))
    if end < start or end < now-timedelta(days=1) or not now-MAX_AGE <= updated <= now+timedelta(minutes=5):
        return None
    roads = core["road_names"]
    if not isinstance(roads,list) or not roads or not all(isinstance(r,str) and r.strip() for r in roads):
        raise ValueError
    if not isinstance(row["id"],str) or not row["id"].strip():
        raise ValueError
    desc = core.get("description") or core.get("name") or ""
    counties = [c for c in COUNTIES if re.search(r"\b"+re.escape(c)+r" County\b",desc,re.I)]
    direction = core["direction"]
    if direction not in ("northbound","southbound","eastbound","westbound","unknown","undefined"):
        raise ValueError
    lanes = [f"{lane['order']} · {lane['status']}" for lane in p.get("lanes",[])]
    if not isinstance(p["vehicle_impact"],str):
        raise ValueError
    props = dict(layer="live",route=" / ".join(roads),roads=roads,direction=direction.title(),
                 county=counties[0] if len(counties)==1 else "",location=desc,
                 start=start.astimezone(NY).date().isoformat(),end=end.astimezone(NY).date().isoformat(),
                 begins=start.isoformat(),plannedEnd=end.isoformat(),lastUpdated=updated.isoformat(),
                 impact=p["vehicle_impact"], lanes=lanes,source=SOURCE,status="NYSDOT work zone",
                 precision="Agency geometry",confirmed=p.get("is_start_date_verified") is True)
    return dict(type="Feature",id="live-"+row["id"],geometry=geometry(row["geometry"]),properties=props)


def parse(feed, now):
    if feed["type"] != "FeatureCollection" or feed["feed_info"]["version"] != "4.1":
        raise ValueError
    issued = instant(feed["feed_info"]["update_date"])
    if issued > now+timedelta(minutes=5) or issued < now-timedelta(hours=1):
        raise ValueError
    rows = {}
    for row in feed["features"]:
        try:
            feature = event(row,now)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
            continue
        if feature:
            uid = feature["id"]
            if uid not in rows or rows[uid]["properties"]["lastUpdated"] < feature["properties"]["lastUpdated"]:
                rows[uid] = feature
    return issued.isoformat(), [rows[k] for k in sorted(rows)]


def encode(data):
    return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(encode({k:v for k,v in data.items() if k!="generatedAt"})).digest()


def snapshot(old, now):
    stamp = now.isoformat(timespec="seconds")
    meta = dict(old.get("metadata",{}),source=SOURCE,status="unavailable",stale=True)
    cached = dict(metadata=meta,features=old.get("features",[]),generatedAt=stamp)
    secret = os.environ.get("NY511_API_KEY","").strip()
    if not secret:
        meta.update(status="not configured",error="511NY · not configured")
        return cached
    if meta.get("retryAfter") and instant(meta["retryAfter"]) > now:
        return cached
    meta.pop("retryAfter",None)
    try:
        data,error = request_feed(secret)
        if error:
            if "HTTP" in error or "response" in error:
                meta["lastChecked"] = stamp
            if error.startswith(("511NY · HTTP 403","511NY · HTTP 429")):
                meta["retryAfter"] = (now+timedelta(hours=1)).isoformat()
            meta["error"] = error
            return cached
        meta["lastChecked"] = stamp
        issued,rows = parse(data,now)
        if not rows or (meta.get("dataAsOf") and instant(issued)<instant(meta["dataAsOf"])):
            raise ValueError
        fresh = dict(generatedAt=stamp,features=rows,metadata=dict(source=SOURCE,status="verified",
                     lastChecked=stamp,lastSuccess=stamp,dataAsOf=issued,stale=False))
        raw = encode(fresh)
        if len(raw)>MAX_BYTES or any(v in raw for v in (secret.encode(),base64.b64encode(secret.encode()))) or re.search(rb'https?://[^" ]+\?',raw):
            raise ValueError
        # Keep timestamps of the last published check for identical provider editions.
        if old.get("metadata",{}).get("status")=="verified" and meta.get("dataAsOf")==issued and old.get("features")==rows:
            return old
        return fresh
    except Exception:
        meta["error"] = "511NY · invalid, empty, oversized or stale feed"
        return cached


def main():
    old = json.loads(OUTPUT.read_bytes()) if OUTPUT.exists() else {}
    secret = os.environ.get("NY511_API_KEY","").strip()
    if secret:
        # Scan tracked and published files in the only step that can see the secret.
        root = OUTPUT.parent.parent
        paths = {root / p for p in subprocess.check_output(
            ["git","ls-files","-z"],cwd=root,env={k:v for k,v in os.environ.items()
            if k!="NY511_API_KEY"}).decode().split("\0") if p}
        paths.update(OUTPUT.parent.rglob("*"))
        if any(secret.encode() in p.read_bytes() for p in paths if p.is_file()):
            raise SystemExit("511NY · credential check failed")
    new = snapshot(old,datetime.now(timezone.utc))
    if digest(old)!=digest(new):
        temp = OUTPUT.with_suffix(".tmp")
        temp.write_bytes(encode(new)+b"\n")
        temp.replace(OUTPUT)
    print(new["metadata"].get("error","511NY · checked"))


if __name__=="__main__":
    try:
        main()
    except Exception:
        raise SystemExit("511NY · publication failed") from None
