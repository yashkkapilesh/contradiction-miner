## What does this change?

<!-- One or two sentences. Link the issue if there is one. -->

## Checklist

- [ ] `python -m pytest` passes and `ruff check src tests` is clean
- [ ] Added/updated tests (for lexicon changes: a sentence that was wrong before and right after)
- [ ] Regenerated `examples/output` if engine output changed (`contradiction-miner demo -q -o examples/output`)
- [ ] No new runtime dependencies; no network calls outside `llm.py`
- [ ] User-derived text is escaped in any HTML/SVG output
- [ ] Updated README/CHANGELOG if behaviour changed
