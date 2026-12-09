"""The checker and case list behind the live evaluation. No model is called here."""

from datetime import date, time
from pathlib import Path

from app.drafts import EventDraft
from app.parsing import ParseResult
from app.recurrence import Recurrence, Weekday
from evals.cases import CASES, NOW, ZONE
from evals.checks import Case, check
from evals.report import Outcome, render
from evals.run_parsing import PAUSE_SECONDS, write_report


def result(
    assumptions: list[str] | None = None, warnings: list[str] | None = None, **fields: object
) -> ParseResult:
    return ParseResult(EventDraft(time_zone=ZONE, **fields), assumptions or [], warnings or [])


def test_a_matching_result_has_no_failures() -> None:
    case = Case("x", {"start_date": "2026-12-10", "start_time": "15:00", "all_day": False})

    assert check(case, result(start_date=date(2026, 12, 10), start_time=time(15, 0))) == []


def test_a_wrong_field_is_reported_with_expected_and_actual() -> None:
    case = Case("x", {"start_time": "15:00"})

    (failure,) = check(case, result(start_time=time(16, 0)))

    assert "start_time" in failure and "15:00" in failure and "16:00" in failure


def test_an_expected_empty_field_fails_when_filled_in() -> None:
    case = Case("x", {"start_date": None})

    assert check(case, result()) == []
    assert len(check(case, result(start_date=date(2026, 12, 10)))) == 1


def test_guests_are_compared_without_regard_to_case_or_order() -> None:
    case = Case("x", guests=["B@example.com", "a@example.com"])

    assert check(case, result(guests=["A@example.com", "b@example.com"])) == []
    assert len(check(case, result(guests=["a@example.com"]))) == 1


def test_a_recurrence_is_compared_on_the_fields_the_case_names() -> None:
    case = Case("x", recurrence={"frequency": "weekly", "weekdays": ["tuesday"], "count": 8})
    right = Recurrence(frequency="weekly", weekdays=[Weekday.TUESDAY], count=8)
    wrong = Recurrence(frequency="weekly", weekdays=[Weekday.TUESDAY], count=7)

    assert check(case, result(recurrence=right)) == []
    assert len(check(case, result(recurrence=wrong))) == 1
    assert len(check(case, result())) == 1


def test_no_recurrence_can_be_required() -> None:
    case = Case("x", recurrence=None)

    assert check(case, result()) == []
    assert len(check(case, result(recurrence=Recurrence(frequency="daily")))) == 1


def test_assumptions_warnings_location_and_description_can_be_required() -> None:
    case = Case("x", needs_assumption=True, needs_warning=True, location_contains="hospital")

    assert len(check(case, result())) == 3
    assert check(case, result(["60 minutes"], ["check"], location="City Hospital")) == []


def test_the_case_list_is_big_enough_and_well_formed() -> None:
    texts = [case.text for case in CASES]

    assert len(CASES) >= 20
    assert len(set(texts)) == len(texts)
    assert NOW.utcoffset() is not None


def test_the_report_counts_passes_failures_and_unevaluated_cases_separately() -> None:
    outcomes = [
        Outcome("a", [], error=None),
        Outcome("b", ["start_time: expected '09:00', got '10:00'"], error=None),
        Outcome("c", [], error="the model could not be reached"),
    ]

    report = render("test-model", outcomes)

    assert "1 passed, 1 failed, 1 not evaluated" in report
    assert "`test-model`" in report
    failures = report.split("## Failures")[1].split("## Not evaluated")[0]
    assert "start_time" in failures and "**c**" not in failures
    assert "the model could not be reached" in report.split("## Not evaluated")[1]


def test_a_clean_report_has_no_problem_sections() -> None:
    report = render("test-model", [Outcome("a", [], error=None)])

    assert "1 passed, 0 failed, 0 not evaluated" in report
    assert "## Failures" not in report and "## Not evaluated" not in report


def test_the_evaluation_stays_under_the_free_tier_request_limit() -> None:
    # The free tier allows 15 requests a minute per project; leave room for the app itself.
    assert 60 / PAUSE_SECONDS <= 12


def test_the_report_is_written_even_where_its_folder_does_not_exist_yet(
    tmp_path: Path,
) -> None:
    # docs/ is not in the repository, so a fresh clone does not have it.
    report = tmp_path / "docs" / "parsing-evaluation.md"

    write_report(report, "# Report\n")

    assert report.read_text() == "# Report\n"
