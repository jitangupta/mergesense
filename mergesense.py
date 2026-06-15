#!/usr/bin/env python3
"""
MergeSense - an AI code reviewer that runs as a gate BEFORE human review.

It scores a snippet on readability, structure, and maintainability, returns
structured JSON (positive note + prioritized findings + 3 top improvements +
a pass / changes_requested verdict), and exits non-zero when changes are
requested so it can sit in CI as a pre-review gate.

Model-agnostic: talks to any OpenAI-compatible endpoint (Groq, OpenRouter,
Together, local Ollama, OpenAI). Runs OFFLINE with a heuristic fallback so it
works with zero setup.

  python mergesense.py examples/messy.py          # review a file
  python mergesense.py --demo                      # review the bundled sample
  python mergesense.py examples/messy.py --offline # force heuristic mode
  echo "def f(x): return x*2" | python mergesense.py -
"""
import argparse, json, os, re, sys, pathlib

HERE = pathlib.Path(__file__).parent
SYSTEM_PROMPT = (HERE / "prompts" / "review_system_prompt.md").read_text(encoding="utf-8")

EXT_LANG = {".py":"Python",".js":"JavaScript",".ts":"TypeScript",".tsx":"TypeScript",
            ".java":"Java",".go":"Go",".rb":"Ruby",".cs":"C#",".cpp":"C++",".c":"C",
            ".rs":"Rust",".php":"PHP",".kt":"Kotlin",".swift":"Swift"}

# ----------------------------- LLM path ------------------------------------
def get_api_key():
    return os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY")

def get_base_url():
    return os.environ.get(
        "OPENROUTER_BASE_URL",
        os.environ.get("OPENAI_BASE_URL", "https://openrouter.ai/api/v1"),
    )

def review_with_llm(code, language, model):
    from openai import OpenAI  # lazy import; only needed in online mode
    client = OpenAI(
        api_key=get_api_key(),
        base_url=get_base_url(),
    )
    user = f"Language: {language}\n\nReview this code:\n```\n{code}\n```"
    resp = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[{"role":"system","content":SYSTEM_PROMPT},
                  {"role":"user","content":user}],
    )
    return json.loads(resp.choices[0].message.content)

# -------------------------- Offline heuristic ------------------------------
def review_offline(code, language):
    """Deterministic, dependency-free reviewer. Tuned for Python but useful broadly."""
    lines = code.splitlines()
    findings, positive = [], None

    def add(cat, sev, ln, issue, fix):
        findings.append({"category":cat,"severity":sev,"line":ln,"issue":issue,"suggestion":fix})

    # 1. Long functions (structure)
    func_start = None; func_name = ""
    for i, ln in enumerate(lines, 1):
        m = re.match(r"\s*(def|function)\s+(\w+)", ln)
        if m:
            if func_start and (i - func_start) > 30:
                add("structure","major",func_start,
                    f"Function '{func_name}' spans ~{i-func_start} lines; hard to hold in one's head.",
                    "Extract cohesive blocks into named helpers so each function does one thing.")
            func_start, func_name = i, m.group(2)
    if func_start and (len(lines) - func_start) > 30:
        add("structure","major",func_start,
            f"Function '{func_name}' spans ~{len(lines)-func_start} lines.",
            "Split into smaller, single-purpose functions.")

    # 2. Deep nesting (readability)
    for i, ln in enumerate(lines, 1):
        indent = len(ln) - len(ln.lstrip(" "))
        if indent >= 16 and ln.strip():
            add("readability","minor",i,
                "Deep nesting (4+ levels) makes control flow hard to follow.",
                "Use early returns or guard clauses to flatten the logic.")
            break

    # 3. Single-letter / cryptic names (readability)
    for i, ln in enumerate(lines, 1):
        for nm in re.findall(r"\b([a-z])\b\s*=", ln):
            add("readability","minor",i,
                f"Variable '{nm}' is non-descriptive.",
                "Rename to convey intent (for example 'total', 'index', 'record').")
            break

    # 4. Magic numbers (maintainability)
    for i, ln in enumerate(lines, 1):
        if re.search(r"[^.\w](?:3600|86400|1000|255|404|500)\b", ln) and "=" in ln:
            add("maintainability","minor",i,
                "Magic number embedded in logic; unclear meaning and easy to get wrong twice.",
                "Promote to a named constant (for example SECONDS_PER_HOUR = 3600).")
            break

    # 5. Missing docstring/comment on public function (maintainability)
    has_doc = '"""' in code or "/**" in code or "/*" in code
    if re.search(r"\b(def|function)\s+\w+", code) and not has_doc:
        ln = next((i for i,l in enumerate(lines,1) if re.match(r"\s*(def|function)\s+\w+", l)), 1)
        add("maintainability","minor",ln,
            "Public function has no docstring explaining contract (inputs, outputs, side effects).",
            "Add a one-line docstring stating what it returns and any side effects.")

    # 6. Bare except / swallowed errors (maintainability)
    for i, ln in enumerate(lines, 1):
        if re.search(r"except\s*:", ln) or re.search(r"catch\s*\(\s*\)", ln):
            add("maintainability","major",i,
                "Bare except swallows all errors, including bugs and interrupts.",
                "Catch the specific exception and let the rest propagate.")
            break

    # 7. No input validation on a function taking external data
    if re.search(r"def\s+\w+\([^)]*\b(path|url|data|input|payload|file)\b", code, re.I):
        ln = next((i for i,l in enumerate(lines,1)
                   if re.search(r"def\s+\w+\([^)]*\b(path|url|data|input|payload|file)\b", l, re.I)),1)
        add("structure","minor",ln,
            "Function accepts external input but does not validate it before use.",
            "Validate or normalize inputs at the boundary and fail fast with a clear message.")

    # genuine positive
    if re.search(r"\bdef\s+\w+", code):
        positive = "Logic is organized into functions rather than one long script (line 1), a sensible starting structure."
    elif len(lines) <= 5:
        positive = "The snippet is small and focused, which keeps the single responsibility clear."
    else:
        positive = "Naming on the entry point is readable enough to follow the intent without comments."

    findings = findings[:7]
    decision = "changes_requested" if any(f["severity"] in ("blocker","major") for f in findings) else "pass"
    summary = ("Works but needs cleanup before human review." if decision=="changes_requested"
               else "Reasonable; minor polish suggested, safe to send to human review.")
    top3 = [f["suggestion"] for f in sorted(findings,
            key=lambda x:{"blocker":0,"major":1,"minor":2,"nit":3}[x["severity"]])[:3]] \
           or ["Add a docstring to document intent.","Use descriptive names.","Keep functions short."]
    return {"language":language,"summary":summary,"gate_decision":decision,
            "positive":positive,"findings":findings,"top_three_improvements":top3}

