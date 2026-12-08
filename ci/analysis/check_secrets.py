import json
import sys

data = json.load(open(sys.argv[1], encoding="utf-8"))
results = data.get("results") or {}
if results:
    for path, items in results.items():
        for item in items:
            print(f"SECRET {path}:{item['line_number']} {item['type']}")
    sys.exit(1)
print("No secrets found")
