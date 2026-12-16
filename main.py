"""Application entry point for the sports intelligence pipeline."""

from pipeline.models import PipelineResult
from pipeline.orchestrator import run_pipeline


def print_summary(result: PipelineResult) -> None:
    """Display pipeline execution metrics and diagnostics."""
    print("\nPIPELINE EXECUTION SUMMARY")

    print(f"Status: {result.status.name}")
    print(f"SportsDB matches: {result.sportsdb_matches}")
    print(f"Odds events: {result.odds_events}")
    print(f"Matched events: {result.matched_events}")
    print(f"Duration: {result.duration_seconds:.2f} seconds")

    if result.missing_league_ids:
        print(
            "Missing league IDs: "
            f"{', '.join(result.missing_league_ids)}"
        )

    if result.failed_league_ids:
        print(
            "Failed league IDs: "
            f"{', '.join(result.failed_league_ids)}"
        )

    if result.failed_odds_sports:
        print(
            "Failed odds sports: "
            f"{', '.join(result.failed_odds_sports)}"
        )

    if result.skipped_odds_sports:
        print(
            "Skipped odds sports: "
            f"{', '.join(result.skipped_odds_sports)}"
        )

    if result.error_message:
        print(f"Error: {result.error_message}")


def main() -> int:
    """Execute the application and return its exit code."""
    result = run_pipeline()

    print_summary(result)

    return int(result.status)

if __name__ == "__main__":
    raise SystemExit(main())
