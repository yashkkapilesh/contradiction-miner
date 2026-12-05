import copy
import io
import os
import re
import unittest
from unittest import mock
from xml.etree import ElementTree

from contradiction_miner.design import display_label, finding, fit_text, ropes, text_width, truncate, wrap
from contradiction_miner.html import to_html
from contradiction_miner.pipeline import Options, run
from contradiction_miner.svg import H, W, to_svg
from contradiction_miner.terminal import summary
from helpers import CORPUS

SVG_NS = "{http://www.w3.org/2000/svg}"


def demo():
    return run([CORPUS], Options(segments=str(CORPUS / "segments.csv"), redact=True, title="Demo"))


class TextFittingTests(unittest.TestCase):
    def test_width_grows_with_text_size_and_weight(self):
        self.assertLess(text_width("abc", 20), text_width("abcd", 20))
        self.assertLess(text_width("abc", 20), text_width("abc", 40))
        self.assertLess(text_width("abc", 20, 400), text_width("abc", 20, 800))
        self.assertGreater(text_width("é", 20), 0)

    def test_truncate_fits_and_marks_cut(self):
        long = "notifications for escalations across every regulated enterprise team"
        cut = truncate(long, 200, 28, 800)
        self.assertTrue(cut.endswith("…"))
        self.assertLessEqual(text_width(cut, 28, 800), 200)
        self.assertEqual(truncate("short", 200, 28), "short")

    def test_wrap_and_fit_respect_width_and_lines(self):
        text = "Your research splits on 12 topics across every segment you interviewed this quarter"
        for line in wrap(text, 500, 48, 800):
            self.assertLessEqual(text_width(line, 48, 800), 500)
        size, lines = fit_text(text, 1072, (64, 56, 48), 2)
        self.assertLessEqual(len(lines), 2)
        self.assertIn(size, (64, 56, 48))
        size, lines = fit_text(text * 3, 400, (64, 48), 2)
        self.assertEqual((size, len(lines)), (48, 2))
        self.assertTrue(lines[-1].endswith("…"))

    def test_display_label_is_sentence_case_only_for_display(self):
        self.assertEqual(display_label("ai suggestions"), "AI suggestions")
        self.assertEqual(display_label("notifications"), "Notifications")
        self.assertEqual(display_label("performance / search"), "Performance / search")
        self.assertEqual(display_label("iOS app"), "iOS app")
        r = demo()
        html = to_html(r)
        self.assertIn(">AI suggestions<", html)
        self.assertEqual({t.label for t in r.tensions} >= {"ai suggestions"}, True)

    def test_finding_words(self):
        r = demo()
        self.assertEqual(finding(r), f"Your research splits on {len(r.tensions)} topics")
        r.tensions = r.tensions[:1]
        self.assertEqual(finding(r), "Your research splits on 1 topic")
        r.tensions = []
        self.assertIn("No tensions", finding(r))


class RopeTests(unittest.TestCase):
    def test_ropes_count_people_per_side_grouped_by_segment(self):
        r = demo()
        for rope in ropes(r):
            t = rope.tension
            self.assertEqual(len(rope.against), len(t.side_against.participants))
            self.assertEqual(len(rope.for_), len(t.side_for.participants))
            order = list(r.segments())
            segs = [order.index(s) for _, s in rope.against]
            self.assertEqual(segs, sorted(segs))


class CardTests(unittest.TestCase):
    def hostile(self):
        r = demo()
        r.title = "A very long title with <script>alert(1)</script> & a lot of words that cannot fit on one line"
        r.tensions = [copy.deepcopy(r.tensions[i % len(r.tensions)]) for i in range(6)]
        r.tensions[0].label = 'escalation alerts "for" on-call <img src=x onerror=alert(1)> rotations everywhere'
        return r

    def test_card_root_is_full_size_and_parses(self):
        svg = to_svg(demo())
        self.assertTrue(svg.startswith(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
                                       f'viewBox="0 0 {W} {H}"'))
        root = ElementTree.fromstring(svg)
        self.assertEqual(root.find(f"{SVG_NS}rect").get("width"), str(W))
        self.assertIn("@font-face", svg)
        self.assertNotIn("JetBrains", svg)

    def test_card_escapes_and_keeps_text_inside_the_margins(self):
        svg = to_svg(self.hostile())
        self.assertNotIn("<script", svg)
        self.assertNotIn("<img", svg)
        root = ElementTree.fromstring(svg)  # well-formed despite hostile text
        for el in root.iter(f"{SVG_NS}text"):
            x, size = float(el.get("x")), float(el.get("font-size"))
            w = text_width(el.text or "", size, int(el.get("font-weight", "400")))
            anchor = el.get("text-anchor", "start")
            left = x - w if anchor == "end" else x
            self.assertGreaterEqual(left, 63, el.text)
            self.assertLessEqual(left + w, W - 63, el.text)
        self.assertIn("+2 more in the report", svg)

    def test_card_without_tensions(self):
        r = demo()
        r.tensions = []
        svg = to_svg(r)
        ElementTree.fromstring(svg)
        self.assertIn("No topic crossed the tension threshold", svg)


class ViewerTests(unittest.TestCase):
    def test_viewer_structure_and_accessibility_hooks(self):
        r = demo()
        html = to_html(r)
        self.assertIn("font-src data:", html)
        self.assertIn(":root[data-theme=dark]", html)
        self.assertIn("prefers-color-scheme:dark", html)
        self.assertIn("prefers-reduced-motion", html)
        self.assertEqual(html.count('class="rope-row"'), len(r.tensions))
        n_quotes = sum(len(t.side_for.quotes) + len(t.side_against.quotes) for t in r.tensions)
        n_quotes += sum(len(c.quotes) for c in r.consensus)
        self.assertEqual(len(re.findall(r'<button type="button" class="quote"[^>]*aria-pressed="false"', html)),
                         n_quotes)
        self.assertIn(f"<h1>{finding(r)}</h1>", html)
        self.assertIn("Part of the PM tools family", html)

    def test_viewer_escapes_labels(self):
        r = demo()
        r.tensions[0].label = '<img src=x onerror=alert(1)>"'
        html = to_html(r)
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;&quot;", html)


class FakeTTY(io.StringIO):
    def __init__(self, encoding="utf-8"):
        super().__init__()
        self._enc = encoding

    @property
    def encoding(self):
        return self._enc

    def isatty(self):
        return True


class TerminalTests(unittest.TestCase):
    def test_colour_only_on_tty_without_no_color(self):
        r = demo()
        with mock.patch.dict(os.environ, {"NO_COLOR": "", "TERM": "xterm"}):
            self.assertIn("\x1b[", summary(r, FakeTTY()))
            self.assertNotIn("\x1b[", summary(r, io.StringIO()))
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            self.assertNotIn("\x1b[", summary(r, FakeTTY()))

    def test_fits_80_columns_and_falls_back_to_ascii(self):
        r = demo()
        r.title = "x" * 200
        text = summary(r, FakeTTY("cp1252"), color=False)
        self.assertTrue(all(len(line) <= 80 for line in text.splitlines()), text)
        self.assertNotIn("●", text)
        self.assertIn(finding(r), text)
        self.assertIn("●", summary(r, FakeTTY("utf-8"), color=False))


if __name__ == "__main__":
    unittest.main()
