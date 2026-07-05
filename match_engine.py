"""
Two-stage matching engine.

STAGE 1 (resolve): LLM sees only the fixed capability taxonomy (small,
constant size regardless of how many projects are in the graph) and maps
the free-text requirement to capability id(s).

STAGE 2 (rank): LLM sees only the narrowed candidate projects returned by
the graph's indexed lookup (bounded to max_results, e.g. 10-20) and scores
+ explains them.

This is the design that scales: neither LLM call's input size grows with
total graph size. Compare with the naive approach (dump the whole graph
into the prompt every time), benchmarked in build_and_test.py.

Requires ANTHROPIC_API_KEY in the environment to make real calls. Falls
back to a clearly-labeled offline heuristic otherwise, so the rest of the
pipeline is still testable without a key.
"""

import json
import os
import urllib.request

MODEL = "claude-sonnet-4-6"


def _call_claude(system_prompt, user_message):
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return None  # signals caller to use offline fallback

    body = json.dumps({
        "model": MODEL,
        "max_tokens": 500,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_message}],
    }).encode()

    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=body,
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())
    text = "".join(b["text"] for b in data.get("content", []) if b.get("type") == "text")
    return text.replace("```json", "").replace("```", "").strip()


def resolve_capabilities(requirement_text, taxonomy):
    """STAGE 1 — bounded by taxonomy size, not graph size."""
    system = (
        "You map a plain-language requirement to capability ids from this fixed taxonomy:\n"
        f"{json.dumps(taxonomy)}\n\n"
        "Respond with STRICT JSON only: {\"capability_ids\": [\"...\"], \"confidence\": \"high|low\", "
        "\"clarifying_question\": \"...\" }\n"
        "If confidence is low, include a short clarifying_question with a couple of likely options "
        "embedded in the text; otherwise set clarifying_question to null."
    )
    raw = _call_claude(system, requirement_text)
    if raw is None:
        return _offline_resolve(requirement_text, taxonomy)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return _offline_resolve(requirement_text, taxonomy)


def _offline_resolve(requirement_text, taxonomy):
    """Keyword fallback — NOT the real logic, just keeps the pipeline runnable without a key."""
    t = requirement_text.lower()
    hits = []
    for cap in taxonomy:
        words = cap["label"].lower().split() + cap["id"].split("-")
        if any(w in t for w in words if len(w) > 3):
            hits.append(cap["id"])
    if not hits:
        hits = ["web-scraping-browser"]
    return {"capability_ids": hits[:2], "confidence": "low", "clarifying_question": None,
            "note": "OFFLINE FALLBACK — set ANTHROPIC_API_KEY for real resolution"}


def rank_and_explain(requirement_text, candidate_projects):
    """STAGE 2 — bounded by len(candidate_projects), not total graph size."""
    if not candidate_projects:
        return []
    system = (
        "You score how well each candidate project matches the stated requirement, based on "
        "genuine capability/tool overlap, not surface text similarity. "
        "Respond with STRICT JSON only: {\"matches\": [{\"id\": \"...\", \"score\": 0-100, "
        "\"reasoning\": \"...\"}]}, sorted by score descending, top 3 max."
    )
    user_msg = f"Requirement: {requirement_text}\n\nCandidates:\n{json.dumps(candidate_projects)}"
    raw = _call_claude(system, user_msg)
    if raw is None:
        return _offline_rank(candidate_projects)
    try:
        return json.loads(raw).get("matches", [])
    except json.JSONDecodeError:
        return _offline_rank(candidate_projects)


def _offline_rank(candidate_projects):
    return [{"id": p["id"], "score": 60, "reasoning": "OFFLINE FALLBACK — set ANTHROPIC_API_KEY for real reasoning"}
            for p in candidate_projects[:3]]
