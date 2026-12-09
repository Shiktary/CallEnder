"""The Markdown report of an evaluation run."""

from dataclasses import dataclass
from datetime import UTC, datetime

from evals.cases import NOW, ZONE


@dataclass(frozen=True)
class Outcome:
    text: str
    failures: list[str]
    # Set when the model gave no answer (quota, network), so the case says nothing about it.
    error: str | None


def render(model: str, outcomes: list[Outcome]) -> str:
    unevaluated = [o for o in outcomes if o.error]
    failed = [o for o in outcomes if not o.error and o.failures]
    passed = len(outcomes) - len(unevaluated) - len(failed)
    lines = [
        "# Parsing evaluation",
        "",
        f"Run {datetime.now(UTC):%Y-%m-%d %H:%M} UTC with `{model}`. "
        f"Clock fixed at {NOW:%A %Y-%m-%d %H:%M} in {ZONE}. "
        "Re-run: `uv run python -m evals.run_parsing` in `backend/`.",
        "",
        f"**{passed} passed, {len(failed)} failed, {len(unevaluated)} not evaluated** "
        f"(of {len(outcomes)}).",
        "",
        "| # | Sentence | Result |",
        "|---|---|---|",
    ]
    for number, outcome in enumerate(outcomes, 1):
        status = "not evaluated" if outcome.error else "FAIL" if outcome.failures else "pass"
        lines.append(f"| {number} | {outcome.text} | {status} |")
    if failed:
        lines += ["", "## Failures", ""]
        for outcome in failed:
            lines.append(f"- **{outcome.text}**")
            lines += [f"  - {failure}" for failure in outcome.failures]
    if unevaluated:
        lines += ["", "## Not evaluated", ""]
        lines += [f"- **{o.text}**: {o.error}" for o in unevaluated]
    return "\n".join(lines) + "\n"
