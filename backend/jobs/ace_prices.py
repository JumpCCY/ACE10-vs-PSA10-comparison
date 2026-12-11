import requests
import os
from dotenv import load_dotenv
import base64
import re
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))  # backend/.env
CLIENT_ID = os.getenv('CLIENT_ID')
CLIENT_SECRET = os.getenv('CLIENT_SECRET')

BAD_KEYWORDS = {
    "contender",
    "likely",
    "candidate",
    "possible",
    "looks",
    "would grade",
    "raw",
    "psa 9",
    "psa9",
    "equivalent",
    "9.5",
    "potential",
}


class EbayScraper:
    def __init__(self, access_token: str):
        self.access_token = access_token

    def ebay_search_ace10(self, query: str, card_number: str):
        """
        Cheapest ACE 10 Buy It Now on eBay UK for one card.

        :param query: search text, e.g. "Mega Lucario ex 188 ACE 10"
        :type query: str
        :param card_number: the card's number, e.g. "188"
        :type card_number: str
        :return: the price as a float, or None if no real ACE 10 listing was found
        :rtype: float | None
        """
        response = requests.get(
            url="https://api.ebay.com/buy/browse/v1/item_summary/search",
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
                "X-EBAY-C-MARKETPLACE-ID": "EBAY_GB",
            },
            params={"q": query, "limit": "50", "sort": "price", "filter" : "buyingOptions:{FIXED_PRICE}"},
            timeout=30,
        )
        list_of_items = (
            response.json()
        )  # if itemSummaries not in response.json() use empty list instead

        price_list = {}
        for item in list_of_items.get("itemSummaries", []):
            title = item.get("title")
            price = item.get("price").get("value")
            url = item.get("itemWebUrl")
            if title not in price_list:
                 price_list[title] = {
                    "price": float(price),
                    "currency": item.get("price").get("currency"),
                    "url": item.get("itemWebUrl"),
                    "title": title,
                }

        # cleaning bad keywords
        ACE10 = re.compile(r"\bace[\s-]*10\b", re.I)
        BAD = re.compile(r"\b(" + "|".join(re.escape(b) for b in BAD_KEYWORDS) + r")\b", re.I)
        GRADE = re.compile(r"\b(ace|psa|cgc|bgs|sgc|tag)[\s-]*\d+(\.\d)?\b", re.I)
        for title in list(price_list.keys()):
            if not ACE10.search(title):
                del price_list[title]
                continue
            if BAD.search(title):
                del price_list[title]
                continue
            if not re.search(rf"(?<!\d)#?\s?{card_number}(?:/\d+)?(?!\d)", GRADE.sub(" ", title)): # get the card number in the listing ignoring 10 in PSA or other grading company
                del price_list[title]
                continue
            if "Japanese" not in query and re.search(r"\b(jpn|japanese)\b", title, re.I):  # English card, Japanese listing
                del price_list[title]
                continue

        if not price_list:
            return None

        #return float(list(price_list.values())[0])
        return list(price_list.values())[0]

def get_access_token() -> str:
    """
    Docstring for get_access_token

    :return: acess token for eBay API
    :rtype: str
    """
    encoded_credentials = base64.b64encode(
        f"{CLIENT_ID}:{CLIENT_SECRET}".encode()
    ).decode()

    response = requests.post(
        url="https://api.ebay.com/identity/v1/oauth2/token",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": f"Basic {encoded_credentials}",
        },
        data={
            "grant_type": "client_credentials",
            "scope": "https://api.ebay.com/oauth/api_scope",
        },
    )
    return response.json()["access_token"]

if __name__ =="__main__":
    access_token = get_access_token()
    search_instance = EbayScraper(access_token)
    results_ACE10 = search_instance.ebay_search_ace10(f"Latias Ex 239 ACE 10", 239)
    print(results_ACE10)
