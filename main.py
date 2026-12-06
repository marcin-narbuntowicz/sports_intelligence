
from collectors.matches_collector import get_matches
from storage.json_storage import save_matches

print("sports_intelligence")
matches = get_matches()
save_matches(matches)