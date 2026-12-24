import unittest
from unittest.mock import patch
from backend import mortgage_rates as rates


class RateTests(unittest.TestCase):
    def test_client_products_only(self):
        page = """<h2>Client Rates</h2>
        <h2>Closed fixed-rate mortgages</h2>
        <table><tr><td>1 year</td><td>5.10%</td></tr><tr><td>30 month</td><td>4.20%</td></tr></table>
        <h2>Closed variable-rate mortgages</h2><table><tr><td>5 years</td><td>4.51%</td></tr></table>
        <h2>Open variable-rate mortgages</h2><table><tr><td>1 year</td><td>6.20%</td></tr></table>
        <h2>Posted Rates</h2>
        <h2>Closed variable-rate mortgages</h2><table><tr><td>5 years</td><td>7.00%</td></tr></table>"""
        self.assertEqual(rates.parse_rates(page), {
            "fixed1": {"type": "closed", "rate": 5.1},
            "variable5": {"type": "closed", "rate": 4.51},
            "variable1": {"type": "open", "rate": 6.2}
        })

    @patch.object(rates, "_cache", None)
    @patch.object(rates.urllib.request, "urlopen", side_effect=TimeoutError)
    def test_offline(self, request):
        self.assertEqual(rates.get_rates()["rates"], {})
