import asyncio
import io
import tempfile
import unittest
from datetime import datetime, time
from pathlib import Path
from unittest.mock import patch

from fastapi import BackgroundTasks, UploadFile, HTTPException

import server
from backend import family_books as books, main


BMO = b"""Security,Qty.,Average Cost (CAD),Current Price (CAD),Total Cost (CAD),Market Value (CAD),Unrealized Gain/Loss (CAD),Unrealized Gain/Loss %,Account %
ABC:CA,10,8,9,80,90,10,12.5%,100%
Total,,,,,90,10,12.5%,100%
"""
DETAILS = b"""Total market value,,140 C
Cash,,20 C
Account #,Asset Class,Sector,Account Type,Currency,Symbol,Security Description,Quantity,Average cost,,Current price,,Total cost,,Market Value,,
,Equity,,Cash,USD,BRK.B:US,Class B,2,40,USD,50,USD,80,USD,140,CAD,
Exchange Rate: 1 CAD = 0.714 USD  1 USD = 1.4 CAD
"""


class FamilyBooksTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        paths = patch.multiple(server, DB_PATH=root/"test.db", DATA_DIR=root, IMPORT_DIR=root/"imports")
        paths.start()
        self.addCleanup(paths.stop)
        server.init_db()

    def upload(self, owner, data, save=True):
        tasks = BackgroundTasks()
        result = asyncio.run(main.import_family_book(tasks, owner, UploadFile(io.BytesIO(data)), save, "test"))
        self.assertEqual(len(tasks.tasks), int(save))
        return result

    def test_import_preview_and_isolation(self):
        before = server.get_summary()["totals"]
        self.upload("stuart", DETAILS, False)
        self.assertIsNone(main.family_book("stuart"))
        self.upload("bridget", BMO)
        self.assertIsNone(main.family_book("stuart"))
        result = self.upload("stuart", DETAILS)
        self.assertEqual(result["cash"], 20)
        self.assertEqual(result["totals"]["cost"], 112)
        self.assertEqual(result["totals"]["roi"], 28)
        self.assertIsNone(result["totals"]["change"])
        self.assertIsNone(result["totals"]["income"])
        self.assertEqual({r["yahoo_symbol"] for r in server.active_price_targets()}, {"BRK-B", "ABC.TO"})
        self.assertEqual(server.get_summary()["totals"], before)
        with self.assertRaises(HTTPException):
            main.family_owner("household")

    def test_invalid_files(self):
        for content in [b"", BMO.replace(b",,,,90", b",,,,80"), DETAILS.replace(b",Equity", b"123,Equity"),
                        DETAILS.split(b"Exchange Rate")[0]]:
            with self.assertRaises(ValueError):
                books.parse(content)

    def test_market_data_and_weighted_totals(self):
        data = BMO.replace(b"Total,,,,,90", b"XYZ:CA,5,10,12,50,60,10,20%,40%\nTotal,,,,,150")
        self.upload("bridget", data)
        with server.get_connection() as c:
            c.executemany("""INSERT INTO latest_prices(symbol,market,yahoo_symbol,price_cad,previous_close_cad,fetched_at)
                        VALUES(?,'CDN',?,?,?,'2026-12-23')""", [("ABC","ABC.TO",11,10),("XYZ","XYZ.TO",10,12)])
            c.execute("INSERT INTO stock_analytics_refreshes VALUES('XYZ.TO','XYZ','CDN','CAD','2026-12-23','ok',NULL)")
            for month in (1,4,7,10):
                c.execute("INSERT INTO stock_dividend_history VALUES('ABC.TO',?,0.25,'CAD','2026-12-23')",
                          (f"2026-{month:02}-01",))
            result = books.current(c,"bridget")
            a,b = result["positions"]
            self.assertEqual((a["change"], a["change_pct"], a["roi"], a["roi_pct"]), (10,10,30,37.5))
            self.assertEqual((a["income"], b["income"]), (10,0))
            t = result["totals"]
            self.assertEqual((t["change"], t["change_pct"], t["value"], t["roi"], t["income"]), (0,0,160,30,10))
            self.assertAlmostEqual(t["roi_pct"], 3000/130)

    @patch.object(books, "refresh_book_data", return_value=True)
    def test_daily_books(self, refresh):
        self.upload("stuart", DETAILS)
        close = time(16)
        books.run_daily(datetime(2026,12,23,15,59), close)
        self.assertEqual(main.family_book("stuart")["dates"], [])
        refresh.assert_not_called()
        refresh.return_value = False
        books.run_daily(datetime(2026,12,23,16), close)
        self.assertEqual(main.family_book("stuart")["dates"], [])
        refresh.return_value = True
        books.run_daily(datetime(2026,12,23,16,1), close)
        self.upload("stuart", DETAILS.replace(b",2,40,",b",2,30,"))
        self.upload("bridget", BMO)
        books.run_daily(datetime(2026,12,23,17), close)
        books.run_daily(datetime(2026,12,24,16), close)
        self.assertEqual(main.family_book("stuart")["dates"], ["2026-12-24","2026-12-23"])
        self.assertEqual(main.family_book("stuart","2026-12-23")["totals"]["cost"], 112)
        self.assertEqual(main.family_book("stuart","2026-12-24")["totals"]["cost"], 84)
        self.assertEqual(main.family_book("bridget","2026-12-23")["totals"]["cost"], 80)

    @patch.object(server, "ensure_stock_analytics_cache_for_holdings")
    @patch.object(server, "refresh_current_prices")
    def test_after_hours_first_save(self, prices, dividends):
        def refresh():
            with server.get_connection() as c:
                c.execute("""INSERT INTO latest_prices
                    (symbol, market, yahoo_symbol, price_cad, previous_close_cad, fx_to_cad, fetched_at)
                    VALUES ('BRK.B','US','BRK-B',90,85,1.5,'2026-12-23')""")
            return {"status": "ok"}
        prices.side_effect = refresh
        self.upload("stuart", DETAILS)
        books.run_daily(datetime(2026,12,23,21), time(16))
        books.run_daily(datetime(2026,12,23,22), time(16))
        prices.assert_called_once()
        dividends.assert_called_once()
        totals = main.family_book("stuart", "2026-12-23")["totals"]
        self.assertEqual((totals["cost"], totals["value"], totals["roi"], totals["change"]), (112,180,68,10))

    def test_cash_changes_only_current_portfolio_value(self):
        original = self.upload("stuart", DETAILS)
        self.assertEqual(original["totals"]["portfolio_value"], 160)
        books.capture("2026-12-23")
        edited = main.update_family_cash(main.FamilyCash(cash=35.25), "stuart")
        self.assertEqual(edited["totals"], dict(original["totals"], portfolio_value=175.25))
        self.assertEqual(edited["positions"], original["positions"])
        self.assertEqual(main.family_book("stuart")["cash"], 35.25)
        books.capture("2026-12-24")
        self.assertEqual(main.family_book("stuart","2026-12-23")["cash"], 20)
        self.assertEqual(main.family_book("stuart","2026-12-24")["totals"]["portfolio_value"], 175.25)
        self.assertEqual(self.upload("stuart", DETAILS)["cash"], 20)
        for invalid in (-1, 0.001):
            with self.assertRaises(HTTPException):
                main.update_family_cash(main.FamilyCash(cash=invalid), "stuart")

    def test_missing_cash_can_be_entered_and_survives_bmo_import(self):
        self.assertIsNone(self.upload("bridget", BMO)["totals"]["portfolio_value"])
        main.update_family_cash(main.FamilyCash(cash=15), "bridget")
        self.assertEqual(self.upload("bridget", BMO)["totals"]["portfolio_value"], 105)
        result = main.update_family_cash(main.FamilyCash(cash=0), "bridget")
        self.assertEqual(result["totals"]["portfolio_value"], 90)

    @patch.object(books, "lookup_name", return_value="ABC Industries")
    def test_company_names_preview_live_and_daily(self, lookup):
        stuart = self.upload("stuart", DETAILS, False)
        self.assertEqual(stuart["positions"][0]["description"], "Class B")
        preview = self.upload("bridget", BMO, False)
        self.assertEqual(preview["positions"][0]["description"], "ABC Industries")
        live = self.upload("bridget", BMO)
        self.assertEqual(live["positions"][0]["description"], "ABC Industries")
        books.capture("2026-12-23")
        daily = main.family_book("bridget", "2026-12-23")
        self.assertEqual(daily["positions"][0]["description"], "ABC Industries")
        self.upload("bridget", BMO, False)
        lookup.assert_called_once_with("ABC.TO")

    @patch.object(books, "lookup_name", side_effect=TimeoutError)
    def test_missing_name_does_not_block_import(self, lookup):
        self.assertEqual(self.upload("bridget", BMO, False)["positions"][0]["description"], "")
        self.assertEqual(self.upload("bridget", BMO)["positions"][0]["symbol"], "ABC")

    def test_book_value_import_and_daily_privacy(self):
        raw = b"""Private identifier
Private owner
Securities held in,Closing value of securities,Book value of securities,Gain/loss $,Gain/loss %
CAD,110,100,10,10
USD,0,0,,
Asset type,Currency held in,Symbol,Market,Description,Quantity,Average Cost,Closing price,Closing value,Book value
Equities,CAD,ABC,CDN,Example,3,33.3333,36.6667,110,100
"""
        redacted = raw[raw.index(b"Securities held in"):]
        self.assertEqual(books.parse(raw), books.parse(redacted))
        self.upload("callum", redacted)
        books.capture("2026-12-23")
        for book in (main.family_book("callum"), main.family_book("callum","2026-12-23")):
            self.assertNotIn("Private", str(book))
            self.assertEqual(book["totals"]["cost"],100)
            self.assertEqual(book["totals"]["roi"],10)
            self.assertIsNone(book["cash"])
        for bad in (raw.replace(b"CAD,110", b"CAD,120"), raw.replace(b"110,100,10", b"110,101,10"),
                    raw.replace(b"USD,0,0", b"USD,9,9")):
            with self.assertRaises(ValueError):
                books.parse(bad)
