import uuid
import requests
import json


CARD_ID = "28556947-0d32-4b80-a503-ca10fd81ecc7"
URL = "https://alt-platform-server.production.internal.onlyalt.com/graphql/AssetMarketTransactions"

QUERY = """
query AssetMarketTransactions($id: ID!, $marketTransactionFilter: MarketTransactionFilter!) {
  asset(id: $id) {
    id
    marketTransactions(marketTransactionFilter: $marketTransactionFilter) {
      date auctionHouse auctionType price
      attributes { gradingCompany gradeNumber url }
      consolidatedSkippedReason
    }
  }
}
"""

body = {
    "operationName": "AssetMarketTransactions",
    "variables": {
        "id": CARD_ID,
        "marketTransactionFilter": {"allGrades": False, "gradingCompany": "PSA",
                                    "gradeNumber": "10.0", "showSkipped": True},
    },
    "query": QUERY,
}
headers = {
    "origin": "https://alt.xyz",
    "referer": "https://alt.xyz/",
    "allow-read-replica": "true",
    "idempotency-key": str(uuid.uuid4()),
    "user-agent": "jjump88",
}

r = requests.post(URL, json=body, headers=headers, timeout=30)
r.raise_for_status()

sales = r.json()["data"]["asset"]["marketTransactions"]
sales = [s for s in sales if s["consolidatedSkippedReason"] not in ("RELISTED", "NOT_PAID", "PENDING")]
sales.sort(key=lambda s: s["date"], reverse=True)

for s in sales[:10]:
    print(f"{s['date']}  {s['auctionType']:<11} {s['auctionHouse']:<12} {s['price']:>8}  {s['consolidatedSkippedReason'] or ''} {s['attributes']['url']}")