import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(HERE, "alt_search_sample.json"), "r", encoding="utf-8") as file:
    data = json.load(file)

print(data["hits"])