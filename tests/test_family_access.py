import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server
from backend import main, family_books


class FamilyAccess(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        paths = patch.multiple(server, DB_PATH=root/"test.db", DATA_DIR=root, IMPORT_DIR=root/"imports")
        paths.start()
        self.addCleanup(paths.stop)
        for name, scope in (("first", "stuart"), ("second", "bridget"), ("third", "callum"), ("parent", "household")):
            server.create_user(name, "temporary-test", access_scope=scope)
        server.create_user("manager", "temporary-test", is_admin=True)

    def request(self, user, path, method="GET", payload=None, status=200):
        async def send_request():
            messages = []
            route, _, query = path.partition("?")
            if isinstance(payload, bytes):
                body = (b'--sample\r\nContent-Disposition: form-data; name="file"; filename="test.csv"\r\n'
                        b'Content-Type: text/csv\r\n\r\n' + payload + b'\r\n--sample--\r\n')
                content_type = b"multipart/form-data; boundary=sample"
            else:
                body = json.dumps(payload).encode() if payload is not None else b""
                content_type = b"application/json"
            headers = [(b"content-type", content_type)]
            if user:
                headers.append((b"cookie", f"{main.SESSION_COOKIE}={main.create_session(user)}".encode()))
            scope = dict(type="http", method=method, path=route, query_string=query.encode(), headers=headers,
                         scheme="http", server=("test",80), client=("127.0.0.1",1234), http_version="1.1")
            async def receive():
                return dict(type="http.request", body=body, more_body=False)
            async def send(message):
                messages.append(message)
            await main.app(scope, receive, send)
            self.assertEqual(messages[0]["status"], status, (user, path))
            return json.loads(messages[1]["body"])
        return asyncio.run(send_request())

    def test_identity_and_access(self):
        for user, own in (("first","stuart"), ("second","bridget"), ("third","callum")):
            result = self.request(None, "/api/login", "POST", dict(username=user, password="temporary-test"))
            self.assertEqual(result["access_scope"], own)
            self.assertEqual(self.request(user, "/api/me")["access_scope"], own)
            self.request(user, "/api/family/" + own)
            for other in set(family_books.OWNERS) - {own}:
                self.request(user, "/api/family/" + other + "?day=2026-12-23", status=403)
                self.request(user, "/api/family/" + other + "/cash", "PATCH", {"cash": 100}, 403)
                self.request(user, "/api/family/" + other + "?save=true", "POST", b"invalid", 403)
            for path in ("summary","accounts","net-worth","balance-snapshots","transactions","income/weekly",
                         "users","admin/cash","prices/status","stocks/ABC/income-estimate"):
                self.request(user, "/api/" + path, status=403)
        for path in ("family/stuart","fundamentals","stocks/ABC"):
            self.request(None, "/api/" + path, status=401)
        self.request("parent", "/api/summary")
        for owner in family_books.OWNERS:
            self.request("parent", "/api/family/" + owner)
        self.request("parent", "/api/users", status=403)

    def test_admin_creation(self):
        payload = dict(username="child", password="temporary-test", access_scope="bridget")
        self.request("first", "/api/users", "POST", payload, 403)
        self.request("manager", "/api/users", "POST", dict(payload, is_admin=True), 400)
        self.request("manager", "/api/users", "POST", dict(payload, access_scope="other"), 400)
        result = self.request("manager", "/api/users", "POST", payload)
        self.assertEqual(result["user"]["access_scope"], "bridget")
        self.assertNotIn("password_hash", result["user"])
        self.request("child", "/api/summary", status=403)

    def test_private_fundamentals_and_import(self):
        for fn in ("ensure_stock_analytics_cache_for_targets", "ensure_stock_eps_cache_for_targets",
                   "refresh_stock_fundamentals","refresh_stock_analytics","get_summary","stock_holdings"):
            stub = patch.object(server,fn)
            stub.start()
            self.addCleanup(stub.stop)
        with patch.object(family_books, "refresh_book_data"):
            for user, owner, ticker in (("first","stuart","AAA"),("second","bridget","BBB"),("third","callum","CCC")):
                csv = ("Security,Qty.,Average Cost (CAD),Current Price (CAD),Total Cost (CAD),Market Value (CAD)\n"
                       f"{ticker}:CA,10,2,3,20,30\nTotal,,,,,30\n").encode()
                self.request(user, f"/api/family/{owner}?save=true", "POST", csv)
                self.request(user, f"/api/family/{owner}/cash", "PATCH", dict(cash=15))
        family_books.capture("2026-12-23")
        result = self.request("first","/api/family/stuart?day=2026-12-23")
        self.assertEqual(result["totals"]["portfolio_value"],45)
        route = "/api/fundamentals/watchlist"
        self.request("first",route,"POST",dict(symbol="TEST",market="CDN",description="Private"))
        self.request("second",route+"/TEST","DELETE")
        for user, tickers in (("first",{"AAA","TEST"}),("second",{"BBB"}),("third",{"CCC"})):
            rows = self.request(user,"/api/fundamentals")["rows"]
            self.assertEqual({row["symbol"] for row in rows}, tickers)
            self.assertIsNone(self.request(user,"/api/stocks/AAA?market=CDN")["holdings"])
        server.get_summary.assert_not_called()
        server.stock_holdings.assert_not_called()

    def test_existing_users_keep_household_access(self):
        with server.get_connection() as conn:
            conn.execute("ALTER TABLE users DROP COLUMN access_scope")
        server.init_db()
        self.assertEqual(self.request("parent","/api/me")["access_scope"], "household")
        self.request("parent", "/api/summary")
        self.request("manager", "/api/users")

    def test_route_access_defaults(self):
        public = {"/api/login", "/api/logout", "/api/health"}
        shared = {"/api/buying/listing", "/api/buying/rates", "/api/me", "/api/stocks/{symbol}", "/api/fundamentals",
                  "/api/fundamentals/watchlist", "/api/fundamentals/watchlist/{symbol}"}
        for route in main.app.routes:
            if not route.path.startswith("/api/") or route.path in public:
                continue
            calls = {d.call for d in route.dependant.dependencies}
            if route.path == "/api/kids":
                self.assertIn(main.require_kids_access, calls)
            elif route.path.startswith("/api/family/"):
                self.assertIn(main.family_owner, calls, route.path)
            elif route.path in shared:
                self.assertTrue(calls & {main.session_user, main.book_scope}, route.path)
            else:
                self.assertTrue(calls & {main.require_auth, main.require_admin}, route.path)

    @patch.object(main.real_estate, "fetch_listing", return_value={"price": 270000})
    @patch.object(main.mortgage_rates, "get_rates", return_value={"rates": {}})
    def test_buying_access(self, rates, lookup):
        for name in ("parent", "first", "second", "third", "manager"):
            self.request(name, "/api/buying/rates")
            self.request(name, "/api/buying/listing", "POST", {"mls":"A2338340"})
        self.assertEqual(lookup.call_count, 5)
        self.request(None, "/api/buying/rates", status=401)
        self.request(None, "/api/buying/listing", "POST", {"mls":"A2338340"}, 401)
        for user in ("first","second","third"):
            self.request(user, "/api/real-estate/condos", "POST", {"mls":"A2338340"}, 403)
        for route in ("family/stuart", "family/bridget", "summary", "users", "net-worth"):
            self.request("third", "/api/" + route, status=403)

    def test_kids_access(self):
        server.create_user("michelle", "temporary-test")
        self.request(None, "/api/kids", status=401)
        for user in ("first", "second", "third", "parent"):
            self.assertFalse(self.request(user, "/api/me")["can_view_kids"])
            self.request(user, "/api/kids", status=403)
        for user in ("manager", "michelle"):
            self.assertTrue(self.request(user, "/api/me")["can_view_kids"])
            data = self.request(user, "/api/kids")
            self.assertEqual([r["owner"] for r in data["accounts"]], ["callum", "stuart", "bridget"])
            self.assertIsNone(data["combined"])
        self.request("michelle", "/api/users", status=403)
        self.assertFalse(main.can_view_kids(dict(username="michelle", access_scope="stuart", is_admin=False)))

    def test_combined_kids_metrics(self):
        def book(value, cost, previous, income, cash):
            totals = family_books.metrics(value, cost, previous, income)
            totals["portfolio_value"] = value + cash if cash is not None else None
            return dict(totals=totals, cash=cash, positions=[dict(as_of="today", symbol="private")])
        books = [book(110, 80, 100, 12, 0), book(180, 200, 200, 18, 30), book(220, 120, 200, 6, 10)]
        with patch.object(family_books, "current", side_effect=books):
            result = self.request("manager", "/api/kids")
        self.assertNotIn("private", str(result))
        self.assertEqual(result["combined"], dict(value=510, portfolio_value=550, cost=400, change=10,
                                                  change_pct=2, roi=110, roi_pct=27.5, income=36))
        partial = book(75, 70, None, None, None)
        partial["positions"][0]["as_of"] = None
        with patch.object(family_books, "current", side_effect=[partial, books[0], None]):
            result = self.request("manager", "/api/kids")
        self.assertEqual(result["combined"]["value"], 185)
        self.assertEqual(result["accounts"][0]["csv_prices"], 1)
        for key in ("portfolio_value", "change", "change_pct", "income"):
            self.assertIsNone(result["combined"][key])
