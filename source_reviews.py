"""Repository-backed source verification decisions."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent
LEDGER = ROOT / "source-reviews.json"


def load_history():
    return json.loads(LEDGER.read_text())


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
    entry = {key: request[key] for key in ("id", "name", "category", "website", "inspectUrl", "reason", "scope")}
    entry.update(decision=decision, note=note, reviewer=reviewer,
                 reviewedAt=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return [*history, entry]


if __name__ == "__main__":
    requests = json.loads((ROOT / "sources.json").read_text()).get("verificationRequests", {})
    history = record_decision(requests, load_history(), os.environ["REVIEW_ID"],
                              os.environ["REVIEW_DECISION"], os.environ["REVIEW_NOTE"],
                              os.environ["REVIEWER"])
    LEDGER.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n")
