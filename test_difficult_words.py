import unittest
from datetime import date, datetime
from unittest.mock import call, patch

import difficult_words


class DifficultWordsTests(unittest.TestCase):
    def test_counts_only_todays_again_and_hard_reviews(self):
        today = date(2026, 12, 21)
        today_timestamp = int(datetime(2026, 12, 21, 10).timestamp() * 1000)
        yesterday_timestamp = int(datetime(2026, 12, 20, 10).timestamp() * 1000)

        counts = difficult_words.difficult_review_counts(
            {
                10: [
                    {"id": today_timestamp, "ease": 1},
                    {"id": today_timestamp, "ease": 2},
                    {"id": today_timestamp, "ease": 3},
                    {"id": yesterday_timestamp, "ease": 1},
                ],
                20: [{"id": today_timestamp, "ease": 3}],
            },
            today=today,
        )

        self.assertEqual(counts, {10: {1: 1, 2: 1}})

    def test_extracts_the_word_from_generated_card_front(self):
        card = {
            "fields": {
                "Front": {
                    "value": "Der Hund ist hier.<br><br><b>Hund</b>",
                },
            },
        }

        self.assertEqual(difficult_words.vocabulary_word(card), "Hund")

    def test_extracts_a_word_from_basic_card_back_when_front_has_no_bold(self):
        card = {
            "fields": {
                "Front": {"value": "Haus"},
                "Back": {"value": "<b>das Haus</b><br>house"},
            },
        }

        self.assertEqual(difficult_words.vocabulary_word(card), "das Haus")

    @patch("difficult_words.anki")
    def test_cards_info_receives_integer_ids_from_review_history(self, anki):
        card_id = 123
        review_id = int(datetime.now().timestamp() * 1000)
        anki.side_effect = [
            [card_id],
            {str(card_id): [{"id": review_id, "ease": 1}]},
            [
                {
                    "cardId": card_id,
                    "fields": {"Front": {"value": "<b>Hund</b>"}},
                }
            ],
        ]

        words = difficult_words.get_difficult_words(
            limit=5, decks=["German Vocab"], percentages=[100]
        )

        self.assertEqual(words, [("Hund", {1: 1, 2: 0}, "German Vocab")])
        self.assertEqual(
            anki.call_args_list,
            [
                call("findCards", query='rated:1 deck:"German Vocab"'),
                call("getReviewsOfCards", cards=[card_id]),
                call("cardsInfo", cards=[card_id]),
            ],
        )

    def test_selects_configured_percentage_mix_and_redistributes_shortage(self):
        decks = ["DW Nicos Weg A1", "German Vocab"]
        counts = [{1: 1, 2: 0}, {1: 0, 2: 1}]

        with patch.object(
            difficult_words,
            "get_difficult_words_for_deck",
            side_effect=[
                [(f"DW {i}", counts[0], decks[0]) for i in range(10)],
                [(f"Vocab {i}", counts[1], decks[1]) for i in range(10)],
            ],
        ):
            words = difficult_words.get_difficult_words(
                limit=10, decks=decks, percentages=[20, 80]
            )

        self.assertEqual(sum(word[2] == decks[0] for word in words), 2)
        self.assertEqual(sum(word[2] == decks[1] for word in words), 8)

        with patch.object(
            difficult_words,
            "get_difficult_words_for_deck",
            side_effect=[
                [("DW only", counts[0], decks[0])],
                [(f"Vocab {i}", counts[1], decks[1]) for i in range(10)],
            ],
        ):
            words = difficult_words.get_difficult_words(
                limit=10, decks=decks, percentages=[20, 80]
            )

        self.assertEqual(len(words), 10)
        self.assertEqual(sum(word[2] == decks[0] for word in words), 1)
        self.assertEqual(sum(word[2] == decks[1] for word in words), 9)

    def test_load_settings_rejects_percentage_total_that_is_not_100(self):
        with (
            patch.object(difficult_words, "load_env_values", return_value={
                "DIFFICULT_WORDS_LIMIT": "10",
                "DIFFICULT_WORDS_DECKS": "DW Nicos Weg A1,German Vocab",
                "DIFFICULT_WORDS_PERCENTAGES": "20,70",
            }),
            patch.dict("os.environ", {}, clear=True),
        ):
            with self.assertRaisesRegex(RuntimeError, "add up to 100"):
                difficult_words.load_settings()

    def test_formats_results_grouped_by_deck_with_rating_explanations(self):
        results = difficult_words.format_results(
            [
                ("Hund", {1: 2, 2: 0}, "DW Nicos Weg A1"),
                ("Haus", {1: 0, 2: 1}, "German Vocab"),
            ],
            limit=10,
            decks=["DW Nicos Weg A1", "German Vocab"],
            today=date(2026, 12, 21),
        )

        self.assertIn("Found 2 of 10 requested.", results)
        self.assertIn("DW Nicos Weg A1 - 1 word(s):", results)
        self.assertIn("1. Hund - Again x2", results)
        self.assertIn("German Vocab - 1 word(s):", results)
        self.assertIn("1. Haus - Hard x1", results)


if __name__ == "__main__":
    unittest.main()