# ------------------------------ Rendering ----------------------------------
def render_md(r):
    icon = "PASS" if r["gate_decision"]=="pass" else "CHANGES REQUESTED"
    out = [f"# MergeSense review  [{icon}]",
           f"_Language: {r['language']}_  |  _{r['summary']}_","",
           f"**Positive:** {r['positive']}","",
           "## Findings"]
    sev_order = {"blocker":0,"major":1,"minor":2,"nit":3}
    if r["findings"]:
        for f in sorted(r["findings"], key=lambda x:sev_order.get(x["severity"],9)):
            out.append(f"- **[{f['severity'].upper()}] {f['category']}** (line {f['line']}): "
                       f"{f['issue']}\n  - Fix: {f['suggestion']}")
    else:
        out.append("- None. Clean on readability, structure, and maintainability.")
    out += ["","## Top 3 improvements"]
    out += [f"{i}. {s}" for i,s in enumerate(r["top_three_improvements"],1)]
    return "\n".join(out)

# -------------------------------- CLI --------------------------------------
def main():
    ap = argparse.ArgumentParser(description="MergeSense: AI code review gate before human review.")
    ap.add_argument("file", nargs="?", help="file to review, or - for stdin")
    ap.add_argument("--demo", action="store_true", help="review the bundled sample")
    ap.add_argument("--offline", action="store_true", help="force heuristic mode (no API)")
    ap.add_argument("--model", default=os.environ.get("MERGESENSE_MODEL","openai/gpt-4o-mini"))
    ap.add_argument("--format", choices=["md","json"], default="md")
    a = ap.parse_args()

    if a.demo:
        path = HERE/"examples"/"messy.py"; code = path.read_text(); lang="Python"
    elif a.file == "-":
        code = sys.stdin.read(); lang="unknown"
    elif a.file:
        p = pathlib.Path(a.file); code = p.read_text(); lang = EXT_LANG.get(p.suffix,"unknown")
    else:
        ap.error("provide a file, '-', or --demo")

    use_llm = (not a.offline) and bool(get_api_key())
    try:
        result = review_with_llm(code, lang, a.model) if use_llm else review_offline(code, lang)
    except Exception as e:
        print(f"[mergesense] LLM call failed ({e}); falling back to offline heuristics.\n", file=sys.stderr)
        result = review_offline(code, lang)

    print(json.dumps(result, indent=2) if a.format=="json" else render_md(result))
    sys.exit(0 if result["gate_decision"]=="pass" else 1)

if __name__ == "__main__":
    main()
