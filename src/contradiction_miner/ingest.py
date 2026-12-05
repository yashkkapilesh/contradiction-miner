"""Load transcripts, notes and feedback exports into ``SourceDoc`` + ``Utterance``.

Supported: ``.txt``, ``.md`` (optional ``---`` front-matter), ``.vtt``, ``.srt`` and
``.csv`` (one row per piece of feedback, with a free-text column). New formats can
be added with :func:`register_parser`.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from .models import SourceDoc, Utterance

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 50 * 1024 * 1024
MAX_FILES = 2000

TEXT_COLUMNS = ("text", "feedback", "comment", "comments", "response", "verbatim",
                "body", "message", "note", "notes", "answer", "review", "content")
ID_COLUMNS = ("participant", "participant_id", "respondent", "respondent_id", "user",
              "user_id", "customer", "customer_id", "account", "id")

_TIMESTAMP_PREFIX = re.compile(r"^\s*\[?\(?\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?\)?\]?\s*[-–]?\s*")
_SPEAKER = re.compile(
    r"^\s*(?:\*\*|__)?(?P<name>[A-Z][\w.'\- ]{0,38}?|\[NAME\])(?:\*\*|__)?\s*:\s*(?:\*\*|__)?\s*(?P<rest>.*)$"
)
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_CUE_TIME = re.compile(r"^\s*\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3}\s*-->")
_VOICE = re.compile(r"^\s*<v(?:\.[^ >]*)?\s+([^>]+)>")
_TAG = re.compile(r"<[^>]{0,200}>")


@dataclass
class IngestOptions:
    text_col: str | None = None
    id_col: str | None = None
    interviewer_names: set[str] = field(default_factory=set)


Parser = Callable[[str, str, str, IngestOptions], tuple[SourceDoc, list[Utterance]]]
PARSERS: dict[str, Parser] = {}


def register_parser(ext: str) -> Callable[[Parser], Parser]:
    """Decorator: register a parser for a file extension (e.g. ``".docx.txt"``)."""

    def deco(fn: Parser) -> Parser:
        PARSERS[ext.lower()] = fn
        return fn

    return deco


# --------------------------------------------------------------------------- helpers

def parse_front_matter(lines: list[str]) -> tuple[dict[str, str], int]:
    """Parse a simple ``key: value`` front-matter block. Returns (meta, lines consumed)."""
    if not lines or lines[0].strip() != "---":
        return {}, 0
    meta: dict[str, str] = {}
    for i in range(1, min(len(lines), 60)):
        line = lines[i].strip()
        if line in ("---", "..."):
            return meta, i + 1
        if ":" in line and not line.startswith("#"):
            key, _, value = line.partition(":")
            meta[key.strip().lower()] = value.strip().strip("\"'")
    return {}, 0


def _is_interviewer(name: str, opts: IngestOptions, meta: dict[str, str]) -> bool:
    low = name.strip().lower()
    names = set(opts.interviewer_names)
    for key in ("interviewer", "moderator"):
        if meta.get(key):
            names |= {n.strip().lower() for n in meta[key].split(",")}
    return low in names


def _decode(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _detect_interviewer(utts: list[Utterance]) -> None:
    """If no interviewer was named, treat a speaker who mostly asks questions as one."""
    if any(u.is_interviewer for u in utts):
        return
    asked: dict[str, list[int]] = {}
    for u in utts:
        if u.speaker == "_":
            continue
        stats = asked.setdefault(u.speaker, [0, 0])
        stats[0] += u.text.rstrip().endswith("?")
        stats[1] += 1
    if len(asked) < 2:
        return
    questioners = {s for s, (q, n) in asked.items() if n and q / n >= 0.6}
    if questioners and len(questioners) < len(asked):
        for u in utts:
            if u.speaker in questioners:
                u.is_interviewer = True


def _finish(utts: list[Utterance], doc: SourceDoc, opts: IngestOptions) -> list[Utterance]:
    """Assign participant ids: front-matter ``participant`` wins when there is a single
    non-interviewer speaker; otherwise the speaker label is the participant."""
    _detect_interviewer(utts)
    speakers = sorted({u.speaker for u in utts if not u.is_interviewer and u.speaker != "_"})
    meta_pid = doc.meta.get("participant") or doc.meta.get("participant_id")
    stem = Path(doc.doc_id).stem
    for u in utts:
        if u.is_interviewer:
            u.participant = u.speaker
            continue
        if meta_pid and len(speakers) <= 1:
            u.participant = meta_pid
        elif u.speaker and u.speaker != "_":
            u.participant = u.speaker
        else:
            u.participant = meta_pid or stem
    return utts


# --------------------------------------------------------------------------- parsers

@register_parser(".txt")
@register_parser(".md")
@register_parser(".markdown")
def parse_text(doc_id: str, path: str, content: str, opts: IngestOptions):
    raw_lines = content.splitlines()
    meta, skip = parse_front_matter(raw_lines)
    lines = {i + 1: line.rstrip("\r") for i, line in enumerate(raw_lines)}
    doc = SourceDoc(doc_id, path, "text", lines, meta)
    utts: list[Utterance] = []
    current: Utterance | None = None
    in_code = False
    for line_no in range(skip + 1, len(raw_lines) + 1):
        line = lines[line_no]
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            current = None
            continue
        if in_code or not stripped or stripped.startswith("#") or stripped in ("---", "***"):
            if current is not None and not stripped:
                # blank line ends the utterance but keeps the speaker
                current = Utterance(doc_id, current.speaker, "", [], {}, current.is_interviewer)
            continue
        body = _TIMESTAMP_PREFIX.sub("", line)
        match = _SPEAKER.match(body)
        if match and len(match.group("name").split()) <= 4 and match.group("rest").strip():
            name = match.group("name").strip()
            current = Utterance(doc_id, name, "", [], {}, _is_interviewer(name, opts, meta))
            utts.append(current)
            frag = match.group("rest").strip()
        else:
            frag = _BULLET.sub("", body).strip()
            if current is None:
                current = Utterance(doc_id, "_", "", [], {}, False)
                utts.append(current)
            elif not current.fragments:
                utts.append(current)
        if frag:
            current.fragments.append((line_no, frag))
    utts = [u for u in utts if u.fragments]
    return doc, _finish(utts, doc, opts)


def _parse_cues(doc_id: str, path: str, content: str, opts: IngestOptions, kind: str):
    raw_lines = content.splitlines()
    lines: dict[int, str] = {}
    for i, line in enumerate(raw_lines):
        lines[i + 1] = _TAG.sub("", line.rstrip("\r"))
    doc = SourceDoc(doc_id, path, kind, lines, {})
    utts: list[Utterance] = []
    in_cue = False
    last: Utterance | None = None
    for i, raw in enumerate(raw_lines):
        line_no = i + 1
        stripped = raw.strip()
        if _CUE_TIME.match(stripped):
            in_cue = True
            continue
        if not stripped:
            in_cue = False
            continue
        if not in_cue:
            continue  # WEBVTT header, NOTE blocks, cue numbers
        voice = _VOICE.match(raw)
        text = lines[line_no].strip()
        speaker = None
        if voice:
            speaker = voice.group(1).strip()
        else:
            match = _SPEAKER.match(text)
            if match and len(match.group("name").split()) <= 4 and match.group("rest").strip():
                speaker = match.group("name").strip()
                text = match.group("rest").strip()
        if speaker is None:
            speaker = last.speaker if last else "_"
        if last is None or last.speaker != speaker:
            last = Utterance(doc_id, speaker, "", [], {}, _is_interviewer(speaker, opts, {}))
            utts.append(last)
        if text:
            last.fragments.append((line_no, text))
    utts = [u for u in utts if u.fragments]
    return doc, _finish(utts, doc, opts)


@register_parser(".vtt")
def parse_vtt(doc_id: str, path: str, content: str, opts: IngestOptions):
    return _parse_cues(doc_id, path, content, opts, "vtt")


@register_parser(".srt")
def parse_srt(doc_id: str, path: str, content: str, opts: IngestOptions):
    return _parse_cues(doc_id, path, content, opts, "srt")


def _pick_column(headers: list[str], wanted: str | None, candidates: Iterable[str]) -> str | None:
    lower = {h.lower().strip(): h for h in headers}
    if wanted:
        if wanted.lower() in lower:
            return lower[wanted.lower()]
        raise ValueError(f"column '{wanted}' not found (have: {', '.join(headers)})")
    for cand in candidates:
        if cand in lower:
            return lower[cand]
    return None


@register_parser(".csv")
def parse_csv(doc_id: str, path: str, content: str, opts: IngestOptions):
    reader = csv.reader(io.StringIO(content))
    try:
        headers = next(reader)
    except StopIteration:
        return SourceDoc(doc_id, path, "csv", {}, {}), []
    text_col = _pick_column(headers, opts.text_col, TEXT_COLUMNS)
    if text_col is None:
        raise ValueError(f"{doc_id}: no text column found; pass --text-col (have: {', '.join(headers)})")
    id_col = _pick_column(headers, opts.id_col, ID_COLUMNS)
    t_idx = headers.index(text_col)
    i_idx = headers.index(id_col) if id_col else None
    lines: dict[int, str] = {}
    utts: list[Utterance] = []
    prev_line = reader.line_num
    stem = Path(doc_id).stem
    for row_no, row in enumerate(reader, start=1):
        start_line = prev_line + 1
        prev_line = reader.line_num
        if len(row) <= t_idx:
            continue
        cell = row[t_idx]
        frags: list[tuple[int, str]] = []
        for k, part in enumerate(cell.split("\n")):
            lines[start_line + k] = part.rstrip("\r")
            if part.strip():
                frags.append((start_line + k, part.strip()))
        if not frags:
            continue
        has_id = i_idx is not None and len(row) > i_idx and row[i_idx].strip()
        pid = row[i_idx].strip() if has_id and i_idx is not None else f"{stem}#{row_no}"
        attrs = {
            h.strip().lower(): row[j].strip()
            for j, h in enumerate(headers)
            if j != t_idx and j < len(row) and 0 < len(row[j].strip()) <= 60
        }
        utts.append(Utterance(doc_id, pid, pid, frags, attrs, False))
    return SourceDoc(doc_id, path, "csv", lines, {}), utts


# --------------------------------------------------------------------------- discovery

def discover(paths: Iterable[str | Path], exclude: Iterable[str] = ()) -> list[Path]:
    """Expand files/folders into a sorted list of supported files."""
    skip = {Path(p).name.lower() for p in exclude} | {"segments.csv"}
    found: set[Path] = set()
    for p in paths:
        path = Path(p)
        if path.is_dir():
            for child in path.rglob("*"):
                hidden = any(part.startswith(".") for part in child.relative_to(path).parts)
                if (child.is_file() and child.suffix.lower() in PARSERS and not hidden
                        and child.name.lower() not in skip):
                    found.add(child)
        elif path.is_file():
            if path.suffix.lower() not in PARSERS:
                raise ValueError(f"unsupported file type: {path}")
            found.add(path)
        else:
            raise FileNotFoundError(str(path))
    files = sorted(found)
    if len(files) > MAX_FILES:
        raise ValueError(f"too many files ({len(files)} > {MAX_FILES})")
    return files


def load(paths: Iterable[str | Path], opts: IngestOptions | None = None,
         exclude: Iterable[str] = ()) -> tuple[dict[str, SourceDoc], list[Utterance]]:
    """Load every supported file under ``paths``."""
    opts = opts or IngestOptions()
    paths = list(paths)
    files = discover(paths, exclude)
    roots = [Path(p) for p in paths if Path(p).is_dir()]
    docs: dict[str, SourceDoc] = {}
    utts: list[Utterance] = []
    total = 0
    for f in files:
        size = f.stat().st_size
        if size > MAX_FILE_BYTES:
            raise ValueError(f"{f} is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB")
        total += size
        if total > MAX_TOTAL_BYTES:
            raise ValueError("total input exceeds 50 MB")
        doc_id = f.name
        for root in roots:
            try:
                doc_id = f.relative_to(root).as_posix()
                break
            except ValueError:
                continue
        if doc_id in docs:
            doc_id = f.as_posix()
        content = _decode(f.read_bytes())
        doc, found = PARSERS[f.suffix.lower()](doc_id, str(f), content, opts)
        docs[doc_id] = doc
        utts.extend(found)
    return docs, utts


def load_segments(path: str | Path | None) -> dict[str, dict[str, str]]:
    """Read ``segments.csv``: rows keyed by ``participant`` and/or ``source`` columns.

    Returns a mapping from lower-cased key (participant id, file name or file stem)
    to an attribute dict.
    """
    if not path:
        return {}
    p = Path(path)
    if p.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("segments file too large")
    rows = list(csv.DictReader(io.StringIO(_decode(p.read_bytes()))))
    mapping: dict[str, dict[str, str]] = {}
    for row in rows:
        clean = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
        attrs = {k: v for k, v in clean.items() if k not in ("participant_id", "source", "file") and v}
        for key in ("participant", "participant_id", "source", "file"):
            val = clean.get(key)
            if val:
                mapping[val.lower()] = attrs
                if key in ("source", "file"):
                    mapping[Path(val).stem.lower()] = attrs
    return mapping


def assign_segments(docs: dict[str, SourceDoc], utts: list[Utterance],
                    mapping: dict[str, dict[str, str]], segment_by: str = "segment") -> None:
    """Merge attributes from front-matter, CSV columns and ``segments.csv`` into each
    utterance and set ``attrs['segment']`` from the ``segment_by`` attribute."""
    reserved = {"participant", "participant_id", "interviewer", "moderator", "name", "title", "date"}
    speakers: dict[str, set[str]] = {}
    for u in utts:
        if not u.is_interviewer and u.speaker != "_":
            speakers.setdefault(u.doc_id, set()).add(u.speaker)
    for u in utts:
        doc = docs[u.doc_id]
        attrs: dict[str, str] = {k: v for k, v in doc.meta.items() if k not in reserved and v}
        attrs.update(u.attrs)
        for key in (Path(u.doc_id).name.lower(), Path(u.doc_id).stem.lower(), u.participant.lower()):
            if key in mapping:
                found = dict(mapping[key])
                pid = found.pop("participant", "")
                found.pop("name", None)  # names are PII: used for --redact, never output
                # a source row naming a participant applies to single-speaker files
                if (pid and not u.is_interviewer and key != u.participant.lower()
                        and len(speakers.get(u.doc_id, set())) <= 1):
                    u.participant = pid
                attrs.update(found)
        seg = attrs.get(segment_by.lower(), "")
        attrs["segment"] = seg or "unsegmented"
        u.attrs = attrs
