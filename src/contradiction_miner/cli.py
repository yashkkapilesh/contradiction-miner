"""Command-line interface."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .pipeline import Options, Result, run
from .report import badge_markdown, to_json, to_markdown
from .tensions import TensionConfig

FORMATS = ("md", "json", "html", "svg")
OUTPUT_NAMES = {"md": "tensions.md", "json": "tensions.json", "html": "tension-map.html", "svg": "tension-map.svg"}

EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_GATE = 0, 1, 2, 3


def demo_corpus() -> Path:
    """Bundled example corpus (packaged copy first, then the source checkout)."""
    here = Path(__file__).resolve().parent
    for candidate in (here / "demo_corpus", here.parents[1] / "examples" / "corpus"):
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("demo corpus not found; reinstall the package or run from a source checkout")


def _formats(value: str) -> list[str]:
    if value == "all":
        return list(FORMATS)
    out = [v.strip() for v in value.split(",") if v.strip()]
    bad = [v for v in out if v not in FORMATS]
    if bad:
        raise argparse.ArgumentTypeError(f"unknown format(s): {', '.join(bad)} (choose from {', '.join(FORMATS)}, all)")
    return out


def _add_analysis_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("-o", "--out", metavar="DIR", help="write reports into DIR (default: print to stdout)")
    p.add_argument("-f", "--format", type=_formats, default=None,
                   help="comma list of md,json,html,svg or 'all' (default: md to stdout, all with --out)")
    p.add_argument("--title", default=None, help="report title")
    p.add_argument("--segment-by", default="segment", metavar="ATTR",
                   help="attribute that defines segments, e.g. plan or company_size (default: segment)")
    p.add_argument("--threshold", type=float, default=0.2,
                   help="topic clustering similarity threshold 0-1 (default: 0.2; higher = more, smaller topics)")
    p.add_argument("--min-strength", type=float, default=15.0, help="minimum tension strength 0-100 (default: 15)")
    p.add_argument("--min-participants", type=int, default=2, help="minimum participants in a tension (default: 2)")
    p.add_argument("--coverage-target", type=int, default=6,
                   help="participants needed for full coverage credit (default: 6)")
    p.add_argument("--redact", action="store_true", help="redact emails, phone numbers and speaker/participant names")
    p.add_argument("--redact-names", default="", metavar="A,B", help="extra comma-separated names to redact")
    p.add_argument("--text-col", default=None, help="CSV column holding the feedback text (auto-detected)")
    p.add_argument("--id-col", default=None, help="CSV column holding the participant id (auto-detected)")
    p.add_argument("--config", default=None, metavar="JSON", help="lexicon/config overrides (see CONTRIBUTING.md)")
    p.add_argument("--llm", default=None, choices=["auto", "anthropic", "openai", "ollama"],
                   help="opt in to an LLM pass for labels/phrasing/quote picks (BYOK via env vars)")
    p.add_argument("--llm-model", default=None, help="model name for --llm (or CONTRADICTION_MINER_MODEL)")
    p.add_argument("--llm-dry-run", action="store_true", help="print exactly what would be sent to the LLM and exit")
    p.add_argument("--max-tensions", type=int, default=None, metavar="N",
                   help="exit with code 3 if more than N tensions are found (CI gating)")
    p.add_argument("-q", "--quiet", action="store_true", help="suppress the summary on stderr")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="contradiction-miner",
        description="Research synthesis that surfaces disagreement instead of averaging it away. "
                    "Finds tensions (segment A wants X, segment B wants not-X) backed by "
                    "verbatim, code-verified quotes.",
        epilog="Examples:\n  contradiction-miner demo -o out/\n"
               "  contradiction-miner analyze interviews/ -s segments.csv -o out/ --redact\n"
               "  contradiction-miner serve out/",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    a = sub.add_parser("analyze", help="analyze transcripts/notes/feedback files or folders")
    a.add_argument("paths", nargs="+", help="files or folders (.txt .md .vtt .srt .csv)")
    a.add_argument("-s", "--segments", default=None, metavar="CSV",
                   help="segments.csv mapping source/participant to attributes (auto-used if found in a folder)")
    _add_analysis_args(a)

    d = sub.add_parser("demo", help="run on the bundled example corpus (no API key needed)")
    _add_analysis_args(d)

    s = sub.add_parser("serve", help="serve a report folder on 127.0.0.1 only")
    s.add_argument("dir", nargs="?", default=".", help="folder containing tension-map.html")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--open", action="store_true", help="open the browser")
    return parser


def _summary(result: Result) -> str:
    lines = [f"contradiction-miner {__version__}: {len(result.tensions)} tensions, "
             f"{len(result.consensus)} consensus, {len(result.claims)} verified quotes "
             f"({len(result.rejected)} rejected) from {len(result.participants)} participants"]
    for i, t in enumerate(result.tensions[:5], 1):
        lines.append(f"  {i}. [{t.strength:5.1f}] {t.label}: {t.headline}")
    return "\n".join(lines)


def _run_analysis(args: argparse.Namespace, paths: list[str], segments: str | None) -> int:
    if segments is None:
        for p in paths:
            cand = Path(p) / "segments.csv"
            if Path(p).is_dir() and cand.is_file():
                segments = str(cand)
                break
    title = args.title or ("Quillstack helpdesk interviews (demo)" if args.command == "demo"
                           else "Research synthesis")
    opts = Options(
        segments=segments, segment_by=args.segment_by, threshold=args.threshold,
        redact=args.redact or args.command == "demo",
        redact_names=[n.strip() for n in args.redact_names.split(",") if n.strip()],
        text_col=args.text_col, id_col=args.id_col, config=args.config, title=title,
        tension=TensionConfig(min_participants=args.min_participants, min_strength=args.min_strength,
                              coverage_target=args.coverage_target),
    )
    result = run(paths, opts)

    if args.llm or args.llm_dry_run:
        from . import llm
        from .lexicon import Lexicon

        payload = llm.build_payload(result)
        if args.llm_dry_run:
            print("# The following would be sent to the LLM (system prompt, then user message):")
            print(llm.SYSTEM_PROMPT)
            print(payload)
            return EXIT_OK
        print(f"LLM opt-in: sending {len(payload)} characters of extracted claims (not full transcripts) "
              f"to provider '{llm.detect_provider(args.llm)}'.", file=sys.stderr)
        info = llm.enrich(result, llm.make_transport(args.llm, args.llm_model), Lexicon.from_config(args.config))
        print(f"LLM: {info['labels']} labels, {info['summaries']} tension phrasings, "
              f"{info['quotes_accepted']} quotes accepted, {info['quotes_rejected']} rejected "
              "(failed verbatim check).", file=sys.stderr)

    from .html import to_html
    from .svg import to_svg

    renderers = {"md": to_markdown, "json": to_json, "html": to_html, "svg": to_svg}
    if args.out:
        formats = args.format or list(FORMATS)
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        for fmt in formats:
            (out / OUTPUT_NAMES[fmt]).write_text(renderers[fmt](result), encoding="utf-8")
        if not args.quiet:
            print(_summary(result), file=sys.stderr)
            print(f"Wrote {', '.join(OUTPUT_NAMES[f] for f in formats)} to {out}/", file=sys.stderr)
            if "html" in formats:
                print(f"Open {out / OUTPUT_NAMES['html']} in a browser, or: contradiction-miner serve {out}",
                      file=sys.stderr)
            print(f"Badge: {badge_markdown(result)}", file=sys.stderr)
    else:
        formats = args.format or ["md"]
        for fmt in formats:
            sys.stdout.write(renderers[fmt](result))
        if not args.quiet and formats != ["md"]:
            print(_summary(result), file=sys.stderr)
    if args.max_tensions is not None and len(result.tensions) > args.max_tensions:
        print(f"FAIL: {len(result.tensions)} tensions > --max-tensions {args.max_tensions}", file=sys.stderr)
        return EXIT_GATE
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return EXIT_USAGE
    try:
        if args.command == "serve":
            from .serve import serve

            serve(args.dir, args.port, args.open)
            return EXIT_OK
        if args.command == "demo":
            corpus = demo_corpus()
            return _run_analysis(args, [str(corpus)], str(corpus / "segments.csv"))
        return _run_analysis(args, args.paths, args.segments)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except Exception as exc:  # LLMError and friends: no traceback, no secrets
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR
