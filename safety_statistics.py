"""Collect independently versioned measures from official public releases."""
import hashlib
import io
import math
import json
import re
from datetime import date, datetime, timezone
from html import unescape
from pathlib import Path
from urllib.parse import urlencode, urljoin
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).parent
REGISTRY = ROOT / "statistics-sources.json"
SEED = ROOT / "statistics-seed.json"
DOB_API = "https://data.cityofnewyork.us/resource/bf97-mjsy.json?"
COUNTS = r"([0-9][0-9,]*)"
MONTH = r"(January|February|March|April|May|June|July|August|September|October|November|December) +\d{1,2}, +\d{4}"


class ReviewRequired(ValueError):
    pass


def text(page):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", page)).split())


def match(pattern, content):
    found = re.search(pattern, content, re.I | re.S)
    if not found:
        raise ReviewRequired("The current official release could not be validated against the expected metric definition.")
    return found


def published(content):
    return datetime.strptime(match(MONTH, content)[0], "%B %d, %Y").date().isoformat()


def number(value):
    return int(value.replace(",", ""))


def fact(source, index, value, unit, period, release, topic, measure, population,
         takeaway, geography="United States", url=None, status=None, precision=None):
    return dict(metric=source["metrics"][index], value=value, unit=unit, period=str(period),
                releaseDate=release, releasePrecision=precision, agency=source["agency"], topic=topic,
                measure=measure, geography=geography, population=population, takeaway=takeaway,
                url=url or source["endpoint"], status=status or "Publisher did not specify revision status")


def national(source, page, download):
    body = text(page)
    date_ = published(match(r"For release.{0,65}" + MONTH, body)[0])
    period = match(r"CENSUS OF FATAL OCCUPATIONAL INJURIES IN (20\d{2})", body)[1]
    counts = match(r"Construction and extraction workers experienced " + COUNTS + r" fatalities in " + period +
                   r".{0,120}to " + COUNTS + r" in " + period, body)
    rate = match(r"fatality rate for these workers was (\d+(?:\.\d+)?) fatalities per 100,000 FTE workers in " + period, body)
    trades = "Workers in construction and extraction occupations"
    yield fact(source, 0, number(counts[1]), "fatalities", period, date_, "Construction fatalities",
               "Fatal work injuries in construction and extraction occupations", trades,
               "Name the highest-consequence task at the start of the shift.")
    yield fact(source, 1, number(counts[2]), "fatalities", period, date_, "Falls",
               "Fatal falls, slips and trips in construction and extraction occupations", trades,
               "Inspect access routes, openings and fall protection before elevated work.")
    yield fact(source, 2, float(rate[1]), "fatalities per 100,000 FTE workers", period, date_, "Fleet and work zones",
               "Fatal work injury rate in transportation and material-moving occupations",
               "100,000 full-time equivalent workers in these occupations",
               "Separate vehicle routes from foot traffic before equipment moves.")


def injuries(source, page, download):
    body = text(page)
    period = match(r"EMPLOYER-REPORTED WORKPLACE INJURIES AND ILLNESSES\s*[-–]\s*(20\d{2})", body)[1]
    year_line = match(r"For release.{0,65}" + MONTH, body)[0]
    value = float(match(r"Injuries occurred at a rate of (\d+(?:\.\d+)?) cases per 100 FTE workers", body)[1])
    yield fact(source, 0, value, "injury cases per 100 FTE workers", period, published(year_line),
               "Workplace injuries", "Employer-reported nonfatal injury rate",
               "100 full-time equivalent workers in private industry, all industries",
               "Use this national benchmark as context when reviewing site injury patterns.")


# SOII national Table 1: total recordable cases and the published aggregate DART column.
# Rates are per 100 FTE (200,000 hours), not counts or workers’ compensation claims.
CONSTRUCTION_BENCHMARKS = {
    "23": "construction",
    "237": "heavy and civil engineering construction",
    "2371": "utility system construction",
    "2373": "highway, street, and bridge construction",
}
SOII_TABLE = ("https://www.bls.gov/iif/nonfatal-injuries-and-illnesses-tables/"
              "table-1-injury-and-illness-rates-by-industry-{period}-national.xlsx")
