"""Official DOL records. Never propagate request URLs, response errors or raw rows."""
from datetime import date, datetime, timedelta
from decimal import Decimal
import json
import os
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler

NAME = "U.S. DOL · OSHA enforcement data"
HOST = "apiprod.dol.gov"
BASE = "https://" + HOST + "/v4/get/OSHA/"
DETAIL = "https://www.osha.gov/ords/imis/establishment.inspection_detail?id="
PAGE = 1000
# Only publish clear organization names. Ambiguous names stay out of the archive.
ENTITY = re.compile(r"\b(?:incorporated|inc|corp|corporation|llc|l\.l\.c|pllc|llp|ltd|limited|company)\.?$", re.I)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class API:
    def __init__(self, key):
        self.key = key
        self.open = build_opener(NoRedirect()).open
        self.remaining = 40
        self.error = "invalid response"

    def page(self, dataset, filters, offset):
        params = {"filter_object": json.dumps(filters, separators=(",", ":")),
                  "limit": PAGE, "offset": offset, "sort": "asc",
                  "sort_by": "activity_nr", "X-API-KEY": self.key}
        url = BASE + dataset + "/json?" + urlencode(params)
        for delay in (2, 4, None):
            if not self.remaining:
                self.error = "request limit reached"
                break
            self.remaining -= 1
            try:
                with self.open(url, timeout=15) as response:
                    payload = response.read(6000001)
                if len(payload) > 6000000 or self.key.encode() in payload:
                    break
                rows = json.loads(payload)["data"]
                if isinstance(rows, list) and all(isinstance(r, dict) for r in rows):
                    return rows
                break
            except HTTPError as exc:
                if exc.code == 429 and delay:
                    time.sleep(delay)
                    continue
                self.error = f"HTTP {int(exc.code)} request failed"
                break
            except OSError:
                self.error = "connection failed or timed out"
                break
            except Exception:
                break
        raise ValueError("DOL request failed") from None

    def rows(self, dataset, filters):
        offset = 0
        while True:
            rows = self.page(dataset, filters, offset)
            if not rows:
                return
            yield from rows
            # DOL also has a byte cap. A short nonempty page need not be the last.
            offset += len(rows)


def condition(field, operator, value):
    return dict(field=field, operator=operator, value=value)


def day(value):
    if not value:
        return None
    return date.fromisoformat(str(value)[:10]).isoformat()


def total(rows, field):
    if any(r.get(field) in (None, "") for r in rows):
        return None
    amounts = [Decimal(str(r[field])) for r in rows]
    if not all(v.is_finite() and 0 <= v < 10**12 for v in amounts):
        raise ValueError
    return format(sum(amounts), ".2f")


def collect(api, since, states):
    # DOL defines case_mod_date as covering changes to associated violations too.
    filters = {"and": [condition("site_state", "in", states),
                       condition("naics_code", "like", "23%"),
                       {"or": [condition(f, "gt", since) for f in ("open_date", "case_mod_date")]}]}
    cases = {}
    for row in api.rows("inspection", filters):
        number = str(row["activity_nr"])
        if not re.fullmatch(r"[0-9]+", number):
            raise ValueError
        if row["site_state"] in states and str(row["naics_code"]).startswith("23"):
            cases[number] = row
    ids = list(cases)
    for start in range(0, len(ids), 75):
        batch = ids[start:start+75]
        citations = {n: {} for n in batch}
        query = {"and": [condition("activity_nr", "in", list(map(int, batch)))]}
        for row in api.rows("violation", query):
            number = str(row["activity_nr"])
            if number not in citations:
                raise ValueError
            if str(row.get("delete_flag")).upper() in ("Y", "D", "1", "TRUE"):
                continue
            if not row.get("citation_id") and not Decimal(str(row.get("initial_penalty") or 0)):
                continue
            citation = str(row.get("citation_id") or row.get("standard"))
            citations[number][citation] = row
        for number in batch:
            yield number, cases[number], list(citations[number].values())


