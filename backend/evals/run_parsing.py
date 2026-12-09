"""Run the sample sentences against the real Gemini model and write a report.

Opt-in, because it calls the real API and uses quota:

    uv run python -m evals.run_parsing

Reads GEMINI_API_KEY and GEMINI_MODEL from the environment or the repository's .env,
and writes docs/parsing-evaluation.md. The sample sentences are invented; the report
contains them and the model's results, never the key.
"""

import asyncio
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config import ENV_FILE
from app.integrations.gemini import GeminiParser
from app.parsing import ParserResponseError, ParserUnavailableError
from evals.cases import CASES, NOW, ZONE
from evals.checks import Case, check
from evals.report import Outcome, render

REPORT = Path(__file__).resolve().parents[2] / "docs" / "parsing-evaluation.md"
# The free tier allows 15 requests a minute for the whole project: 5 s is 12 a minute.
PAUSE_SECONDS = 5.0
# The API's per-minute quota resets within a minute, so wait that long before retrying.
RETRY_WAIT_SECONDS = 65.0
ATTEMPTS = 3


class EvalSettings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    gemini_api_key: SecretStr
    gemini_model: str = "gemini-3.8-flash"


async def evaluate(parser: GeminiParser, case: Case) -> Outcome:
    error = "the model could not be reached"
    for attempt in range(ATTEMPTS):
        try:
            result = await parser.parse(case.text, NOW, ZONE)
            return Outcome(case.text, check(case, result), error=None)
        except ParserResponseError:
            return Outcome(case.text, ["the model's answer was not a usable draft"], error=None)
        except ParserUnavailableError:
            if attempt < ATTEMPTS - 1:
                await asyncio.sleep(RETRY_WAIT_SECONDS)
    return Outcome(case.text, [], error=f"{error} after {ATTEMPTS} attempts (quota or network)")


def write_report(path: Path, text: str) -> None:
    # docs/ is git-ignored, so a fresh clone does not have it.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


async def run() -> None:
    settings = EvalSettings(_env_file=ENV_FILE)
    key = settings.gemini_api_key.get_secret_value()
    parser = GeminiParser.from_api_key(key, settings.gemini_model)
    outcomes: list[Outcome] = []
    for case in CASES:
        outcome = await evaluate(parser, case)
        outcomes.append(outcome)
        label = "SKIP" if outcome.error else "FAIL" if outcome.failures else "PASS"
        print(f"{label} {case.text}", flush=True)
        await asyncio.sleep(PAUSE_SECONDS)
    write_report(REPORT, render(settings.gemini_model, outcomes))
    print(f"Report: {REPORT}")


if __name__ == "__main__":
    asyncio.run(run())
