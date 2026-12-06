import json

from config.settings import DATA_FILE
def save_matches(matches):
    with open(DATA_FILE, "w") as file:
        json.dump(matches, file, indent=4)

    print(f"Saved {len(matches)} matches")