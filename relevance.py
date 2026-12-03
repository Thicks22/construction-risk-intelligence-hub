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
                or (area.get("regions") and set(area["regions"]).intersection(article.get("regions", [])))):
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
