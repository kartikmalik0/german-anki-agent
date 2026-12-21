#!/usr/bin/env python3
"""Print vocabulary rated Again or Hard in Anki today."""

import argparse
from datetime import date, datetime
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request


ANKI_URL = "http://127.0.0.1:8765"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(SCRIPT_DIR, ".env")
DEFAULT_LIMIT = 5
DEFAULT_DECKS = ["DW Nicos Weg A1", "German Vocab"]
DEFAULT_PERCENTAGES = [20, 80]
BOLD_TAG_RE = re.compile(r"<(?:b|strong)\b[^>]*>(.*?)</(?:b|strong)>", re.I | re.S)
TAG_RE = re.compile(r"<[^>]*>")


def load_env_values():
    values = {}
    if not os.path.isfile(ENV_FILE):
        return values

    with open(ENV_FILE, encoding="utf-8") as env_file:
        for raw_line in env_file:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export "):].strip()
            name, separator, value = line.partition("=")
            if not separator:
                continue
            values[name.strip()] = value.strip().strip("\"'")
    return values


def load_settings():
    env_values = load_env_values()

    def get_value(name, default):
        return os.environ.get(name, env_values.get(name, default))

    try:
        limit = int(get_value("DIFFICULT_WORDS_LIMIT", str(DEFAULT_LIMIT)))
        decks = [
            deck.strip()
            for deck in get_value(
                "DIFFICULT_WORDS_DECKS", ",".join(DEFAULT_DECKS)
            ).split(",")
        ]
        percentages = [
            int(value.strip())
            for value in get_value(
                "DIFFICULT_WORDS_PERCENTAGES",
                ",".join(str(value) for value in DEFAULT_PERCENTAGES),
            ).split(",")
        ]
    except ValueError as exc:
        raise RuntimeError(
            "DIFFICULT_WORDS_LIMIT and DIFFICULT_WORDS_PERCENTAGES must be integers."
        ) from exc

    if limit < 1:
        raise RuntimeError("DIFFICULT_WORDS_LIMIT must be at least 1.")
    if not decks or any(not deck for deck in decks):
        raise RuntimeError("DIFFICULT_WORDS_DECKS must contain deck names.")
    if len({deck.casefold() for deck in decks}) != len(decks):
        raise RuntimeError("DIFFICULT_WORDS_DECKS must not contain duplicates.")
    if len(percentages) != len(decks):
        raise RuntimeError(
            "Set one DIFFICULT_WORDS_PERCENTAGES value for each deck, in order."
        )
    if any(value < 0 for value in percentages) or sum(percentages) != 100:
        raise RuntimeError(
            "DIFFICULT_WORDS_PERCENTAGES must be non-negative and add up to 100."
        )

    return limit, decks, percentages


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


def difficult_review_counts(reviews_by_card, today=None):
    """Return counts of today's Again and Hard ratings, keyed by card ID."""
    today = today or date.today()
    result = {}

    for card_id, reviews in reviews_by_card.items():
        counts = {1: 0, 2: 0}
        for review in reviews:
            ease = review.get("ease")
            timestamp = review.get("id", review.get("reviewTime"))
            if ease not in counts or not isinstance(timestamp, (int, float)):
                continue
            review_date = datetime.fromtimestamp(timestamp / 1000).date()
            if review_date == today:
                counts[ease] += 1
        if counts[1] or counts[2]:
            result[card_id] = counts

    return result


def field_value(fields, name):
    value = fields.get(name, "")
    if isinstance(value, dict):
        value = value.get("value", "")
    return str(value)


def plain_text(value):
    return " ".join(html.unescape(TAG_RE.sub(" ", value)).split())


def vocabulary_word(card):
    fields = card.get("fields", {})
    front = field_value(fields, "Front")
    back = field_value(fields, "Back")

    bold_words = BOLD_TAG_RE.findall(front)
    if bold_words:
        return plain_text(bold_words[-1])

    bold_words = BOLD_TAG_RE.findall(back)
    if bold_words:
        return plain_text(bold_words[0])

    return plain_text(front) or plain_text(back)


def deck_query(deck):
    escaped_deck = deck.replace("\\", "\\\\").replace('"', '\\"')
    return f'rated:1 deck:"{escaped_deck}"'


def get_difficult_words_for_deck(deck):
    card_ids = anki("findCards", query=deck_query(deck))
    if not card_ids:
        return []

    reviews = anki("getReviewsOfCards", cards=card_ids)
    if not isinstance(reviews, dict):
        raise RuntimeError("AnkiConnect returned unexpected review history.")

    counts = difficult_review_counts(reviews)
    if not counts:
        return []

    cards = anki("cardsInfo", cards=[int(card_id) for card_id in counts])
    if not isinstance(cards, list):
        raise RuntimeError("AnkiConnect returned unexpected card information.")

    results = []
    count_by_id = {str(card_id): value for card_id, value in counts.items()}
    for card in cards:
        word = vocabulary_word(card)
        if not word:
            continue
        card_counts = count_by_id.get(str(card.get("cardId")), {})
        results.append((word, card_counts, deck))

    results.sort(
        key=lambda item: (
            -item[1].get(1, 0),
            -item[1].get(2, 0),
            item[0].casefold(),
        )
    )
    return results


def get_difficult_words(limit, decks, percentages):
    candidates_by_deck = []
    seen_words = set()
    for deck in decks:
        candidates = []
        for word, counts, candidate_deck in get_difficult_words_for_deck(deck):
            key = word.casefold()
            if key in seen_words:
                continue
            seen_words.add(key)
            candidates.append((word, counts, candidate_deck))
        candidates_by_deck.append(candidates)

    selected = []
    selected_per_deck = [0] * len(decks)
    positions = [0] * len(decks)
    while len(selected) < limit:
        available = [
            index
            for index, candidates in enumerate(candidates_by_deck)
            if positions[index] < len(candidates) and percentages[index] > 0
        ]
        if not available:
            break
        index = min(
            available,
            key=lambda item: (
                (selected_per_deck[item] + 1) / percentages[item],
                item,
            ),
        )
        selected.append(candidates_by_deck[index][positions[index]])
        positions[index] += 1
        selected_per_deck[index] += 1

    return selected


def format_results(words, limit, decks, today=None):
    today = today or date.today()
    if not words:
        deck_list = ", ".join(decks)
        return (
            f"No words rated Again or Hard were found today "
            f"({today.isoformat()}) in: {deck_list}."
        )

    grouped = {deck: [] for deck in decks}
    for word, counts, deck in words:
        grouped.setdefault(deck, []).append((word, counts))

    lines = [
        f"Difficult words for {today.isoformat()}",
        f"Found {len(words)} of {limit} requested. (Again = forgot; Hard = difficult)",
    ]
    for deck, entries in grouped.items():
        if not entries:
            continue
        lines.extend(["", f"{deck} - {len(entries)} word(s):"])
        for index, (word, counts) in enumerate(entries, start=1):
            ratings = []
            if counts.get(1):
                ratings.append(f"Again x{counts[1]}")
            if counts.get(2):
                ratings.append(f"Hard x{counts[2]}")
            lines.append(f"  {index}. {word} - {', '.join(ratings)}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Show today's Again/Hard words from configured Anki decks."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="override the total word limit from .env",
    )
    args = parser.parse_args()

    try:
        configured_limit, decks, percentages = load_settings()
        limit = args.limit if args.limit is not None else configured_limit
        if limit < 1:
            raise RuntimeError("The word limit must be at least 1.")
        words = get_difficult_words(limit, decks, percentages)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(format_results(words, limit, decks))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
