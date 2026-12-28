"""Independent hourly screen. Never use an old signal to fill a failed check."""
import json
from copy import deepcopy
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone, time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

SITE = Path(__file__).resolve().parent / "site"
RULE = json.loads((SITE / "storm-thresholds.json").read_text())
LEVELS = RULE["levels"]
UTC = timezone.utc
API = "https://api.weather.gov"
MAP = "https://mapservices.weather.noaa.gov/"
UA = "HG-Hub-Storm/1.0 (+https://thicks22.github.io/construction-risk-intelligence-hub/)"


def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": UA}), timeout=18) as response:
        return json.load(response)


def ring_contains(x, y, ring):
    inside = False
    a, b = ring[-1][:2]
    for point in ring:
        c, d = point[:2]
        if (b > y) != (d > y) and x < (c-a)*(y-b)/(d-b)+a:
            inside = not inside
        a, b = c, d
    return inside


def contains(loc, geom):
    polygons = geom["coordinates"]
    if geom["type"] == "Polygon":
        polygons = [polygons]
    elif geom["type"] != "MultiPolygon":
        raise ValueError
    def hit(ring):
        return ring_contains(loc["lon"], loc["lat"], ring)
    return any(hit(p[0]) and not any(map(hit,p[1:])) for p in polygons)


