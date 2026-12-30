import unittest
from datetime import date
from unittest.mock import call, patch

import monthly_anki_counts


class MonthlyAnkiCountsTests(unittest.TestCase):
    def test_due_range_covers_next_calendar_month(self):
        self.assertEqual(
            monthly_anki_counts.next_month_due_range(date(2026, 12, 30)),
            ("January 2027", 2, 32),
        )
        self.assertEqual(
            monthly_anki_counts.next_month_due_range(date(2027, 1, 15)),
            ("February 2027", 17, 44),
        )

    @patch("monthly_anki_counts.anki")
    def test_counts_new_cards_and_next_month_reviews_by_actual_deck(self, anki):
        anki.side_effect = [
            ["German", "German::Verbs"],
            [1, 2, 3],
            [4, 5],
            [
                {"deckName": "German"},
                {"deckName": "German::Verbs"},
                {"deckName": "German"},
            ],
            [
                {"deckName": "German::Verbs"},
                {"deckName": "German"},
            ],
        ]

        result = monthly_anki_counts.get_monthly_counts(date(2026, 12, 30))

        self.assertEqual(
            result,
            (
                ["German", "German::Verbs"],
                {"German": 2, "German::Verbs": 1},
                {"German": 1, "German::Verbs": 1},
                "January 2027",
            ),
        )
        self.assertEqual(
            anki.call_args_list,
            [
                call("deckNames"),
                call("findCards", query="is:new"),
                call(
                    "findCards",
                    query="is:review prop:due>=2 prop:due<=32",
                ),
                call("cardsInfo", cards=[1, 2, 3]),
                call("cardsInfo", cards=[4, 5]),
            ],
        )

    def test_report_includes_deck_counts_and_totals(self):
        report = monthly_anki_counts.format_report(
            ["German", "German::Verbs"],
            {"German": 3, "German::Verbs": 2},
            {"German": 7, "German::Verbs": 1},
            "January 2027",
        )

        self.assertRegex(report, r"(?m)^German\s+3\s+7$")
        self.assertRegex(report, r"(?m)^TOTAL\s+5\s+8$")
        self.assertIn("currently scheduled review cards due during January 2027", report)


if __name__ == "__main__":
    unittest.main()
