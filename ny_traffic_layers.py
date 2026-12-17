"""Additional verified New York traffic layers, independent of the work-zone PDF."""
import hashlib
import json
import re
from datetime import datetime, timedelta
from html import unescape
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
SCHOOL = ROOT / "traffic-school-zones.json"
CLOSURES = "https://data.cityofnewyork.us/Housing-Development/Street-Closures-due-to-Construction-Activities-by/i6b5-j7bu"
CLOSURE_API = "https://data.cityofnewyork.us/resource/i6b5-j7bu.geojson"
STATE_TRAVEL = "https://511ny.org/"
NYC_ADVISORY = "https://www.nyc.gov/html/dot/html/motorist/weektraf.shtml"
SCHOOL_REPORT = "https://www.nyc.gov/html/dot/downloads/pdf/speed-camera-report.pdf"
BOROUGHS = {"M": ("New York","Manhattan"), "X": ("Bronx","The Bronx"), "B": ("Kings","Brooklyn"),
            "Q": ("Queens","Queens"), "S": ("Richmond","Staten Island")}


def feature(layer, id_, properties, geometry):
    return dict(type="Feature", id=id_, geometry=geometry, properties={**properties,"layer":layer})


def school_layer(download, sources):
    features = []
    for row in sources:
        content = download(row["source"]).decode("utf-8", errors="replace")
        plain = unescape(re.sub(r"<[^>]+>", " ", content)).lower()
        if not all(term in plain for term in ("147th street", "barclay avenue", "sanford avenue", "15 mph")):
            raise ValueError("The NYC school slow zone announcement no longer confirms the verified block.")
        features.append(feature("school",row["id"],
                                {**{k:v for k,v in row.items() if k not in {"id","geometry"}},
                                 "note":"The city announcement identifies a school slow zone. It does not identify an approved or operating camera at this block."},row["geometry"]))
    return features


def safe_geometry(geometry):
    if geometry is None:
        return None
    def check(coords):
        if not isinstance(coords,list) or not coords:
            return False
        if type(coords[0]) in (int,float):
            return len(coords)>=2 and -74.3 <= coords[0] <= -73.65 and 40.45 <= coords[1] <= 40.99
        return all(check(group) for group in coords)
    if geometry["type"] not in {"Point","LineString","MultiLineString"} or not check(geometry["coordinates"]):
        return None
    return geometry


def road_layer(download, checked):
    day = datetime.fromisoformat(checked).astimezone(ZoneInfo("America/New_York")).date()
    end = day + timedelta(days=14)
    kinds = ["MAJOR INSTALLATION - GAS","DEP CONTRACTOR MAJOR INSTALLATION SEWER","D.D.C. CONTRACTOR MAJOR RECONSTRUCTION",
             "DOT IN-HOUSE MILLING","DOT IN-HOUSE PAVING","RAPID TRANSIT CONSTRUCT/ ALTERATION"]
    purposes = ",".join("'" + p + "'" for p in kinds)
    query = urlencode({"$where": f"work_end_date >= '{day}T00:00:00' AND work_start_date < '{end}T00:00:00' AND purpose IN ({purposes})",
                       "$order":"work_start_date,uniqueid", "$limit":2000})
    payload = json.loads(download(CLOSURE_API + "?" + query, accept="application/geo+json"))
    if payload.get("type") != "FeatureCollection" or not isinstance(payload.get("features"), list) or len(payload["features"]) >= 2000:
        raise ValueError("NYC DOT closure response did not contain a complete GeoJSON feature collection.")
    features = {}
    for raw in payload["features"]:
        p = raw["properties"]
        county, municipality = BOROUGHS[p["borough_code"]]
        begin, finish = (datetime.fromisoformat(p[k]).date() for k in ("work_start_date","work_end_date"))
        if finish < begin or finish < day or begin >= end:
            raise ValueError("NYC DOT supplied a permit outside the requested date window.")
        location = " to ".join(p[k].strip().title() for k in ("fromstreetname","tostreetname") if p.get(k))
        id_ = "road-" + p["uniqueid"]
        features[id_] = feature("roadwork", id_,
            dict(county=county,municipality=municipality,route=p["onstreetname"].strip().title(),
                 location=(location + " · " if location else "") + p["purpose"].title(),
                 start=begin.isoformat(),end=finish.isoformat(),status="Closure permit window",
                 note="Closures may apply for only part of the permit window. Check posted conditions.",
                 source=CLOSURES,precision="Agency street segment"),safe_geometry(raw["geometry"]))
    return list(features.values())


def snapshot_layer(previous, checked, fetch, source, *, weekly=False):
    prior = previous.get("metadata", {})
    if weekly and prior.get("lastChecked") and (
            datetime.fromisoformat(checked) - datetime.fromisoformat(prior["lastChecked"]) < timedelta(days=7)):
        return previous, None
    success = prior.get("lastSuccess") or (prior.get("lastChecked") if prior.get("status") == "verified" else None)
    metadata = {**prior, "source":source, "lastChecked":checked, "lastSuccess":success}
    try:
        features = fetch()
        digest = hashlib.sha256(json.dumps(features,sort_keys=True).encode()).hexdigest()
        metadata.update(status="verified",lastSuccess=checked,signature=digest,lastChanged=prior.get("lastChanged") if digest == prior.get("signature") else checked)
        print(f"NY traffic layer: {len(features)} records · {'unchanged' if digest == prior.get('signature') else 'changed'} · {source}")
        return dict(metadata=metadata,features=features), None
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"NY traffic layer unavailable: {source}: {error}")
        metadata["status"] = "unavailable"
        reason = None if isinstance(error,OSError) else "The latest official traffic data could not be validated; check the published source before replacing mapped entries."
        return dict(metadata=metadata,features=previous.get("features",[])), reason


def collect(download, previous, checked):
    school = json.loads(SCHOOL.read_text())
    prior = previous.get("layers",{})
    layers, reviews = {}, {}
    for key, fetch, source, title in [
        ("school",lambda:school_layer(download,school),school[0]["source"],"NYC published school slow zones"),
        ("roadwork",lambda:road_layer(download,checked),CLOSURES,"NYC DOT closure permits"),
    ]:
        layers[key], issue = snapshot_layer(prior.get(key,{}),checked,fetch,source,weekly=key=="school")
        if issue:
            reviews[title] = review(title,source,source,issue,checked,previous)
    return layers, reviews


def review(name, website, inspect, reason, checked, previous):
    old = previous.get("reviewRequests", {}).get(name, {})
    return dict(category="New York traffic mapping", website=website, inspectUrl=inspect,
                reason=reason, scope="existing",
                flaggedAt=old["flaggedAt"] if old.get("reason")==reason and old.get("inspectUrl")==inspect else checked)
