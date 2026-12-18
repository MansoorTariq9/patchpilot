from typing import Dict, List

SCENARIOS: List[Dict[str, str]] = [
    {
        "id": "booking-guard",
        "title": "Silent AM→PM Coercion & Double-Booking",
        "severity": "HIGH",
        "tag": "Voice AI · Calendar",
        "filename": "scheduler.py",
        "issue_description": (
            "Callers requesting '1 AM' are silently booked at 13:00 (1 PM), and concurrent "
            "requests occasionally overwrite an already-confirmed slot."
        ),
        "code": '''BUSINESS_SLOTS = {"09:00", "09:30", "10:00", "13:00", "14:00", "15:00"}

def normalize_slot(spoken_time: str) -> str:
    """Convert spoken time like '1 PM' or '9:30 AM' to 24h HH:MM."""
    t = spoken_time.strip().upper().replace(".", "")
    parts = t.replace("AM", "").replace("PM", "").strip().split(":")
    hour = int(parts[0])
    minute = int(parts[1]) if len(parts) > 1 else 0
    # BUG: Always shifts 1..8 to PM even when caller explicitly said AM
    if 1 <= hour <= 8:
        hour += 12
    return f"{hour:02d}:{minute:02d}"


def book_slot(bookings: dict, date: str, spoken_time: str, email: str) -> dict:
    slot = normalize_slot(spoken_time)
    if slot not in BUSINESS_SLOTS:
        return {"ok": False, "error": f"{slot} is outside business hours"}
    # BUG: Overwrites existing confirmed slot instead of rejecting conflict
    bookings[(date, slot)] = email.strip().lower()
    return {"ok": True, "date": date, "slot": slot, "email": bookings[(date, slot)]}
''',
        "tests": '''from scheduler import book_slot, normalize_slot

def test_does_not_coerce_am_to_pm():
    assert normalize_slot("1 AM") == "01:00"
    res = book_slot({}, "2026-12-20", "1 AM", "alex@acme.com")
    assert res["ok"] is False
    assert "outside business hours" in res["error"]

def test_valid_pm_booking():
    bookings = {}
    res = book_slot(bookings, "2026-12-20", "1 PM", "alex@acme.com")
    assert res["ok"] is True
    assert res["slot"] == "13:00"

def test_prevents_double_booking():
    bookings = {}
    first = book_slot(bookings, "2026-12-20", "9:30 AM", "first@acme.com")
    second = book_slot(bookings, "2026-12-20", "9:30 AM", "second@acme.com")
    assert first["ok"] is True
    assert second["ok"] is False
    assert bookings[("2026-12-20", "09:30")] == "first@acme.com"
''',
    },
    {
        "id": "rrf-fusion",
        "title": "RRF Hybrid Search Zero-Division & Rank Bug",
        "severity": "MEDIUM",
        "tag": "RAG · Retrieval",
        "filename": "retrieval.py",
        "issue_description": (
            "Hybrid search fails to boost documents appearing in both dense and BM25 lists, "
            "and returns unsorted results when top_k is applied."
        ),
        "code": '''def reciprocal_rank_fusion(dense_ids: list[str], bm25_ids: list[str], k: int = 60, top_k: int = 3) -> list[dict]:
    """Merge dense vector and BM25 lexical rankings using Reciprocal Rank Fusion."""
    scores = {}

    for rank, doc_id in enumerate(dense_ids):
        # BUG 1: 0-based rank + overwrites instead of accumulating scores
        scores[doc_id] = 1.0 / (k + rank)

    for rank, doc_id in enumerate(bm25_ids):
        # BUG 2: Overwrites dense score when doc appears in both lists
        scores[doc_id] = 1.0 / (k + rank)

    # BUG 3: Sorts ascending instead of descending
    ranked = sorted(scores.items(), key=lambda x: x[1])[:top_k]
    return [{"id": doc_id, "score": round(score, 6)} for doc_id, score in ranked]
''',
        "tests": '''from retrieval import reciprocal_rank_fusion

def test_dual_match_ranks_highest():
    dense = ["doc_a", "doc_b", "doc_c"]
    bm25 = ["doc_b", "doc_d", "doc_a"]
    out = reciprocal_rank_fusion(dense, bm25, k=60, top_k=3)
    assert out[0]["id"] == "doc_b"
    assert out[0]["score"] > out[1]["score"]

def test_uses_one_based_ranks_and_accumulates():
    out = reciprocal_rank_fusion(["x"], ["x"], k=60, top_k=1)
    expected = round(2.0 / 61.0, 6)
    assert out[0]["score"] == expected

def test_handles_empty_lists():
    assert reciprocal_rank_fusion([], [], top_k=3) == []
''',
    },
    {
        "id": "email-normalizer",
        "title": "Spoken Email Normalizer Strips Valid Dots",
        "severity": "MEDIUM",
        "tag": "NLP · Parsing",
        "filename": "normalizer.py",
        "issue_description": (
            "Voice transcripts like 'alex dot smith nine at gmail dot com' are producing "
            "malformed emails or crashing validation when extra punctuation appears."
        ),
        "code": '''import re

SPOKEN_DIGITS = {"zero": "0", "one": "1", "two": "2", "nine": "9"}

def normalize_spoken_email(raw: str) -> str:
    """Convert spoken transcript email into lowercase RFC-valid address."""
    s = raw.strip().lower()
    # BUG: Naive replace corrupts words containing 'at' or 'dot' (e.g. 'nathan', 'dotnet')
    s = s.replace("at", "@").replace("dot", ".")
    for word, digit in SPOKEN_DIGITS.items():
        s = s.replace(word, digit)
    return s.replace(" ", "")
''',
        "tests": '''from normalizer import normalize_spoken_email

def test_basic_spoken_email():
    assert normalize_spoken_email("mansoor tariq nine at gmail dot com") == "mansoortariq9@gmail.com"

def test_preserves_substrings_containing_at_and_dot():
    assert normalize_spoken_email("nathan dot stone at acme dot io") == "nathan.stone@acme.io"

def test_handles_mixed_case_and_spaces():
    assert normalize_spoken_email("  Alex  Zero AT Example DOT Org ") == "alex0@example.org"
''',
    },
]


def get_scenarios() -> List[Dict[str, str]]:
    return SCENARIOS
