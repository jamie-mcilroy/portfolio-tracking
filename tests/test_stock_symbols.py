import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import server


class StockSymbolTests(unittest.TestCase):
    def test_canadian_share_classes_and_trust_units_use_yahoo_hyphens(self):
        for market in ("CDN", "CAN", "CA", "TSX", "TSXV"):
            for symbol, expected in (("CCL.B", "CCL-B.TO"), ("CCL-B", "CCL-B.TO"),
                                     ("CTC.A", "CTC-A.TO"), ("BIP.UN", "BIP-UN.TO"),
                                     ("TD", "TD.TO"), (" ccl.b ", "CCL-B.TO")):
                with self.subTest(symbol=symbol, market=market):
                    self.assertEqual(server.yahoo_symbol_for(symbol, market), expected)
        self.assertEqual(server.yahoo_symbol_for("BRK.B", "US"), "BRK-B")
        self.assertEqual(server.yahoo_symbol_for("AAPL", "US"), "AAPL")
        self.assertEqual(server.yahoo_symbol_for("USDCAD", "FX"), "USDCAD")
        self.assertEqual(server.yahoo_symbol_for("CASH", ""), "")
        self.assertEqual(server.yahoo_symbol_for("FUND", "PRIVATE"), "")

    def test_ccl_watchlist_refresh_fetches_and_reads_correct_yahoo_cache(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            ticker = Mock()
            ticker.get_info.return_value = {"currency": "CAD", "trailingEps": 4.5, "trailingPE": 20,
                                           "bookValue": 30, "fiftyTwoWeekHigh": 110, "fiftyTwoWeekLow": 80}
            yahoo = SimpleNamespace(Ticker=Mock(return_value=ticker))
            with patch.multiple(server, BASE_DIR=root, DATA_DIR=root / "data",
                                IMPORT_DIR=root / "data/imports", DB_PATH=root / "data/portfolio.db"), \
                 patch.dict("sys.modules", {"yfinance": yahoo}), \
                 patch.object(server, "get_summary", return_value={"holdings": []}), \
                 patch.object(server, "refresh_stock_analytics"), \
                 patch.object(server, "refresh_stock_eps_history"):
                # An existing watchlist entry and failed cache need no migration.
                server.init_db()
                now = server.utc_now()
                with server.get_connection() as conn:
                    conn.execute("""INSERT INTO fundamentals_watchlist
                        (symbol, market, description, active, created_at, updated_at)
                        VALUES ('CCL.B', 'CDN', 'CCL Industries', 1, ?, ?)""", (now, now))
                    conn.execute("""INSERT INTO stock_fundamentals
                        (yahoo_symbol, symbol, market, fetched_at, status, error)
                        VALUES ('CCL.B.TO', 'CCL.B', 'CDN', ?, 'error', 'Symbol not found')""", (now,))
                result = server.get_fundamentals(refresh=True)
                yahoo.Ticker.assert_called_once_with("CCL-B.TO")
                self.assertEqual(len(result["rows"]), 1)
                row = result["rows"][0]
                self.assertEqual(row["symbol"], "CCL.B")
                self.assertEqual(row["yahoo_symbol"], "CCL-B.TO")
                self.assertEqual(row["eps_current"], 4.5)
                self.assertEqual(row["pe_ratio"], 20)
                self.assertEqual(row["fifty_two_week_high"], 110)
                self.assertIsNone(row["error"])
                server.get_fundamentals()
                yahoo.Ticker.assert_called_once()


if __name__ == "__main__":
    unittest.main()
