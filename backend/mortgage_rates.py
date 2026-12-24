"""Public ATB client rates. Never substitute posted rates or APRs."""
from datetime import datetime, timezone, timedelta
import re
import threading
import urllib.request

from lxml import html

URL = "https://www.atb.com/resources/rates/mortgage-rates/"
_lock = threading.Lock()
_cache = None


def parse_rates(content):
    rates = {}
    section = product = ""
    products = {"closed fixed-rate mortgages": "fixed",
                "closed variable-rate mortgages": "variable",
                "open variable-rate mortgages": "variable"}
    for node in html.fromstring(content).xpath("//h2 | //table"):
        if node.tag == "h2":
            product = " ".join(node.text_content().lower().split())
            if product in ("client rates", "posted rates"):
                section = product
            continue
        if section != "client rates" or product not in products:
            continue
        for row in node.xpath(".//tr"):
            cells = [" ".join(c.text_content().lower().split()) for c in row.xpath("./td | ./th")]
            if len(cells) != 2:
                continue
            term = re.fullmatch(r"([135]) years?", cells[0])
            rate = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%", cells[1])
            if not term or not rate or not 0 < float(rate[1]) < 30:
                continue
            key = products[product] + term[1]
            if key not in rates or product.startswith("closed"):
                rates[key] = dict(rate=float(rate[1]), type=product.split()[0])
    if not rates:
        raise ValueError("No client rates found.")
    return rates


def get_rates():
    global _cache
    with _lock:
        now = datetime.now(timezone.utc)
        if _cache and now - datetime.fromisoformat(_cache["fetched"]) < timedelta(hours=4):
            return _cache
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as response:
                rates = parse_rates(response.read(2_000_000))
            _cache = dict(rates=rates, fetched=now.isoformat(), source=URL)
            return _cache
        except (OSError, ValueError, html.etree.ParserError):
            return dict(rates={}, fetched=None, source=URL)
