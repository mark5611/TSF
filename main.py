import json
import re
import sys
import time

import requests
from bs4 import BeautifulSoup

LINKS_FILE = "./links.txt"
PRICES_FILE = "./stationPrices.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; TSF price scraper)"}
PRICE_PATTERN = re.compile(r"^(?P<name>.+?)(?P<price>\d,\d+)\s*€")


def load_links(path):
    links = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name, url = line.split(maxsplit=1)
            links[name] = url
    return links


def load_previous(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


class Station:
    def __init__(self, name, url):
        self.name = name
        self.url = url
        self.prices = {}

    def fetch(self, attempts=3, delay=2):
        """Fill self.prices. Return True on success, False on any failure."""
        last_error = "no prices found on page"
        for attempt in range(1, attempts + 1):
            try:
                resp = requests.get(self.url, headers=HEADERS, timeout=10)
                resp.raise_for_status()
            except requests.RequestException as e:
                last_error = str(e)
                status = getattr(e.response, "status_code", None)
                # 4xx (e.g. 404 dead link) won't fix itself by retrying
                if status is not None and 400 <= status < 500 and status != 429:
                    break
            else:
                self.prices = self.parse(resp.content)
                if self.prices:
                    return True
            if attempt < attempts:
                time.sleep(delay)
        print(f"[WARN] {self.name}: {last_error}", file=sys.stderr)
        return False

    @staticmethod
    def parse(html):
        prices = {}
        soup = BeautifulSoup(html, "html.parser")
        for div in soup.find_all("div", class_="preis_gross"):
            m = PRICE_PATTERN.match(div.get_text(strip=True))
            if m:
                prices[m["name"].strip()] = float(m["price"].replace(",", "."))
        return prices


def main():
    links = load_links(LINKS_FILE)
    previous = load_previous(PRICES_FILE)
    results = {}
    failed = []

    for name, url in links.items():
        station = Station(name, url)
        if station.fetch():
            results[name] = station.prices
            print(f"{name}\n----------")
            for fuel, price in station.prices.items():
                print(f"{fuel}: {price}€")
            print()
        else:
            failed.append(name)
            if name in previous:
                results[name] = previous[name]
                print(f"{name}: kept last known prices\n")

    with open(PRICES_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    if failed:
        print(f"[WARN] failed stations: {', '.join(failed)}", file=sys.stderr)
    # Fail the job only if nothing at all could be scraped, so CI still alerts
    if links and len(failed) == len(links):
        sys.exit(1)


if __name__ == "__main__":
    main()