XLSX_NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def table1_construction_rates(content, period):
    """Accept only identified, comparable private-industry rows and published rates."""
    normalize = lambda value: " ".join(value.split())
    try:
        with ZipFile(io.BytesIO(content)) as workbook:
            strings = [normalize("".join(node.itertext())) for node in
                       ET.fromstring(workbook.read("xl/sharedStrings.xml")).findall("x:si", XLSX_NS)]
            rows = []
            for row in ET.fromstring(workbook.read("xl/worksheets/sheet1.xml")).findall(".//x:row", XLSX_NS):
                values = {}
                for cell in row.findall("x:c", XLSX_NS):
                    column = re.fullmatch(r"([A-Z]+)\d+", cell.attrib["r"])[1]
                    value = cell.findtext("x:v", default="", namespaces=XLSX_NS)
                    if cell.get("t") == "s":
                        value = strings[int(value)]
                    values[column] = normalize(value)
                rows.append(values)
    except (BadZipFile, ET.ParseError, KeyError, IndexError, TypeError, ValueError) as error:
        raise ReviewRequired("BLS Table 1 workbook structure could not be verified.") from error
    title = f"TABLE 1. Incidence rates1 of nonfatal occupational injuries and illnesses by industry and case types, all United States, {period}"
    headers = {"A": "Industry2", "B": "NAICS Code3", "C": "Total recordable cases",
               "D": "Cases with days away from work, job transfer, or restriction"}
    notes = [row.get("A", "") for row in rows]
    if (len(rows) < 3 or rows[0].get("A") != title or any(rows[1].get(k) != v for k, v in headers.items())
            or not any("incidence rates represent the number of injuries and illnesses per 100 full-time equivalent workers" in note
                       and "200,000" in note for note in notes)
            or not any("North American Industry Classification System -- United States, 2022" in note for note in notes)):
        raise ReviewRequired("BLS Table 1 year, industry definitions or rate columns changed; verify before publishing.")
    private = [i for i, row in enumerate(rows) if row.get("A") == "Private Industry5"]
    public = [i for i, row in enumerate(rows) if row.get("A") == "State and Local Government5"]
    if len(private) != 1 or len(public) != 1 or private[0] >= public[0]:
        raise ReviewRequired("BLS Table 1 private industry scope could not be distinguished.")
    results = {}
    for row in rows[private[0]+1:public[0]]:
        naics = row.get("B")
        if naics not in CONSTRUCTION_BENCHMARKS:
            continue
        if row.get("A", "").lower() != CONSTRUCTION_BENCHMARKS[naics]:
            raise ReviewRequired("BLS Table 1 NAICS industry label changed; verify before publishing.")
        try:
            raw = tuple(float(row[key]) for key in ("C", "D"))
            rates = tuple(round(rate, 1) for rate in raw)
        except (KeyError, ValueError) as error:
            raise ReviewRequired("BLS Table 1 construction rate is suppressed or unavailable.") from error
        if (not all(math.isfinite(v) and v >= 0 and abs(v - rounded) < 1e-8 for v, rounded in zip(raw, rates))
                or rates[1] > rates[0] or (naics in results and results[naics] != rates)):
            raise ReviewRequired("BLS Table 1 construction rates are inconsistent or have changed precision.")
        results[naics] = rates
    if results.keys() != CONSTRUCTION_BENCHMARKS.keys():
        raise ReviewRequired("BLS Table 1 did not contain all required private construction industries.")
    return results


def construction_benchmarks(source, page, download):
    body = text(page)
    period = match(r"EMPLOYER-REPORTED WORKPLACE INJURIES AND ILLNESSES\s*[-–]\s*(20\d{2})", body)[1]
    release = published(match(r"For release.{0,65}" + MONTH, body)[0])
    # Use a dated archive so a historical record never silently links to a later edition.
    url = SOII_TABLE.format(period=period)
    try:
        rates = table1_construction_rates(download(url), period)
    except ReviewRequired as error:
        raise ReviewRequired(error.args[0], url) from error
    for i, (naics, label) in enumerate(CONSTRUCTION_BENCHMARKS.items()):
        population = f"Private {label} industry (NAICS {naics}), BLS Survey of Occupational Injuries and Illnesses"
        yield fact(source, i * 2, rates[naics][0], "recordable cases per 100 FTE workers", period, release,
                   "Workplace injuries", f"Recordable injury and illness rate in private {label}", population,
                   "Use the private construction series when benchmarking construction rates." if naics == "23" else
                   "Compare total recordable injuries and illnesses only with equivalent industry rates.",
                   url=url, status="Published benchmark")
        # Keep the existing NAICS 23 population label to preserve its historical comparison chart.
        if naics == "23":
            population = "Private construction industry (NAICS 23), BLS employer survey"
        yield fact(source, i * 2 + 1, rates[naics][1], "DART cases per 100 FTE workers", period, release,
                   "Workplace injuries", f"DART rate in private {label}", population,
                   "DART covers cases involving days away from work, restricted work, or job transfer.",
                   url=url, status="Published benchmark")


