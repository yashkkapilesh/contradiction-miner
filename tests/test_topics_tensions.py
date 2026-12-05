import unittest

from contradiction_miner.lexicon import Lexicon
from contradiction_miner.models import Claim, Topic
from contradiction_miner.tensions import TensionConfig, analyze_topics
from contradiction_miner.topics import agglomerate, claim_terms, cosine, group_topics, tfidf_vectors


def claim(cid, participant, segment, stance, quote="x", topic="T01"):
    c = Claim(cid, "d.txt", participant, segment, {}, [1], quote, float(stance), stance, 1.0, [])
    c.verified = True
    c.topic_id = topic
    return c


class TopicTests(unittest.TestCase):
    def test_terms_drop_stopwords_and_canonicalise_concepts(self):
        terms = claim_terms("I really want cheaper per-seat pricing", Lexicon())
        self.assertEqual(terms, ["pricing", "pricing", "pricing"])

    def test_tfidf_cosine_bounds(self):
        v = tfidf_vectors([["a", "b"], ["a", "b"], ["c"]])
        self.assertAlmostEqual(cosine(v[0], v[1]), 1.0)
        self.assertEqual(cosine(v[0], v[2]), 0.0)

    def test_agglomerate_threshold(self):
        v = tfidf_vectors([["alerts", "noisy"], ["alerts", "sla"], ["price", "seat"], ["price", "fair"]])
        self.assertEqual(agglomerate(v, 0.2), [[0, 1], [2, 3]])
        self.assertEqual(len(agglomerate(v, 0.99)), 4)

    def test_group_topics_is_deterministic(self):
        quotes = ["Too many notifications every day.", "The alerts are essential for escalations.",
                  "Per-seat pricing is too expensive.", "The price is fair for us.", "Lunch was great today."]
        def build():
            return [Claim(f"C{i}", "d", f"P{i}", "S", {}, [1], q, 0, 0, 0, []) for i, q in enumerate(quotes)]
        a, b = build(), build()
        ta, tb = group_topics(a), group_topics(b)
        self.assertEqual([(t.label, t.claim_ids) for t in ta], [(t.label, t.claim_ids) for t in tb])
        self.assertEqual({t.label for t in ta}, {"notifications", "pricing"})


class TensionTests(unittest.TestCase):
    def test_segment_split_scores_high(self):
        claims = [claim("C1", "A1", "Ent", 1), claim("C2", "A2", "Ent", 1), claim("C3", "A3", "Ent", 1),
                  claim("C4", "B1", "SMB", -1), claim("C5", "B2", "SMB", -1), claim("C6", "B3", "SMB", -1)]
        topic = Topic("T01", "notifications", [], [c.id for c in claims])
        tensions, consensus = analyze_topics([topic], claims)
        self.assertEqual(len(tensions), 1)
        t = tensions[0]
        self.assertEqual((t.balance, t.coverage, t.separation, t.strength), (1.0, 1.0, 1.0, 100.0))
        self.assertIn("Ent are for notifications", t.headline)
        self.assertEqual(consensus, [])

    def test_within_segment_split_scores_half(self):
        claims = [claim("C1", "A1", "Ent", 1), claim("C2", "A2", "SMB", 1), claim("C3", "A3", "Ent", -1),
                  claim("C4", "A4", "SMB", -1), claim("C5", "A5", "Ent", 1), claim("C6", "A6", "SMB", -1),
                  claim("C7", "A7", "Ent", -1), claim("C8", "A8", "SMB", 1)]
        tensions, _ = analyze_topics([Topic("T01", "ai", [], [c.id for c in claims])], claims)
        self.assertEqual(tensions[0].separation, 0.0)
        self.assertEqual(tensions[0].strength, 50.0)
        self.assertIn("Split on ai", tensions[0].headline)

    def test_consensus_and_mixed_participant(self):
        claims = [claim("C1", "A1", "Ent", -1), claim("C2", "A2", "SMB", -1), claim("C3", "A3", "SMB", -1),
                  claim("C4", "A4", "SMB", 1), claim("C5", "A4", "SMB", -1)]
        tensions, consensus = analyze_topics([Topic("T01", "search", [], [c.id for c in claims])], claims)
        self.assertEqual(tensions, [])
        self.assertEqual(consensus[0].stance, -1)
        self.assertEqual(consensus[0].agreement, 1.0)

    def test_unverified_claims_are_ignored(self):
        claims = [claim("C1", "A1", "Ent", 1), claim("C2", "B1", "SMB", -1)]
        claims[1].verified = False
        tensions, _ = analyze_topics([Topic("T01", "x", [], ["C1", "C2"])], claims)
        self.assertEqual(tensions, [])

    def test_min_strength_filters(self):
        claims = [claim("C1", "A1", "Ent", 1), claim("C2", "B1", "SMB", -1)]
        topic = Topic("T01", "x", [], ["C1", "C2"])
        self.assertEqual(len(analyze_topics([topic], claims, TensionConfig(min_strength=0))[0]), 1)
        self.assertEqual(len(analyze_topics([topic], claims, TensionConfig(min_strength=50))[0]), 0)


if __name__ == "__main__":
    unittest.main()
