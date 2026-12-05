import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from contradiction_miner.cli import main
from contradiction_miner.html import to_html
from contradiction_miner.llm import build_payload, enrich
from contradiction_miner.pipeline import Options, run
from contradiction_miner.report import to_markdown
from contradiction_miner.svg import to_svg
from helpers import CORPUS, write


def demo_result(**kw):
    return run([CORPUS], Options(segments=str(CORPUS / "segments.csv"), redact=True, **kw))


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = demo_result()

    def test_demo_finds_expected_tensions_and_consensus(self):
        labels = [t.label for t in self.result.tensions]
        self.assertEqual(set(labels), {"notifications", "pricing", "onboarding", "ai suggestions"})
        self.assertIn("integrations", [c.label for c in self.result.consensus])
        pricing = next(t for t in self.result.tensions if t.label == "pricing")
        self.assertEqual(set(pricing.side_for.segments), {"Enterprise"})
        self.assertEqual(set(pricing.side_against.segments), {"SMB"})

    def test_every_quote_is_verbatim_in_its_source_file(self):
        for c in self.result.claims:
            doc = self.result.docs[c.doc_id]
            joined = " ".join(" ".join(doc.lines[ln].split()) for ln in c.lines)
            self.assertIn(" ".join(c.quote.split()), joined, c.id)

    def test_redaction_removes_pii_everywhere(self):
        blob = json.dumps(self.result.to_dict()) + to_html(self.result) + to_markdown(self.result)
        for pii in ("maya@brightleaf.example", "415-555-0134", "Carla Mendes", "Hannah Weiss", "Ortiz"):
            self.assertNotIn(pii, blob)

    def test_deterministic_json(self):
        a = json.dumps(demo_result().to_dict(), sort_keys=True)
        b = json.dumps(demo_result().to_dict(), sort_keys=True)
        self.assertEqual(a, b)

    def test_svg_is_self_contained(self):
        svg = to_svg(self.result)
        self.assertTrue(svg.startswith("<svg"))
        self.assertNotIn("http://", svg.replace('xmlns="http://www.w3.org/2000/svg"', ""))
        self.assertNotIn("<image", svg)


class SecurityTests(unittest.TestCase):
    def test_html_and_svg_escape_hostile_input(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            write(tmp, "evil.csv", 'id,segment,feedback\n'
                  'R1,"<img src=x onerror=alert(1)>","I hate the </script><script>alert(1)</script> alerts so much."\n'
                  'R2,SMB,"The alerts are essential and I love the alerts."\n')
            result = run([tmp], Options(title="<b>t</b>", tension=__import__(
                "contradiction_miner.tensions", fromlist=["TensionConfig"]).TensionConfig(min_strength=0)))
            html = to_html(result)
            self.assertEqual(html.count("<script"), 3)  # two JSON blocks + one app script
            self.assertNotIn("</script><script>alert", html)
            self.assertNotIn("<img src=x", html)
            self.assertNotIn("<b>t</b>", html)
            self.assertIn("default-src 'none'", html)
            svg = to_svg(result)
            self.assertNotIn("<img", svg)
            self.assertNotIn("<b>", svg)


class LLMTests(unittest.TestCase):
    def test_llm_quotes_must_verify(self):
        result = demo_result()
        topic = next(t for t in result.topics if t.label == "pricing")
        real_doc = "p02_fieldnote.txt"
        reply = json.dumps({"topics": [{
            "topic_id": topic.id, "label": "Per-seat pricing", "tension": "Enterprise accept per-seat; SMB want flat.",
            "extra_quotes": [
                {"source": real_doc, "quote": "It was the cheapest helpdesk that didn't look like it was built in 2009."},
                {"source": real_doc, "quote": "Owen said pricing is a disaster and he will churn."},
            ]}]})
        calls = []

        def fake(system, user):
            calls.append(user)
            return "Sure! " + reply

        info = enrich(result, fake)
        self.assertEqual(info["quotes_accepted"], 1)
        self.assertEqual(info["quotes_rejected"], 1)
        self.assertEqual(topic.llm_label, "Per-seat pricing")
        self.assertTrue(any(c.origin == "llm" for c in result.claims))
        self.assertTrue(any(r.origin == "llm" and "disaster" in r.quote for r in result.rejected))
        md = to_markdown(result)
        self.assertIn("LLM-generated", md)
        # payload contains claims only, never full transcripts
        self.assertNotIn("Thanks for joining", calls[0])

    def test_payload_is_claims_only(self):
        payload = json.loads(build_payload(demo_result()))
        self.assertIn("topics", payload)
        self.assertTrue(all("quote" in c for t in payload["topics"] for c in t["claims"]))


class CLITests(unittest.TestCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_demo_writes_all_formats(self):
        with tempfile.TemporaryDirectory() as d:
            code, _, err = self.run_cli("demo", "-o", d)
            self.assertEqual(code, 0)
            for name in ("tensions.md", "tensions.json", "tension-map.html", "tension-map.svg"):
                self.assertTrue((Path(d) / name).is_file(), name)
            self.assertIn("tensions", err)

    def test_markdown_to_stdout_and_gate(self):
        code, out, _ = self.run_cli("analyze", str(CORPUS), "--max-tensions", "1", "-q")
        self.assertEqual(code, 3)
        self.assertTrue(out.startswith("# Tension map"))

    def test_json_format(self):
        code, out, _ = self.run_cli("analyze", str(CORPUS), "-f", "json", "-q")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["tool"], "contradiction-miner")

    def test_missing_path_and_bad_format(self):
        self.assertEqual(self.run_cli("analyze", "/nonexistent/x")[0], 1)
        with self.assertRaises(SystemExit):
            self.run_cli("analyze", str(CORPUS), "-f", "pdf")

    def test_llm_dry_run_sends_nothing(self):
        code, out, _ = self.run_cli("demo", "--llm-dry-run")
        self.assertEqual(code, 0)
        self.assertIn("would be sent", out)
        self.assertTrue(re.search(r'"quote":', out))


if __name__ == "__main__":
    unittest.main()