def regional(source, page, download):
    body = text(page)
    date_ = published(text(match(r'<p id="usdl">(.*?)</p>', page)[1]))
    period = match(r"Fatal work injuries totaled [\d,]+ in (20\d{2})", body)[1]
    count = match(r"The construction sector had (?:the highest number of fatalities with )?" + COUNTS, body)[1]
    falls = (re.search(r"Of the [\d,]+ construction sector fatalities, " + COUNTS + r" were the result of falls", body, re.I)
             or match(r"Falls, slips, and trips resulted in " + COUNTS + r" of the [\d,]+ construction sector fatalities", body))
    geo = source["geography"]
    yield fact(source, 0, number(count), "fatalities", period, date_, "Construction fatalities",
               "Fatal workplace injuries in private construction", "Private construction sector",
               "Name the highest-consequence task at the start of the shift.", geo)
    yield fact(source, 1, number(falls[1]), "fatalities", period, date_, "Falls",
               "Fatal falls, slips and trips in private construction", f"Private construction sector; {count} total fatal workplace injuries",
               "Inspect access routes, leading edges and temporary openings.", geo)


def dob(source, page, download):
    metadata = json.loads(page)
    if metadata["id"] != "bf97-mjsy":
        raise ReviewRequired("The NYC DOB dataset identifier changed; confirm the replacement schema.")
    date_ = datetime.fromtimestamp(metadata["rowsUpdatedAt"], timezone.utc).date().isoformat()
    year = date.today().year
    for period in range(year - 2, year):
        query = urlencode({
            "$select": "count(*) as rows,count(distinct accident_report_id) as incidents,sum(injury) as injuries,sum(fatality) as fatalities",
            "$where": f"incident_date_mm_dd_yyyy >= '{period}-01-01T00:00:00' AND incident_date_mm_dd_yyyy < '{period+1}-01-01T00:00:00'",
        })
        rows = json.loads(download(DOB_API + query, accept="application/json"))
        if len(rows) != 1 or not int(rows[0]["rows"]) or rows[0]["rows"] != rows[0]["incidents"]:
            raise ReviewRequired(f"DOB report IDs are missing or duplicated in {period}; verify the aggregation.")
        for i, metric in enumerate(("incidents", "injuries", "fatalities")):
            yield fact(source, i, int(rows[0][metric]), metric, period, date_, "NYC construction incidents",
                       f"Construction-related {metric} recorded by NYC DOB",
                       "DOB Incident Database; records grouped by incident date, distinct report IDs",
                       "Review the incident dataset for hazards relevant to the planned NYC work.",
                       "New York City", source["url"], "Live dataset · figures subject to revision")


def inspections(source, page, download):
    body = text(page)
    summary = match(r"In FY (20\d{2}), OSHA conducted " + COUNTS + r" inspections", body)
    table = text(match(r'<table\b[^>]*>(.*?Total Inspections.*?)</table>', page)[1])
    totals = match(r"Total Inspections ((?:[\d,]+\s+)+)", table)[1].split()
    years = re.findall(r"FY (20\d{2})", table.split("Total Inspections")[0])
    if len(years) != len(totals) or years[-1] != summary[1] or totals[-1] != summary[2]:
        raise ReviewRequired("OSHA inspection table and published summary do not agree.")
    for year, count in zip(years[-3:], totals[-3:]):
        yield fact(source, 0, number(count), "inspections", "FY " + year, None, "OSHA enforcement",
                   "Inspections conducted by federal OSHA", "All federal OSHA inspections in the fiscal year",
                   "Use the count as enforcement context; review hazards before work starts.")


def trucks(source, page, download):
    links = [(int(year), urljoin(source["endpoint"], path)) for path, year in
             re.findall(r'<a\s[^>]*href="([^"]*large-truck-and-bus-crash-facts-(20\d{2})(?:-1)?)"', page)]
    if not links:
        raise ReviewRequired("The FMCSA index did not expose a recognizable annual report.")
    year, url = max(links)
    body = text(download(url).decode("utf-8", errors="replace"))
    row = re.search(r"In " + str(year) + ", " + COUNTS + r" large trucks were involved in fatal crashes", body, re.I)
    if not row:
        raise ReviewRequired("The new FMCSA report requires verification of its large-truck count.", url)
    date_ = published(match(r"Last updated:.{0,25}" + MONTH, body)[0])
    yield fact(source, 0, number(row[1]), "large trucks", year, date_, "Fleet and work zones",
               "Large trucks involved in fatal crashes", "Vehicles involved, rather than deaths or crashes; national FARS data",
               "Review trip planning and defensive driving controls before dispatch.", url=url)


