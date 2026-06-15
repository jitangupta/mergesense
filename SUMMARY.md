MergeSense is an AI code reviewer that runs as an automated gate before human review,
flagging readability, structure, and maintainability issues so reviewers spend attention on
design judgment, not nitpicks. It is the productized version of a gate I run daily: a
/review:codex command where Codex reviews a diff and Claude Code waits for the verdict before
proceeding. The prototype is a model-agnostic Python CLI: it sends code plus a tightly scoped
system prompt to any OpenAI-compatible model and returns structured JSON with one genuine
positive, prioritized findings with line numbers and concrete fixes, three top improvements,
and a pass or changes_requested verdict that exits non-zero for CI. It also runs offline.
