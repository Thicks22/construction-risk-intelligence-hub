"""Publish NYSDOT's work-zone schedule and cached locations as one GeoJSON snapshot."""
import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import ny_traffic_layers

ROOT = Path(__file__).parent
OUTPUT = ROOT / "site/work-zone-cameras.geojson"
LOCATIONS = ROOT / "camera-locations.json"
SOURCE = "https://www.ny.gov/work-zone-safety-awareness/automated-work-zone-speed-enforcement-program"
OFFICIAL_HOSTS = {"www.ny.gov", "ny.gov", "www.dot.ny.gov", "dot.ny.gov"}
DAY = r"\d{1,2}/\d{1,2}/\d{4}"
ROW = re.compile(rf"\s*({DAY})\s+({DAY})\s+(\S.*?)\s{{2,}}([A-Za-z0-9_-]+)\s{{2,}}(\S.*?)\s*$")

# Poppler may collapse the county/road column gap to a single space in the
# compact "Road" table. Only accept that alternative under its known header
# and with a recognizable route token, never by guessing column boundaries.
COMPACT_HEADER = re.compile(r"\s*Start Date\s+End Date\s+County\s+Road\s+Location\s*", re.I)
COMPACT_ROW = re.compile(
    rf"\s*({DAY})\s+({DAY})\s+([A-Za-z.]+(?:\s+[A-Za-z.]+)*)"
    r"\s+((?:IN|NY|US|SR)_\d+[A-Za-z]?)\s{2,}(\S.*?)\s*$", re.I
)


class ScheduleLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        address = urljoin(SOURCE, dict(attrs).get("href", ""))
        path = unquote(urlsplit(address).path).lower()
        if (urlsplit(address).scheme == "https" and urlsplit(address).hostname in OFFICIAL_HOSTS
                and path.endswith(".pdf") and "nysdot" in path and "deployment" in path):
            if address not in self.urls:
                self.urls.append(address)


def clean(value):
    return " ".join(value.split())


def route_name(value):
    prefix, separator, number = value.partition("_")
    return {"IN": "I-", "NY": "NY ", "US": "US ", "SR": "NY "}.get(prefix.upper(), prefix + " ") + number if separator else value


def parse_schedule(pdf, source_url):
    if not pdf.startswith(b"%PDF-"):
        raise ValueError("The official schedule link did not return a PDF")
    result = subprocess.run(["pdftotext", "-layout", "-", "-"], input=pdf, capture_output=True,
                            check=True, timeout=20)
    entries = []
    for page in result.stdout.decode("utf-8").split("\f"):
        last = None
        compact_table = False
        for line in page.splitlines():
            if not line.strip():
                continue
            if COMPACT_HEADER.fullmatch(line):
                compact_table = True
                last = None
                continue
            row = (COMPACT_ROW.fullmatch(line) if compact_table else None) or ROW.fullmatch(line)
            if row:
                start, end, county, route, location = row.groups()
                start, end = (datetime.strptime(value, "%m/%d/%Y").date() for value in (start, end))
                if end < start or (end - start).days > 90:
                    raise ValueError("The posting contains an invalid schedule window")
                last = dict(start=start.isoformat(), end=end.isoformat(), county=clean(county),
                            route=route_name(route), location=clean(location))
                entries.append(last)
            elif re.search(DAY, line) and re.match(r"\s*\d", line):
                raise ValueError("A dated schedule row could not be parsed")
            elif (last and line.startswith(" " * 40) and len(line.lstrip()) > 4):
                last["location"] += " " + clean(line)
    if not entries:
        raise ValueError("No recognizable rows were found in the posted schedule PDF")
    rows = {tuple(entry.values()): entry for entry in entries}
    items = sorted(rows.values(), key=lambda item: (item["start"], item["county"], item["route"], item["location"], item["end"]))
    return items, source_url, hashlib.sha256(pdf).hexdigest()


def location_key(entry):
    return tuple(clean(entry[key]).casefold() for key in ("county", "route", "location"))