def article_for(record, number, case, rows):
    name = case["estab_name"].strip()
    state = case["site_state"]
    place = ", ".join(filter(None, (case.get("site_city"), state)))
    opened = day(case.get("open_date"))
    issued = sorted({day(v["issuance_date"]) for v in rows if v.get("issuance_date")})
    published = issued[-1] if issued else opened
    if not published or published > date.today().isoformat():
        raise ValueError
    closed = day(case.get("close_case_date"))
    contested = any(v.get("contest_date") and not v.get("final_order_date") for v in rows)
    status = "Case closed " + closed if closed and not contested else "Citations issued; may be contested"
    proposed = total(rows, "initial_penalty")
    current = total(rows, "current_penalty")
    summary = [status + "."]
    if opened:
        summary.append("Inspection opened " + opened + ".")
    for label, amount in (("Initial proposed penalties", proposed), ("Current penalties", current)):
        if amount is not None:
            summary.append(f"{label}: ${Decimal(amount):,.2f}.")
    fields = {}
    for field, label in (("standard", "Standards cited"), ("viol_type", "Violation type codes")):
        values = sorted({str(v[field]).strip() for v in rows if v.get(field)})
        if values:
            fields[field] = ", ".join(values)
            summary.append(label + ": " + fields[field] + ".")
    return record(f"OSHA construction site citations: {name} in {place}", DETAIL + number,
                  published, NAME, "Enforcement action", 0, " ".join(summary),
                  jurisdiction=place, regions=[state], activityNumber=number,
                  initialPenalty=proposed, currentPenalty=current, inspectionStatus=status,
                  citationDates=issued, inspectionDate=opened, **fields)


def eligible_for_alert_4c(article):
    """Hook for the future alert dispatcher. No notifications are sent here."""
    return article.get("source") == NAME and (
        article["relevance"]["rating"] == "High relevance" or
        Decimal(article.get("initialPenalty") or 0) >= 100000
    )


def run(data, registry, profile, record, stamp, enrich):
    checks = data.setdefault("priorityChecks", {})
    previous = checks.get(NAME, {})
    check = dict(previous, name=NAME, publisher="U.S. Department of Labor",
                 url="https://" + HOST + "/v4/datasets/10334", method="OSHA enforcement API",
                 count=0, added=0, updated=0, error=None, ok=None, outcome="not configured")
    checks[NAME] = check
    key = os.environ.get("DOL_API_KEY", "").strip()
    if not key:
        return
    check.update(checkedAt=stamp, ok=False, outcome="fetch-failed")
    api = API(key)
    try:
        if registry["trustedPublishers"].get(NAME) != HOST:
            api.error = "publisher configuration mismatch"
            raise ValueError
        last = datetime.fromisoformat(previous.get("lastSuccess") or stamp).date()
        since = last - timedelta(days=2 if previous.get("lastSuccess") else 30)
        states = sorted(set(profile["primaryRegions"]) & {"NY", "VI", "NJ", "CT"})
        entries = {item["url"]: item for item in data["articles"]}
        held = set(previous.get("reviewIds", []))
        for number, case, rows in collect(api, since.isoformat(), states):
            url = DETAIL + number
            old = entries.get(url)
            held.discard(number)
            if not rows:
                if old:
                    held.add(number)
                continue
            if not ENTITY.search((case.get("estab_name") or "").strip()):
                held.add(number)
                continue
            item = article_for(record, number, case, rows)
            enrich(item)
            if item["relevance"]["score"] < profile["thresholds"]["Secondary intelligence"]:
                continue
            if key in json.dumps(item):
                raise ValueError
            check["count"] += 1
            check["latest"] = max(check.get("latest", ""), item["date"])
            if old:
                if all(old.get(k) == v for k, v in item.items() if k not in ("relevance", "fieldApplicability")):
                    continue
                item.update(updatedAt=stamp, retrievedAt=old.get("retrievedAt", stamp))
                check["updated"] += 1
            else:
                item["retrievedAt"] = stamp
                check["added"] += 1
            entries[url] = item
        data["articles"] = sorted(entries.values(), key=lambda a: a["date"], reverse=True)
        changed = check["added"] or check["updated"]
        if changed:
            check["lastContentAt"] = stamp
        check.update(ok=True, lastSuccess=stamp, reviewIds=sorted(held),
                     outcome="updated" if changed else "no-updates")
    except Exception:
        # No raw exception, URL, request, or response may reach the archive or logs.
        check.update(count=0, added=0, updated=0, latest=previous.get("latest", ""),
                     error=HOST + " · " + api.error)
        print(check["error"])