def instant(value):
    if isinstance(value, (int,float)):
        return datetime.fromtimestamp(value/1000, UTC)
    if re.fullmatch(r"\d{12}", value):
        return datetime.strptime(value,"%Y%m%d%H%M").replace(tzinfo=UTC)
    dt = datetime.fromisoformat(value.replace("Z","+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def interval(value):
    start, length = value.split("/")
    start = instant(start)
    match = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", length)
    if not match:
        raise ValueError
    d,h,m,s = map(int,match.groups("0"))
    return start, start+timedelta(days=d,hours=h,minutes=m,seconds=s)


def location(loc, now):
    zone = ZoneInfo(loc["zone"])
    today = now.astimezone(zone).date()
    days = []
    for i, note in enumerate(RULE["confidence"]):
        day = today + timedelta(days=i)
        days.append(dict(date=str(day), number=i+1, confidence=note, reasons=[], values={},
                         alerts=[], outlooks=[], hourly=[], level=None))
    return dict(**loc, days=days, excerpts=[], outlooks=[], checks=[], missing=[])


def overlap(loc, start, end, now):
    zone = ZoneInfo(loc["zone"])
    for day in loc["days"]:
        midnight = datetime.combine(datetime.fromisoformat(day["date"]).date(),time.min,zone)
        if max(start,now,midnight) < min(end,midnight+timedelta(days=1)):
            yield day


def trigger(day, family, level, reason, link):
    cap = RULE["cap"]
    actual = level
    if day["number"] >= cap["fromDay"] and family in cap["sources"]:
        actual = LEVELS[min(LEVELS.index(level), LEVELS.index(cap["level"]))]
    day["reasons"].append(dict(level=actual, ruleLevel=level, reason=reason, url=link))
    if LEVELS.index(actual) > LEVELS.index(day["level"] or LEVELS[0]):
        day["level"] = actual


def convert(n, unit, target):
    unit = unit.split(":")[-1]
    return n * {"mph":{"km_h-1":1/1.609344,"m_s-1":3600/1609.344,"mi_h-1":1,"kt":1.15077945},
                "in":{"mm":1/25.4,"cm":1/2.54,"m":100/2.54,"in":1},
                "%":{"percent":1,"%":1}}[target][unit]


def grid(loc, url, now):
    props = fetch(url)["properties"]
    if instant(props.get("updateTime") or props["updated"]) < now-timedelta(hours=36):
        raise ValueError
    loc["gridUpdated"] = props["updateTime"]
    for field,target in RULE["units"].items():
        layer = props.get(field) or {}
        found = False
        for row in layer.get("values",[]):
            if row["value"] is None:
                continue
            try:
                start,end = interval(row["validTime"])
            except (ValueError, TypeError, KeyError):
                if field not in loc["missing"]:
                    loc["missing"].append(field)
                continue
            for day in overlap(loc,start,end,now):
                found = True
                day["values"].setdefault(field,[]).append(dict(**row,unit=layer.get("uom") or "unit unavailable"))
        if not found and field not in loc["missing"]:
            loc["missing"].append(field)
    if not any(d["values"] for d in loc["days"]):
        raise ValueError
    for day in loc["days"]:
        for field, rows in day["values"].items():
            unit = RULE["units"][field]
            if field not in RULE["grid"]:
                continue
            try:
                peak = max(convert(r["value"],r["unit"],unit) for r in rows)
            except (TypeError,KeyError,ValueError):
                if field not in loc["missing"]:
                    loc["missing"].append(field)
                continue
            if field == "windGust":
                day["peakGustMph"] = round(peak, 1)
            for level, limit in RULE["grid"].get(field,{}).items():
                if peak + 1e-9 >= limit:
                    trigger(day,"grid",level,f"NWS {field} {peak:.2f} {unit} ≥ {limit} {unit}",url)


def hourly(loc,url,now):
    props = fetch(url)["properties"]
    if instant(props.get("updateTime") or props["updated"]) < now-timedelta(hours=36):
        raise ValueError
    for row in props["periods"]:
        for day in overlap(loc,instant(row["startTime"]),instant(row["endTime"]),now):
            day["hourly"].append({k:row.get(k) for k in
                ("startTime","endTime","windSpeed","windDirection","shortForecast","temperature","temperatureUnit")})
    if not any(d["hourly"] for d in loc["days"]):
        raise ValueError


def alert_publication_url(feature):
    """NWS GeoJSON uses a bare urn in properties.id and full URLs in id/@id.
    Prefer the feature's canonical individual notice, not the collection feed.
    """
    p = feature["properties"]
    for value in (feature.get("id"), p.get("@id"), p.get("id")):
        if not isinstance(value, str):
            continue
        if re.fullmatch(r"urn:oid:[0-9A-Za-z.\-]+", value):
            return API + "/alerts/" + value
        if re.fullmatch(re.escape(API) + r"/alerts/urn:oid:[0-9A-Za-z.\-]+", value):
            return value
    return "https://www.weather.gov/alerts"


def alerts(loc,url,now):
    data = fetch(url)
    for feature in data["features"]:
        p = feature["properties"]
        if p["status"] != "Actual" or p["messageType"] == "Cancel":
            continue
        event = p["event"]
        start = instant(p.get("onset") or p["effective"])
        # NWS CAP "expires" is the message refresh deadline, not the
        # hazard's expected end. An unexpired warning can concern a future
        # event whose onset is at or after that deadline.
        expires = instant(p["expires"])
        if expires <= now:
            continue
        end = instant(p.get("ends") or p["expires"])
        link = alert_publication_url(feature)
        for day in overlap(loc,start,end,now):
            day["alerts"].append(dict(event=event, headline=p.get("headline"),url=link,
                                      start=start.isoformat(),end=end.isoformat(),expires=expires.isoformat()))
            for kind,level in RULE["alerts"].items():
                if kind in event and (kind!="Warning" or re.search(RULE["warningHazards"],event,re.I)):
                    trigger(day,"NWS",level,"NWS · "+event,link)
            if loc["zone"]=="America/St_Thomas" and re.search(RULE["usviTropical"],event,re.I) and re.search("Watch|Warning",event):
                trigger(day,"NHC",RULE["usviLevel"],"USVI tropical alert · "+event,link)


def excerpt(office,code,now):
    url = f"{API}/products/types/{code}/locations/{office}"
    latest = max(fetch(url)["@graph"],key=lambda x:instant(x["issuanceTime"]))
    if instant(latest["issuanceTime"]) < now-timedelta(hours=36):
        raise ValueError
    link = API+"/products/"+latest["id"]
    data = fetch(link)
    if data["productCode"] != code or not data["productText"]:
        raise ValueError
    return dict(office=office, type=code, date=data["issuanceTime"],url=link,text=data["productText"][:1200])


def layers():
    for day,idx in enumerate([1,9,17,21,22,23,24,25],1):
        yield f"SPC Day {day}", "outlooks/SPC_wx_outlks",idx
    for day in range(3):
        yield f"WPC rainfall Day {day+1}","hazards/wpc_precip_hazards",day
        for j,product in enumerate(["snow 4 in","snow 8 in","snow 12 in","ice >0.25 in"],1):
            yield f"WPC {product} Day {day+1}","precip/wpc_prob_winter_precip",day*5+j
    for span in ("6_10","8_14"):
        for j,product in enumerate(["temperature","precipitation"]):
            yield f"CPC {span.replace('_','–')} day {product}",f"outlooks/cpc_{span}_day_outlk",j
    for j in [1,3,4,6,7,8]:
        yield "CPC hazards " + {1:"temperature",3:"temperature",4:"precipitation",6:"precipitation",7:"fire/drought",8:"fire/drought"}[j] + (" 3–7" if j in (1,4,7) else " 8–14"),"hazards/cpc_weather_hazards",j
    for j,name in [(3,"7-day development"),(5,"active systems"),(7,"forecast cones")]:
        yield "NHC "+name,"tropical/NHC_tropical_weather_summary",j


def polygons(name, url, places, now):
    data = fetch(url+"/query?where=1%3D1&outFields=*&outSR=4326&f=geojson")
    if data.get("exceededTransferLimit"):
        raise ValueError
    seen = set()
    for feature in data["features"]:
        p = feature["properties"]
        if (name.startswith("SPC") or name.startswith("WPC rainfall")) and not p["dn"]:
            continue
        if name.startswith("NHC"):
            if instant(p["idp_filedate"]) < now-timedelta(hours=24):
                raise ValueError
            start = instant(p["idp_filedate"])
            end = None
            if "development" in name:
                value = f"{p['basin']} · {p['risk7day']} · {p['prob7day']}"
                end = start+timedelta(days=7)
            else:
                value = f"{p['basin']} · {p['stormname']} · advisory {p['advisnum']}"
            if name=="NHC active systems":
                if value in seen:
                    continue
                seen.add(value)
        elif name.startswith("CPC"):
            start = instant(p["start_date"])
            end = instant(p["end_date"])+timedelta(days=1)
            value = p["label"] if "hazards" in name else f"{p['cat']} · {p['prob']}%"
        elif name.startswith("SPC"):
            start,end = instant(p["valid"]),instant(p["expire"])
            value = p["label2"] or p["label"]
        else:
            start,end = instant(p["start_time"]),instant(p["end_time"])
            value = p["outlook"]
        if end and end<=now:
            continue
        for loc in places:
            if name!="NHC active systems" and not contains(loc,feature["geometry"]):
                continue
            info = dict(source=name,value=value,url=url,valid=start.isoformat(),
                        end=end.isoformat() if end else None,feature=p["objectid"])
            loc["outlooks"].append(info)
            if not end:
                continue
            for day in loc["days"]:
                if name.startswith("CPC"):
                    if not str(start.date()) <= day["date"] < str(end.date()):
                        continue
                elif day not in overlap(loc,start,end,now):
                    continue
                day["outlooks"].append(info)
                if name.startswith("CPC hazards"):
                    trigger(day,"CPC",RULE["cpcHazard"],name+" · "+value,url)
                limits = (RULE["spc"] if name in ("SPC Day 1","SPC Day 2","SPC Day 3")
                          else RULE["wpcRain"] if name.startswith("WPC rainfall") else {})
                for level,minimum in limits.items():
                    if p["dn"]>=minimum:
                        trigger(day,name,level,f"{name} · {value} (category {p['dn']} ≥ {minimum})",url)


def generate(now):
    places = {k:location(v,now) for k,v in json.loads((SITE/"weather-locations.json").read_text()).items()}
    checks = {}
    def check(name,url,targets,action):
        status = checks[name] = dict(url=url,ok=False,checkedAt=datetime.now(UTC).isoformat())
        for loc in targets:
            loc["checks"].append(name)
        backups = [deepcopy(loc) for loc in targets]
        try:
            result = action()
            status["ok"] = True
            return result
        except Exception as exc:
            for loc, backup in zip(targets, backups):
                loc.clear()
                loc.update(backup)
            status["error"] = (f"HTTP {exc.code}" if isinstance(exc,HTTPError) else
                "Connection failed" if isinstance(exc,OSError) else "Unavailable or invalid product")
            print(name,status["error"])
            return None

    def station(loc):
        coords = f"{loc['lat']:.4f},{loc['lon']:.4f}"
        name = loc["label"]
        url = API+"/alerts/active?point="+coords
        check(name+" · NWS alerts",url,[loc],lambda: alerts(loc,url,now))
        url = API+"/points/"+coords
        def point():
            p = fetch(url)["properties"]
            grid_url = p["forecastGridData"]
            if not re.fullmatch(r"https://api\.weather\.gov/gridpoints/[A-Z]{3}/-?\d+,-?\d+",grid_url):
                raise ValueError
            if p["forecastHourly"] != grid_url+"/forecast/hourly":
                raise ValueError
            return grid_url
        base = check(name+" · NWS point",url,[loc],point)
        for kind,fn,suffix in [("grid",grid,""),("hourly",hourly,"/forecast/hourly")]:
            def run():
                if not base:
                    raise ValueError
                fn(loc,base+suffix,now)
            check(name+" · NWS "+kind,base+suffix if base else url,[loc],run)
        if base:
            loc["gridUrl"] = base
        if loc["missing"]:
            checks[name+" · NWS grid"].update(ok=False,error="Partial grid · missing or unsupported fields")

    def layer(task):
        name,service,index = task
        url = MAP+("tropical" if name.startswith("NHC") else "vector")+f"/rest/services/{service}/MapServer/{index}"
        # Evaluate isolated copies so malformed polygons cannot leave partial triggers.
        targets = [location({k:loc[k] for k in ("lat","lon","zone")},now) for loc in places.values()]
        def parse():
            polygons(name,url,targets,now)
            return targets
        return check(name,url,[],parse)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(station,places.values()))
        for office,region in [("OKX","America/New_York"),("SJU","America/St_Thomas")]:
            group = [loc for loc in places.values() if loc["zone"]==region]
            for code in ["HWO","AFD"]:
                result = check(office+" · "+code,f"{API}/products/types/{code}/locations/{office}",group,
                               lambda: excerpt(office,code,now))
                if result:
                    for loc in group:
                        loc["excerpts"].append(result)
        for (name,_,_),result in zip(layers(),pool.map(layer,layers())):
            for i,loc in enumerate(places.values()):
                loc["checks"].append(name)
                if not result:
                    continue
                loc["outlooks"].extend(result[i]["outlooks"])
                for day,other in zip(loc["days"],result[i]["days"]):
                    day["outlooks"].extend(other["outlooks"])
                    day["reasons"].extend(other["reasons"])
    for loc in places.values():
        # NHC point tracks span multiple basins. Keep only systems whose
        # official cone covers this operating point for the same advisory.
        cones = {o["value"] for o in loc["outlooks"] if o["source"] == "NHC forecast cones"}
        loc["outlooks"] = [o for o in loc["outlooks"]
                           if o["source"] != "NHC active systems" or o["value"] in cones]
        for day in loc["days"]:
            levels = [r["level"] for r in day["reasons"]]
            if levels:
                day["level"] = max(levels,key=LEVELS.index)
            elif all(k in day["values"] and k not in loc["missing"] for k in RULE["grid"]) and checks[loc["label"]+" · NWS alerts"]["ok"]:
                day["level"] = LEVELS[0]
    return dict(generatedAt=now.isoformat(),locations=places,checks=dict(sorted(checks.items())),rules=RULE)


if __name__ == "__main__":
    try:
        data = generate(datetime.now(UTC))
        temp = SITE/"storm-watch.tmp"
        temp.write_text(json.dumps(data,allow_nan=False,indent=1)+"\n")
        temp.replace(SITE/"storm-watch.json")
    except Exception:
        raise SystemExit("Storm Watch generation failed") from None
