# MergeSense

An AI code reviewer that runs as a **gate before human review**. It scores a snippet on
**readability, structure, and maintainability**, returns structured JSON (one genuine
positive, prioritized findings with line numbers and concrete fixes, three top improvements,
and a `pass` / `changes_requested` verdict), and **exits non-zero when changes are requested**
so it can sit in CI as a pre-review gate.

> Built for the Careem WorkOS "AI Challenge" (Challenge 1: Smart Code Reviewer).
> It is the productized version of a gate I already run daily: a `/review:codex` command
> (from an open-source npm package) where Codex reviews a diff and Claude Code blocks until
> the review returns. MergeSense turns that pattern into a standalone, model-agnostic tool.

## Why it is designed this way

A human reviewer's scarcest resource is attention. Linters already handle formatting;
they cannot judge whether a function is too long, a name is unclear, or an error is silently
swallowed. MergeSense targets exactly those human-judgment items, caps findings at seven for
signal over noise, forces a concrete fix on every finding, and always surfaces one real
positive so reviews stay constructive. The gate verdict makes it actionable, not advisory.

## Run it

No setup needed (offline heuristic mode):

    python mergesense.py --demo
    python mergesense.py examples/messy.py
    python mergesense.py examples/clean.py --format json

With OpenRouter:

    uv pip install -r requirements.txt
    $env:OPENROUTER_API_KEY="sk-or-v1-..."
    $env:MERGESENSE_MODEL="openai/gpt-4o-mini"              # optional
    python mergesense.py examples/messy.py

Keep the key in the `OPENROUTER_API_KEY` environment variable, not in the code.
For a persistent Windows setting, run:

    setx OPENROUTER_API_KEY "sk-or-v1-..."

Then open a new terminal before running MergeSense.

If the API call fails, it falls back to offline heuristics automatically.

## Files
- `prompts/review_system_prompt.md` - the engineered reviewer prompt (the core of the design)
- `mergesense.py` - CLI, LLM client, offline heuristic reviewer, markdown/JSON rendering
- `examples/` - one messy and one clean snippet to try
- `SUMMARY.md` - the 100-word challenge summary
