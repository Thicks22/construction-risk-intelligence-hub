"""Explainable relevance to publicly described construction activities."""
import re
from datetime import date
from functools import lru_cache


@lru_cache(maxsize=64)
def matches(pattern, value):
    return bool(re.search(pattern, value, re.I))


def operational_relevance(article, profile, authority=6, context=""):
    title = article["title"]
    category = article["category"]
    kind = article["kind"]
    text = " ".join((title, context, article.get("standard", "")))
    linked = []
    for area in profile["areas"]:
        if (matches(area["topics"], title)
                or area["name"] in article.get("relevanceSignals", [])
                or (category in area["categories"] and matches(area["topics"], text))
                or (area.get("regions") and set(area["regions"]).intersection(article.get("regions", []))
                    and matches(profile.get("regionalOperationalTopics", r"construction|utility|road|power|permit|infrastructur|worker|safety|work zone"), text))):
            linked.append(area)
    regions = article.get("regions", [])
    primary = set(regions).intersection(profile["primaryRegions"])
    urgent = bool(article.get("document") and kind == "Final rule" and linked)
    urgent |= article["source"] == "CPSC" and kind == "Equipment recall"
    exception = profile["exceptions"].get(article["url"]) or ("Verified final rule or product recall" if urgent else "")
    impact = 12 if linked else 0
    if linked and (kind in {"Final rule", "Enforcement action", "Case study", "Appeal ruling", "Equipment recall"}
                   or article.get("relevanceImpactSignal") or matches(profile["impactTopics"], text)):
        impact = 25
    elif linked and kind in {"Proposed rule", "Guidance", "Agency guidance", "Regulatory notice"}:
        impact = 18
    age = (date.today() - date.fromisoformat(article["date"])).days
    continuing = any((article.get(field) or "") >= date.today().isoformat() for field in ("effective", "comment"))
    scores = dict(operation=35 if linked else 0, geography=20 if primary else 12 if linked else 0,
                  impact=impact, authority=authority, timeliness=10 if continuing or 0 <= age <= 14 else 5 if 0 <= age <= 90 else 0)
    score = sum(scores.values())
    thresholds = profile["thresholds"]
    rank = next((label for label, threshold in sorted(thresholds.items(), key=lambda pair: pair[1], reverse=True) if score >= threshold), "Below feed threshold")
    exposure = list(dict.fromkeys(area["exposure"] for area in linked))
    return dict(score=score, rating=rank, components=scores, areas=[area["name"] for area in linked],
                departments=list(dict.fromkeys(dept for area in linked for dept in area["departments"])),
                exposure=exposure, review=list(dict.fromkeys(area["review"] for area in linked)),
                geography="Primary jurisdiction" if primary else "Transferable or industry-wide" if linked else "See original reporting",
                explanation=("Covers " + ", ".join(area["name"] for area in linked) + " and " +
                             ("a primary jurisdiction." if primary else "may offer transferable guidance.") if linked else
                             "No specific operational topic was substantiated."),
                exception=exception)


# Acceptance is deliberately separate from ranking. It is shared by the normal
# archive and the hourly regulatory collector; rejected candidates stay counts.
from html import unescape
from source_reviews import trusted_publisher


def title_key(title):
    return " ".join(re.findall(r"\w+", unescape(title).casefold()))


def publisher_identity(registry, source_key, url):
    for name in [source_key, *registry.get("articlePublisherAliases", {}).get(source_key, [])]:
        if trusted_publisher(registry, name, url):
            return name
    return None


def acceptance_decision(article, profile, registry, source_key, *, today, score,
                        check_link, canonical, existing=(), check_duplicate=True):
    """Return (audit metadata, verified URL, rejection reason).

    Cheap deterministic checks precede the original-link request. A candidate
    must pass every rule, including the publisher check after redirection.
    """
    config = profile["acceptance"]
    try:
        publisher = publisher_identity(registry, source_key, article["url"])
    except ValueError:
        publisher = None
    if not publisher:
        return None, None, "untrustedPublisher"
    try:
        age = (today - date.fromisoformat(article["date"])).days
    except (TypeError, ValueError):
        return None, None, "outsideWindow"
    limit = config.get("sourceWindowsDays", {}).get(source_key, config["publicationWindowDays"])
    if not 0 <= age <= limit:
        return None, None, "outsideWindow"
    if score["score"] < config.get("minimumScore", profile["thresholds"]["Secondary intelligence"]):
        return None, None, "belowRelevance"
    key = canonical(article["url"])
    title = title_key(article["title"])
    repetitive = source_key in config.get("repeatableTitles", [])
    def duplicate(url):
        if not check_duplicate:
            return False
        return any(canonical(item["url"]) == url or
                   (title and not repetitive and title_key(item["title"]) == title) or
                   (article.get("document") and article["document"] == item.get("document"))
                   for item in existing)
    if duplicate(key):
        return None, None, "duplicate"
    try:
        verified = check_link(article["url"])
        if publisher_identity(registry, source_key, verified) != publisher:
            return None, None, "untrustedPublisher"
        verified_key = canonical(verified)
    except (ValueError, OSError):
        return None, None, "unverifiedLink"
    if duplicate(verified_key):
        return None, None, "duplicate"
    return {"decision":"auto", "version":config["version"], "score":score["score"],
            "explanation":score["explanation"], "publisher":publisher}, verified, None


def count_rejection(check, reason):
    counts = check.setdefault("rejections", {})
    counts[reason] = counts.get(reason, 0) + 1
    if reason == "duplicate":
        check["duplicates"] = check.get("duplicates", 0) + 1
    elif reason == "unverifiedLink":
        check["unverifiedLinks"] = check.get("unverifiedLinks", 0) + 1
    else:
        check["excluded"] = check.get("excluded", 0) + 1


def record_monitoring(data, checks, stamp, lane):
    """Keep seven calendar days of counts, never rejected article payloads."""
    from datetime import timedelta
    start = (date.fromisoformat(stamp[:10]) - timedelta(days=6)).isoformat()
    history = data.setdefault("monitoring", {}).setdefault("sourcePerformance", {})
    for entry in history.values():
        entry["days"] = {day:counts for day,counts in entry["days"].items() if day >= start}
    for check in checks:
        when = check.get("checkedAt") or stamp
        day = when[:10]
        key = lane + ":" + check["name"]
        entry = history.setdefault(key, {"days":{}})
        if entry.get("lastAttempt") == when:
            continue
        entry["lastAttempt"] = when
        bucket = entry["days"].setdefault(day, {"attempts":0,"failed":0,"added":0,"updated":0})
        bucket["attempts"] += 1
        bucket["failed"] += int(not check.get("ok") or bool(check.get("unverifiedLinks")))
        bucket["added"] += check.get("added") or 0
        bucket["updated"] += check.get("updated") or 0
