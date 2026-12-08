
from collectors.sportsdb_collector import SportsDBCollector
from storage.json_storage import save_json


collector = SportsDBCollector()

leagues = collector.get_leagues()

print(f"Found {len(leagues)} leagues")

save_json(leagues, "leagues.json")
