import time


from config.settings import HttpConfig
from collectors.exceptions import CollectorError
from collectors.sportsdb_collector import SportsDBCollector
from storage.json_storage import save_json


def collect_matches(collector, leagues):

    all_matches = []
    failed_leagues = []

    for league in leagues:

        league_id = league["idLeague"]
        league_name = league["strLeague"]

        try:
            matches = collector.get_matches(league_id)

            print(f"{league_name}: {len(matches)} matches")

            all_matches.extend(matches)

        except CollectorError as error:

            print(f"ERROR: {league_name}: {error}")

            failed_leagues.append(league_name)

        time.sleep(HttpConfig.REQUEST_DELAY)

    return all_matches, failed_leagues


def print_summary(leagues, matches, failed_leagues):

    print("\nCOLLECTION SUMMARY")

    print(f"Total leagues: {len(leagues)}")
    print(f"Successful leagues: {len(leagues) - len(failed_leagues)}")
    print(f"Failed leagues: {len(failed_leagues)}")
    print(f"Total matches: {len(matches)}")

    if failed_leagues:
        print(f"Failed leagues: {failed_leagues}")


def save_matches(matches, failed_leagues):

    if failed_leagues:
        save_json(matches, "matches_partial.json")
    else:
        save_json(matches, "matches.json")


def main():

    collector = SportsDBCollector()

    # Collect leagues
    leagues = collector.get_leagues()

    print(f"Found {len(leagues)} leagues")

    save_json(leagues, "leagues.json")

    # Collect matches
    matches, failed_leagues = collect_matches(
        collector,
        leagues
    )

    # Print summary
    print_summary(leagues, matches, failed_leagues)

    # Save matches
    save_matches(matches, failed_leagues)


if __name__ == "__main__":
    main()