def make_snapshot(previous, entries, pdf_url, locations, checked, pdf_hash=None):
    key = lambda item: tuple(item[field] for field in ("start", "end", "county", "route", "location"))
    signature = hashlib.sha256(json.dumps([key(item) for item in entries]).encode()).hexdigest()
    cache = {location_key(entry): entry for entry in locations}
    features = []
    for item in entries:
        match = cache.get(location_key(item))
        direction = re.search(r"\b(EB|WB|NB|SB|eastbound|westbound|northbound|southbound)\b",item["location"],re.I)
        directions = {"eb":"Eastbound","wb":"Westbound","nb":"Northbound","sb":"Southbound"}
        label = direction[1].lower() if direction else ""
        town = match.get("municipality") if match else None
        features.append({
            "type": "Feature", "id": hashlib.sha256(json.dumps(key(item)).encode()).hexdigest()[:16],
            "geometry": match["geometry"] if match else None,
            "properties": {**item, "layer":"workzone", "status":"Scheduled", "source":pdf_url,
                           "direction":directions.get(label,label.title()) if label else None,
                           "municipality":town, "mapGroup":match.get("mapGroup") if match else None,
                           "precision": match["label"] if match else None},
        })
    return {
        "type": "FeatureCollection", "features": features,
        "schedule": {"source": SOURCE, "pdf": pdf_url, "firstDate": min(row["start"] for row in entries),
                     "lastDate": max(row["end"] for row in entries), "lastChecked": checked, "lastSuccess": checked,
                     "lastChanged": previous["schedule"]["lastChanged"] if signature == previous.get("schedule", {}).get("signature") else checked,
                     "signature": signature, "pdfHash":pdf_hash, "status": "verified"},
    }


def refresh(download, previous, locations, checked, fixture=None):
    try:
        if fixture:
            entries, url, pdf_hash = parse_schedule(*fixture)
        else:
            links = ScheduleLinks()
            links.feed(download(SOURCE).decode("utf-8", errors="replace"))
            if not links.urls or len(links.urls) > 6:
                raise ValueError("Could not identify the NYSDOT deployment PDF on the official page")
            candidates = [parse_schedule(download(address, accept="application/pdf"), address) for address in links.urls]
            entries, url, pdf_hash = max(candidates, key=lambda item: (max(row["end"] for row in item[0]), max(row["start"] for row in item[0])))
        prior_end = previous.get("schedule", {}).get("lastDate")
        if prior_end and max(row["end"] for row in entries) < prior_end and not fixture:
            raise ValueError("The official page returned an older schedule than the last verified posting")
        snapshot = make_snapshot(previous, entries, url, locations, checked, pdf_hash)
        print(f"NYSDOT camera schedule: {len(entries)} rows, {sum(f['geometry'] is not None for f in snapshot['features'])} mapped"
              + (", changed" if snapshot["schedule"]["lastChanged"] == checked else ", unchanged"))
        return snapshot
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"NYSDOT camera schedule check failed: {type(error).__name__}: {error}")
        prior = previous.get("schedule", {})
        success = prior.get("lastSuccess") or (prior.get("lastChecked") if prior.get("status") == "verified" else None)
        return {"type": "FeatureCollection", **previous, "features": previous.get("features", []),
                "schedule": {"source": SOURCE, **previous.get("schedule", {}), "lastChecked": checked, "lastSuccess": success, "status": "unavailable",
                             "reviewNeeded": not isinstance(error,OSError)}}


if __name__ == "__main__":
    from refresh import download

    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-pdf", type=Path, help="Validate a local PDF without publishing it")
    args = parser.parse_args()
    previous = json.loads(OUTPUT.read_text()) if OUTPUT.exists() else {}
    locations = json.loads(LOCATIONS.read_text())
    checked = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if args.verify_pdf:
        rows, _, _ = parse_schedule(args.verify_pdf.read_bytes(), SOURCE)
        print(f"Verified local PDF: {len(rows)} schedule rows")
        for row in rows:
            print(row["start"], row["end"], row["county"], row["route"], row["location"])
    else:
        snapshot = refresh(download, previous, locations, checked)
        layers, requests = ny_traffic_layers.collect(download, previous, checked)
        snapshot["layers"] = layers
        status = snapshot["schedule"]
        if status.get("reviewNeeded"):
            title = "NYSDOT work-zone deployment PDF"
            requests[title] = ny_traffic_layers.review(
                title,SOURCE,status.get("pdf",SOURCE),"The posted deployment could not be validated. Review its dates and layout.",
                checked,previous)
        for f in snapshot["features"]:
            row = f["properties"]
            if f["geometry"] is None and row["end"] >= checked[:10]:
                title = "NYSDOT mapping · " + " · ".join((row["county"],row["route"],row["location"]))
                requests[title] = ny_traffic_layers.review(
                    title,SOURCE,status.get("pdf",SOURCE),"The published location has no verified road geometry. Confirm the segment before mapping it.",
                    checked,previous)
        snapshot["reviewRequests"] = requests
        temporary = OUTPUT.with_suffix(".tmp")
        temporary.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
        temporary.replace(OUTPUT)
