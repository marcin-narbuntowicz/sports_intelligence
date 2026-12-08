import json
from pathlib import Path


def save_json(data, filename):
    file_path = Path("data") / filename

    file_path.parent.mkdir(parents=True, exist_ok=True)

    with open(file_path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)

    print(f"Data saved to: {file_path}")
