import tempfile
import unittest
from pathlib import Path

from contradiction_miner.ingest import IngestOptions, load, load_segments, parse_front_matter
from contradiction_miner.lexicon import INTERVIEWER_NAMES
from contradiction_miner.models import Claim, SourceDoc
from contradiction_miner.redact import Redactor
from contradiction_miner.verify import locate_quote, verify_claims
from helpers import write

OPTS = IngestOptions(interviewer_names=set(INTERVIEWER_NAMES))


class IngestTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_front_matter(self):
        meta, skip = parse_front_matter(["---", "participant: P9", "segment: SMB", "---", "body"])
        self.assertEqual(meta, {"participant": "P9", "segment": "SMB"})
        self.assertEqual(skip, 4)

    def test_markdown_transcript_with_speakers(self):
        write(self.tmp, "p.md", "---\nparticipant: P1\ninterviewer: Sam\n---\n# Title\n"
              "Sam: What do you think?\nAnn: I hate the alerts.\nThey are noisy.\n\nAnn: Second turn.\n")
        _docs, utts = load([self.tmp], OPTS)
        ann = [u for u in utts if not u.is_interviewer]
        self.assertEqual(len(ann), 2)
        self.assertEqual(ann[0].participant, "P1")
        self.assertEqual(ann[0].fragments, [(7, "I hate the alerts."), (8, "They are noisy.")])
        self.assertTrue(any(u.is_interviewer for u in utts))

    def test_interviewer_auto_detected_by_questions(self):
        write(self.tmp, "p.txt", "Kim: Why?\nAnn: I love it.\nKim: And pricing?\nAnn: Too steep for us.\n")
        _, utts = load([self.tmp], OPTS)
        self.assertEqual({u.speaker for u in utts if u.is_interviewer}, {"Kim"})

    def test_vtt_voice_tags_and_multiline_cue(self):
        write(self.tmp, "c.vtt", "WEBVTT\n\n1\n00:00:01.000 --> 00:00:03.000\n<v Lena>I hate the notification\n"
              "sounds a lot.\n\n2\n00:00:04.000 --> 00:00:05.000\n<v Interviewer>Why?\n")
        docs, utts = load([self.tmp], OPTS)
        lena = next(u for u in utts if u.speaker == "Lena")
        self.assertEqual(lena.text, "I hate the notification sounds a lot.")
        self.assertEqual(docs["c.vtt"].lines[5], "I hate the notification")

    def test_srt(self):
        write(self.tmp, "c.srt", "1\n00:00:00,500 --> 00:00:04,000\nDev: The alerts are critical for us.\n")
        _, utts = load([self.tmp], OPTS)
        self.assertEqual(utts[0].speaker, "Dev")
        self.assertEqual(utts[0].fragments, [(3, "The alerts are critical for us.")])

    def test_csv_text_column_and_multiline_cell(self):
        write(self.tmp, "f.csv", 'id,segment,feedback\nR1,SMB,"Too many alerts, honestly."\n'
              'R2,Enterprise,"Line one ""quoted"".\nLine two."\n')
        _docs, utts = load([self.tmp], OPTS)
        self.assertEqual([u.participant for u in utts], ["R1", "R2"])
        self.assertEqual(utts[0].attrs["segment"], "SMB")
        self.assertEqual(utts[1].fragments, [(3, 'Line one "quoted".'), (4, "Line two.")])

    def test_csv_without_text_column_errors(self):
        write(self.tmp, "f.csv", "a,b\n1,2\n")
        with self.assertRaises(ValueError):
            load([self.tmp], OPTS)

    def test_segments_csv(self):
        path = write(self.tmp, "segments.csv", "source,participant,segment,plan\nx.txt,P7,SMB,Starter\n")
        mapping = load_segments(path)
        self.assertEqual(mapping["x.txt"]["segment"], "SMB")
        self.assertEqual(mapping["p7"]["plan"], "Starter")

    def test_file_size_cap(self):
        from contradiction_miner import ingest

        write(self.tmp, "big.txt", "x" * 2000)
        old = ingest.MAX_FILE_BYTES
        ingest.MAX_FILE_BYTES = 1000
        try:
            with self.assertRaises(ValueError):
                load([self.tmp], OPTS)
        finally:
            ingest.MAX_FILE_BYTES = old


class VerifyTests(unittest.TestCase):
    def doc(self):
        return SourceDoc("d.txt", "d.txt", "text", {1: "Ann: The pricing is", 2: "too “expensive” for us.", 3: "Bye."})

    def test_locate_across_lines_with_normalisation(self):
        self.assertEqual(locate_quote(self.doc(), 'The pricing is too "expensive" for us.'), [1, 2])

    def test_rejects_paraphrase_and_case_change(self):
        self.assertIsNone(locate_quote(self.doc(), "The price is too expensive for us."))
        self.assertIsNone(locate_quote(self.doc(), "the pricing is too expensive"))

    def test_verify_claims_respects_cited_lines(self):
        def claim(lines):
            return Claim("C1", "d.txt", "P1", "SMB", {}, lines, "Bye.", 0, 0, 0, [])
        ok, bad = verify_claims([claim([3]), claim([1])], {"d.txt": self.doc()})
        self.assertEqual(len(ok), 1)
        self.assertEqual(len(bad), 1)


class RedactTests(unittest.TestCase):
    def test_emails_phones_names(self):
        r = Redactor(["Maya Chen", "Maya"])
        out = r("Maya Chen: mail maya@x.example or call 415-555-0134, (020) 7946 0958.")
        self.assertEqual(out, "[NAME]: mail [EMAIL] or call [PHONE], [PHONE].")

    def test_does_not_eat_numbers_like_years_or_counts(self):
        self.assertEqual(Redactor()("We had 180 agents in 2026."), "We had 180 agents in 2026.")


if __name__ == "__main__":
    unittest.main()
