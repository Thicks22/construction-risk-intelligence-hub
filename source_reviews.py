"""Repository-backed source verification decisions."""
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).parent
LEDGER = ROOT / "source-reviews.json"


def load_history():
    return json.loads(LEDGER.read_text())


def trusted_publisher(registry, name, website):
    """Publisher identity is independent of access policy and the outcome of a fetch."""
    url = urlsplit(website or "")
    host = registry.get("trustedPublishers", {}).get(name)
    return bool(host and url.scheme == "https" and url.netloc == host)


def trusted_endpoint(registry, name, website, endpoint, history):
    previous = next((item for item in reversed(history) if item["name"] == name), None)
    return (trusted_publisher(registry, name, website)
            and registry.get("trustedPublisherEndpoints", {}).get(name) == endpoint
            and not (previous and previous["decision"] == "decline"))


def review_state(requests, history, checks):
    pending = []
    held = {}
    for source, request in requests.items():
        fingerprint = hashlib.sha256(json.dumps([
            source, request["website"], request["inspectUrl"], request["reason"], request["scope"],
        ], ensure_ascii=False).encode()).hexdigest()[:24]
        previous = next((entry for entry in reversed(history) if entry["name"] == source), None)
        resolved = next((entry for entry in reversed(history) if entry["id"] == fingerprint), None)
        if previous and previous["decision"] == "decline":
            held[source] = "Verification declined · follow-up required"
        if resolved:
            continue
        if request["scope"] == "new":
            held[source] = "Awaiting manual verification"
        pending.append({
            **request, "name": source, "id": fingerprint,
            "lastSuccess": checks.get(source, {}).get("lastSuccess"),
            "lastReview": previous["reviewedAt"] if previous else None,
        })
    return {"pending": pending, "history": list(reversed(history))}, held


