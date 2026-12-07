from collectors.sportsdb_collector import SportsDBCollector

collector = SportsDBCollector()

leagues = collector.get_leagues()

print(f"Found {len(leagues)} leagues")