def workzone(source, page, download):
    row = match(r"During (20\d{2}), there were " + COUNTS +
                r" work zone intrusions on New York state roads maintained by the State Department of Transportation", text(page))
    yield fact(source, 0, number(row[2]), "intrusions", row[1], None, "Fleet and work zones",
               "Work-zone intrusions on NYSDOT and Thruway Authority roads",
               "Vehicle entries into roadway portions closed for construction or maintenance",
               "Walk the traffic-control boundary and identify where crews can move if a vehicle enters it.", "New York")


def construction_events(source, page, download):
    links = re.findall(r'href="(/iif/fatal-injuries-tables/fatal-occupational-injuries-table-a-9-(20\d{2})\.htm)"', page)
    if not links:
        raise ReviewRequired("BLS did not expose a recognizable industry-by-exposure table.")
    path, year = max(links, key=lambda item: item[1])
    url = urljoin(source["endpoint"], path)
    table = download(url).decode("utf-8", errors="replace")
    column = match(r'<th\b[^>]*id="([^"]+)"[^>]*>Construction</th>', table)[1]
    date_ = match(r'<meta name="date" content="(\d{4}-\d{2}-\d{2})"', table)[1]
    status = "Revised and final" if "revised and final" in text(table).lower() else None
    rows = [
        ("Exposure to electricity", "Electrical hazards", "Fatal exposure to electricity in private construction",
         "Confirm isolation, testing and required clearances before electrical work."),
        ("Pedestrian struck by vehicle in road work zone", "Fleet and work zones",
         "Private construction workers fatally struck by vehicles as pedestrians in road work zones",
         "Check pedestrian routes and traffic controls before crews enter the work zone."),
        ("Exposure to environmental heat", "Occupational heat", "Fatal exposure to environmental heat in private construction",
         "Review water, rest, shade and acclimatization provisions before heat exposure."),
    ]
    for index, (label, topic, measure, takeaway) in enumerate(rows):
        row = next((row for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>', table, re.S)
                    if f">{label}</p>" in row), "")
        cell = match(r'<td headers="[^"]*' + re.escape(column) + r'"><span class="datavalue">' + COUNTS, row)
        yield fact(source, index, number(cell[1]), "fatalities", year, date_, topic, measure,
                   "Private construction sector, BLS CFOI event or exposure classification", takeaway,
                   url=url, status=status)


def citation_review(source, page, download):
    path = match(r'src="([^"]*FY\d{2}_top_ten_(?:prelim_)?eng\.[a-z]+)"', page)[1]
    url = urljoin(source["endpoint"], path)
    digest = hashlib.sha256(download(url)).hexdigest()
    if source.get("verifiedGraphic") == {"url": url, "sha256": digest}:
        return []
    raise ReviewRequired("Verify the fiscal year, citation counts and revision status in OSHA’s revised graphic (" +
                         digest[:12] + ") before publishing.", url)


def niosh_review(source, page, download):
    path = match(r'href="([^"]*2014-125\.pdf)"', page)[1]
    if not path.endswith("/2014-125/pdfs/2014-125.pdf"):
        raise ReviewRequired("NIOSH changed the backing-equipment publication link. Verify its figures before publishing.",
                             urljoin(source["endpoint"], path))
    return []


def usvi(source, page, download):
    # The public API's default recent window omits older territorial observations.
    year = date.today().year
    url = source["endpoint"] + "?" + urlencode({"startyear": year - 9, "endyear": year})
    data = json.loads(download(url, accept="application/json"))
    if data.get("status") != "REQUEST_SUCCEEDED":
        raise ReviewRequired("The BLS API did not return a successful response.")
    series = data["Results"]["series"]
    if len(series) != 1 or series[0]["seriesID"] != "FWU00X00000080S52":
        raise ReviewRequired("The BLS territorial series identity could not be confirmed.")
    for row in sorted(series[0]["data"], key=lambda item: item["year"]):
        if row["period"] == "A01" and row["value"].isdigit():
            yield fact(source, 0, int(row["value"]), "fatalities", row["year"], None, "Workplace fatalities",
                       "Fatal occupational injuries across all industries", "BLS CFOI territorial series; all industries, published years only",
                       "Use this as historical territorial context and assess current job hazards separately.",
                       "U.S. Virgin Islands", url=url)