def record_decision(requests, history, review_id, decision, note, reviewer):
    if decision not in {"approve", "decline"} or not reviewer:
        raise ValueError("A decision and authenticated reviewer are required.")
    note = note.strip()
    if len(note) > 500 or (decision == "decline" and not note):
        raise ValueError("Declining requires a short reason. Notes may contain up to 500 characters.")
    state, _ = review_state(requests, history, {})
    request = next((entry for entry in state["pending"] if entry["id"] == review_id), None)
    if request is None:
        raise ValueError("Review is already resolved, unknown, or has changed. Reload Source Monitoring.")
    if decision == "approve" and request.get("approvalReady") is False:
        raise ValueError("Verify the source and stage the matching official record before approving this item.")
    entry = {key: request[key] for key in ("id", "name", "category", "website", "inspectUrl", "reason", "scope")}
    entry.update(decision=decision, note=note, reviewer=reviewer,
                 reviewedAt=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return [*history, entry]


if __name__ == "__main__":
    requests = json.loads((ROOT / "sources.json").read_text()).get("verificationRequests", {})
    from safety_statistics import load_registry, merge_versions

    snapshot = json.loads((ROOT / "site" / "data.js").read_text()
                          .removeprefix("window.HUB_DATA = ").removesuffix(";\n"))
    statistical_requests = snapshot.get("statistics", {}).get("reviewRequests", {})
    requests.update(statistical_requests)
    requests.update(snapshot.get("dobNotices", {}).get("reviewRequests", {}))
    requests.update(snapshot.get("incidentReviews", {}))
    requests.update(snapshot.get("subcontractorReviews", {}))
    map_snapshot = ROOT / "site" / "work-zone-cameras.geojson"
    if map_snapshot.exists():
        requests.update(json.loads(map_snapshot.read_text()).get("reviewRequests", {}))
    pending, _ = review_state(statistical_requests, load_history(), {})
    key = os.environ["REVIEW_ID"]
    if os.environ["REVIEW_DECISION"] == "approve" and any(item["id"] == key for item in pending["pending"]):
        staged = load_registry()["manualRecords"].get(key)
        if not staged:
            raise ValueError("Stage the verified figure in statistics-sources.json before approving this release.")
        merge_versions([], staged, datetime.now(timezone.utc).isoformat())
    history = record_decision(requests, load_history(), key,
                              os.environ["REVIEW_DECISION"], os.environ["REVIEW_NOTE"],
                              os.environ["REVIEWER"])
    LEDGER.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n")


# Publisher feeds often label court and incident reporting as generic trade news.
SENSITIVE_HEADLINE = re.compile(
    r"\b(?:guilty pleas?|plead(?:s|ed)? guilty|indict(?:ed|ment)|"
    r"(?:death|fatality|serious injury) of (?:a |an |the )?(?:worker|employee|contractor|laborer)|"
    r"alleged\b.{0,90}\b(?:abuses?|fraud|misconduct|violations?|wage theft)|"
    r"(?:courts?|judges?)\b.{0,65}\b(?:strikes? down|struck down|rules?|ruled|"
    r"blocks?|blocked|vacates?|vacated|upholds?|upheld|overturns?|overturned)|"
    r"court (?:rulings?|decisions?|orders?))\b", re.I,
)
OFFICIAL_GUIDANCE_KINDS = {"Final rule", "Proposed rule", "Regulatory notice", "Guidance"}


def incident_review(article, context, history, requests, now, *, force=False):
    """Conservatively require review of new incident/follow-up reporting.

    Do not try to infer whether a headline contains a person's name. Treat all
    serious incident reports and case studies as potentially identifying.
    Return True while the exact record has no affirmative review.
    """
    kind = article.get("kind", "")
    title = article.get("title", "")
    subject = " ".join([title, context])
    sensitive = force or article.get("incidentDate") or article.get("caseStudy") or kind in {
        "Incident report", "Reported allegations", "Agency citation", "Final findings",
        "Enforcement action", "Litigation reporting"
    } or (kind not in OFFICIAL_GUIDANCE_KINDS and (SENSITIVE_HEADLINE.search(title) or
          re.search(r"\b(?:worker|employee|contractor|crew|laborer)\b.{0,80}\b(?:killed|died|fatal|injured|hospitalized|rescued)\b", subject, re.I)))
    if not sensitive:
        return False
    url = article["url"]
    key = "Incident Watch · " + hashlib.sha256(url.encode()).hexdigest()[:16]
    request = {"category":"Industry Incident Watch",
               "website":"https://" + urlsplit(url).netloc + "/",
               "inspectUrl":url, "reason":"Verify attributed incident, enforcement or legal reporting, identities and status before publication.",
               "scope":"existing", "flaggedAt":now}
    requests[key] = request
    pending, held = review_state({key:request}, history, {})
    if key in held or pending["pending"]:
        return True
    return not any(entry["name"] == key and entry["decision"] == "approve"
                   for entry in reversed(history))


def recheck_published_articles(data, urls, history, now, canonical):
    """Hold explicitly listed past publications without losing an aged-out entry.

    The held copies are already-public archive metadata, not a private store.
    New pending articles continue to be represented by review requests only.
    """
    targets = {canonical(url) for url in urls}
    if not targets:
        return
    held = data.setdefault("editorialBackfill", {})
    requests = data.setdefault("incidentReviews", {})
    active = {}
    unrelated = []
    for article in data["articles"]:
        key = canonical(article["url"])
        if key in targets:
            active[key] = article
        else:
            unrelated.append(article)
    for key in sorted(targets):
        # Prefer a stable review URL after collection or URL normalization.
        article = held.get(key) or active.get(key)
        if not article:
            continue
        if incident_review({**article, "url": key}, "", history, requests, now, force=True):
            held[key] = article
            active.pop(key, None)
        else:
            active[key] = {**article, "acceptance": {**article.get("acceptance", {}), "decision": "human-reviewed"}}
            held.pop(key, None)
    data["articles"] = sorted([*unrelated, *active.values()], key=lambda article: article["date"], reverse=True)
