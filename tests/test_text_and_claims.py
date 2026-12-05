import unittest

from contradiction_miner.claims import extract_claims, is_claim, score_polarity
from contradiction_miner.lexicon import Lexicon
from contradiction_miner.models import Utterance
from contradiction_miner.text import normalize, split_sentences, stem, tokenize


class TextTests(unittest.TestCase):
    def test_normalize_quotes_and_whitespace(self):
        self.assertEqual(normalize("It’s  “fine”\n now — ok"), 'It\'s "fine" now - ok')

    def test_tokenize_keeps_contractions(self):
        self.assertEqual(tokenize("I don't want per-seat pricing!"), ["i", "don't", "want", "per-seat", "pricing"])

    def test_split_sentences_spans_are_verbatim(self):
        text = 'I love it. But "pricing is steep!" Really? Yes.'
        parts = [text[a:b] for a, b in split_sentences(text)]
        self.assertEqual(parts, ["I love it.", 'But "pricing is steep!"', "Really?", "Yes."])

    def test_stem(self):
        self.assertEqual(stem("notifications"), "notification")
        self.assertEqual(stem("replies"), "reply")
        self.assertEqual(stem("class"), "class")


class PolarityTests(unittest.TestCase):
    def test_positive_and_negative(self):
        self.assertEqual(score_polarity("The SLA alerts are essential for us.").stance, 1)
        self.assertEqual(score_polarity("There are too many notifications.").stance, -1)

    def test_negation_flips_first_term_only(self):
        pol = score_polarity("I don't want a mandatory onboarding call, I just want a checklist.")
        self.assertEqual(pol.stance, -1)
        self.assertIn("NOT want", pol.markers)

    def test_not_enough_means_wants_more(self):
        self.assertEqual(score_polarity("There are not enough integrations for our stack.").stance, 1)

    def test_not_fewer_is_for(self):
        self.assertEqual(score_polarity("We need more notifications for escalations, not fewer.").stance, 1)

    def test_booster_increases_intensity(self):
        plain = score_polarity("The pricing is too expensive.")
        boosted = score_polarity("The pricing is way too expensive.")
        self.assertLess(boosted.score, plain.score)

    def test_contrast_weights_second_clause(self):
        self.assertEqual(score_polarity("The alerts are great but there are way too many of them.").stance, -1)

    def test_bare_too_adjective_is_negative(self):
        self.assertEqual(score_polarity("The onboarding flow is too fiddly for us.").stance, -1)

    def test_more_than_is_neutral(self):
        pol = score_polarity("Adding seats costs us more than our design software.")
        self.assertEqual(pol.stance, 0)

    def test_config_extends_lexicon(self):
        lex = Lexicon()
        lex.positive_words["snappy"] = 1.0
        self.assertEqual(score_polarity("Search feels snappy now.", lex).stance, 1)


class ClaimTests(unittest.TestCase):
    def test_questions_and_short_sentences_are_not_claims(self):
        lex = Lexicon()
        self.assertFalse(is_claim("Do you want more alerts?", lex))
        self.assertFalse(is_claim("Too slow.", lex))
        self.assertTrue(is_claim("I want a flat price for small teams.", lex))

    def test_extract_skips_interviewer_and_maps_lines(self):
        utts = [
            Utterance("a.txt", "Sam", "Sam", [(1, "Do you want more alerts? I love asking.")], {}, True),
            Utterance("a.txt", "Ann", "P1", [(2, "I hate the alerts, honestly."), (3, "We need fewer pings.")],
                      {"segment": "SMB"}),
        ]
        claims = extract_claims(utts)
        self.assertEqual([c.quote for c in claims], ["I hate the alerts, honestly.", "We need fewer pings."])
        self.assertEqual(claims[0].lines, [2])
        self.assertEqual(claims[1].lines, [3])
        self.assertEqual(claims[0].segment, "SMB")


if __name__ == "__main__":
    unittest.main()