def pocket_review(source, page, download):
    links = re.findall(r'<a\b[^>]*href="([^"]+\.pdf)"[^>]*>\s*(20\d{2}) Pocket Guide to Large Truck', page, re.I)
    if not links:
        raise ReviewRequired("FMCSA’s publication index changed. Verify the Pocket Guide tables before publishing.")
    path, edition = max(links, key=lambda item: item[1])
    raise ReviewRequired("Check the Pocket Guide tables for their original reporting periods, definitions and overlap with published FARS measures before adding figures.",
                         urljoin(source["endpoint"], path))


ADAPTERS = {fn.__name__: fn for fn in (national, injuries, construction_benchmarks, regional, dob, inspections, trucks, workzone,
                                      citation_review, niosh_review, construction_events, usvi, pocket_review)}


def load_registry():
    return json.loads(REGISTRY.read_text())


def merge_versions(records, candidates, now):
    versions = list(records)
    changed = False
    for candidate in candidates:
        value = candidate["value"]
        if type(value) not in (int, float) or not 0 <= value < 1_000_000_000 or not candidate["url"].startswith("https://"):
            raise ReviewRequired("A proposed figure failed numeric or publisher-link validation.")
        peers = [r for r in versions if (r["metric"], r["period"]) == (candidate["metric"], candidate["period"])]
        previous = peers[-1] if peers else None
        if previous:
            if (candidate["releaseDate"] or "") < (previous["releaseDate"] or ""):
                continue
            if all(previous.get(key) == candidate.get(key) for key in ("value", "unit", "status", "population")):
                continue
            if any(all(record.get(k) == candidate.get(k) for k in candidate) for record in peers):
                continue
        versions.append({**candidate, "verifiedAt": now, "version": len(peers) + 1})
        changed = True
    return versions, changed


def collect(previous, history, download, now, registry=None, seed=None):
    registry = registry if registry is not None else load_registry()
    seed = seed if seed is not None else json.loads(SEED.read_text())
    records, changed = merge_versions(previous.get("records", []), seed, now)
    checks, requests = {}, {**registry.get("initialReviewRequests", {}), **previous.get("reviewRequests", {})}
    for source in registry["sources"]:
        key = source["id"]
        if "adapter" not in source:
            continue
        name = "Safety Statistics · " + source["agency"] + " · " + source["method"]
        prior = previous.get("checks", {}).get(key, {})
        status = {"lastChecked": now, "lastSuccess": prior.get("lastSuccess"), "lastContentAt": prior.get("lastContentAt")}
        try:
            page = download(source["endpoint"]).decode("utf-8", errors="replace")
            candidates = list(ADAPTERS[source["adapter"]](source, page, download))
            records, updated = merge_versions(records, candidates, now)
            changed |= updated
            status.update(outcome="Updated" if updated else "No change", lastSuccess=now)
            if updated:
                status["lastContentAt"] = now
            requests.pop(name, None)
        except ReviewRequired as error:
            reason = error.args[0]
            inspect = error.args[1] if len(error.args) > 1 else source["endpoint"]
            flagged = requests.get(name, {})
            requests[name] = dict(category="Safety Statistics", website=source["endpoint"], inspectUrl=inspect,
                                  reason=reason, scope="existing",
                                  flaggedAt=flagged["flaggedAt"] if flagged.get("inspectUrl") == inspect and flagged.get("reason") == reason else now)
            status.update(outcome="Manual review required", detail=reason)
        except (KeyError, ValueError, IndexError, TypeError):
            status.update(outcome="Unavailable", detail="The official response could not be parsed safely.")
        except OSError as error:
            status.update(outcome="Unavailable", detail=str(error))
        checks[key] = status
        print(f"Statistics: {key}: {status['outcome']}" + (f" ({status['detail']})" if "detail" in status else ""), flush=True)

    for entry in history:
        staged = registry["manualRecords"].get(entry["id"])
        if entry["decision"] == "approve" and staged:
            records, updated = merge_versions(records, staged, now)
            changed |= updated
    return dict(records=records, lastChecked=now, lastUpdated=now if changed else previous.get("lastUpdated"),
                checks=checks, reviewRequests=requests, sources=registry["sources"], rotation=registry["rotation"])
