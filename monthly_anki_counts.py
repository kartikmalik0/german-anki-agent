#!/usr/bin/env python3
"""Report new cards and review cards due next month in Anki."""

from collections import Counter
from datetime import date
import json
import sys
import urllib.error
import urllib.request


ANKI_URL = "http://127.0.0.1:8765"


def anki(action, **params):
    payload = json.dumps(
        {"action": action, "version": 6, "params": params}
    ).encode("utf-8")
    request = urllib.request.Request(
        ANKI_URL, payload, {"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            data = json.load(response)
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        raise RuntimeError(
            "Cannot connect to AnkiConnect. Open Anki and make sure the "
            "AnkiConnect add-on is installed."
        ) from reason

    if data.get("error"):
        raise RuntimeError(f"AnkiConnect error: {data['error']}")
    return data["result"]


def next_month_due_range(today=None):
    """Return next month's label and Anki's inclusive due-day range."""
    today = today or date.today()
    if today.month == 12:
        first_day = date(today.year + 1, 1, 1)
    else:
        first_day = date(today.year, today.month + 1, 1)

    if first_day.month == 12:
        month_after = date(first_day.year + 1, 1, 1)
    else:
        month_after = date(first_day.year, first_day.month + 1, 1)

    start_offset = (first_day - today).days
    end_offset = (month_after - today).days - 1
    return first_day.strftime("%B %Y"), start_offset, end_offset


def counts_by_deck(card_ids):
    """Return card counts grouped by their current Anki deck."""
    if not card_ids:
        return Counter()

    cards = anki("cardsInfo", cards=[int(card_id) for card_id in card_ids])
    if not isinstance(cards, list):
        raise RuntimeError("AnkiConnect returned unexpected card information.")

    counts = Counter()
    for card in cards:
        deck = card.get("deckName")
        if not isinstance(deck, str) or not deck:
            raise RuntimeError("AnkiConnect returned a card without a deck name.")
        counts[deck] += 1
    return counts


def get_monthly_counts(today=None):
    """Return deck names, new-card counts, review counts, and month label."""
    month_label, start_offset, end_offset = next_month_due_range(today)
    decks = anki("deckNames")
    if not isinstance(decks, list) or any(not isinstance(deck, str) for deck in decks):
        raise RuntimeError("AnkiConnect returned unexpected deck names.")

    new_card_ids = anki("findCards", query="is:new")
    review_query = (
        f"is:review prop:due>={start_offset} prop:due<={end_offset}"
    )
    review_card_ids = anki("findCards", query=review_query)
    if not isinstance(new_card_ids, list) or not isinstance(review_card_ids, list):
        raise RuntimeError("AnkiConnect returned unexpected card IDs.")

    new_counts = counts_by_deck(new_card_ids)
    review_counts = counts_by_deck(review_card_ids)
    deck_names = sorted(set(decks) | set(new_counts) | set(review_counts))
    return deck_names, new_counts, review_counts, month_label


def format_report(decks, new_counts, review_counts, month_label):
    lines = [
        f"Anki card counts for {month_label}",
        "",
        f"{'Deck':<35} {'New remaining':>14} {'Reviews due':>12}",
        "-" * 64,
    ]
    for deck in decks:
        lines.append(
            f"{deck:<35} {new_counts.get(deck, 0):>14} "
            f"{review_counts.get(deck, 0):>12}"
        )

    lines.extend(
        [
            "-" * 64,
            f"{'TOTAL':<35} {sum(new_counts.values()):>14} "
            f"{sum(review_counts.values()):>12}",
            "",
            "New remaining counts every currently new card. Reviews due counts",
            f"currently scheduled review cards due during {month_label}; it does",
            "not predict reviews created by learning new cards.",
        ]
    )
    return "\n".join(lines)


def main():
    try:
        decks, new_counts, review_counts, month_label = get_monthly_counts()
        print(format_report(decks, new_counts, review_counts, month_label))
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
