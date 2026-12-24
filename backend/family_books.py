"""Separate TFSA positions and daily books. Only market data is shared."""
import csv
import io
import json
import math
import re
import threading

import server

OWNERS = ("callum", "stuart", "bridget")
_refresh_lock = threading.Lock()


def amount(text):
    value = float(text.strip().replace(",", "").removesuffix(" C"))
    if not math.isfinite(value) or not 0 <= value <= 1e10:
        raise ValueError
    return value


def parse_book_value(rows):
    header = next(i for i, row in enumerate(rows) if row[0] == "Asset type")
    if rows[header][:10] != ["Asset type", "Currency held in", "Symbol", "Market",
                             "Description", "Quantity", "Average Cost", "Closing price",
                             "Closing value", "Book value"]:
        raise ValueError
    summary = {r[0]: (amount(r[1]), amount(r[2])) for r in rows[1:header]}
    # This export doesn't supply an FX rate. Never sum USD and CAD amounts.
    if "CAD" not in summary or any(pair != (0, 0) for code, pair in summary.items() if code != "CAD"):
        raise ValueError
    positions = []
    seen = set()
    for row in rows[header+1:]:
        symbol = row[2].strip().upper()
        if (row[1] != "CAD" or row[3] != "CDN" or symbol in seen
                or not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", symbol)):
            raise ValueError
        seen.add(symbol)
        qty, average, value, cost = map(amount, (row[5], row[6], row[8], row[9]))
        if not qty:
            raise ValueError
        # The broker rounds its per-share average. Preserve the exact book cost.
        positions.append(dict(symbol=symbol, market="CDN", currency="CAD", description=row[4].strip(),
                              quantity=qty, average=average, cost_currency="CAD",
                              cost=cost, imported_value=value))
    if not positions or any(abs(sum(p[key] for p in positions) - expected) > .01
                            for key, expected in zip(("imported_value", "cost"), summary["CAD"])):
        raise ValueError
    return dict(positions=positions, cash=None, fx=None)


def parse(content):
    try:
        rows = [r for r in csv.reader(io.StringIO(content.decode("utf-8-sig")), strict=True)
                if any(c.strip() for c in r)]
        summary = next((i for i, row in enumerate(rows) if row[:3] == [
            "Securities held in", "Closing value of securities", "Book value of securities"]), None)
        if summary is not None:
            return parse_book_value(rows[summary:])
        bmo = rows[0][:3] == ["Security", "Qty.", "Average Cost (CAD)"]
        cash = None
        fx = None
        if bmo:
            if rows[-1][0] != "Total" or rows[0][5] != "Market Value (CAD)":
                raise ValueError
            expected = amount(rows[-1][5])
            lines = rows[1:-1]
        else:
            header = next(i for i, r in enumerate(rows) if r[0] == "Account #")
            if [rows[header][i] for i in (5, 7, 8, 14)] != ["Symbol", "Quantity", "Average cost", "Market Value"]:
                raise ValueError
            expected = amount(next(r[2] for r in rows[:header] if r[0] == "Total market value"))
            cash = amount(next(r[2] for r in rows[:header] if r[0] == "Cash"))
            lines = []
            for row in rows[header+1:]:
                if row[0].startswith("Exchange Rate:"):
                    fx = amount(re.search(r"1 USD\s*=\s*([0-9.]+) CAD", row[0])[1])
                elif row[0].strip():
                    raise ValueError
                else:
                    lines.append(row)
        positions = []
        seen = set()
        for r in lines:
            ticker = r[0 if bmo else 5].strip().upper()
            symbol, suffix = ticker.split(":")
            if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", symbol) or ticker in seen:
                raise ValueError
            seen.add(ticker)
            market, currency = {"CA": ("CDN", "CAD"), "US": ("US", "USD")}[suffix]
            if bmo:
                qty, avg, value = map(amount, (r[1], r[2], r[5]))
                cost_currency = "CAD"
            else:
                qty, avg, value = map(amount, (r[7], r[8], r[14]))
                cost_currency = r[9]
                if cost_currency not in ("USD", "CAD") or r[15] != "CAD":
                    raise ValueError
            conversion = fx if cost_currency == "USD" else 1
            if not conversion or not qty:
                raise ValueError
            positions.append(dict(symbol=symbol, market=market, currency=currency,
                                  description="" if bmo else r[6].strip(),
                                  quantity=qty, average=avg, cost_currency=cost_currency,
                                  cost=qty * avg * conversion, imported_value=value))
        if not positions or abs(sum(h["imported_value"] for h in positions) - expected) > .02:
            raise ValueError
        return dict(positions=positions, cash=cash, fx=fx)
    except (ValueError, KeyError, IndexError, StopIteration, TypeError, csv.Error):
        raise ValueError("Check the CSV format, totals and currencies. Use a redacted CAD Book Value, BMO Holdings or Portfolio Details CSV.") from None


def attach_names(conn, book):
    # Public market metadata only. Household descriptions may contain private notes.
    for h in book["positions"]:
        if not h.get("description"):
            ticker = server.yahoo_symbol_for(h["symbol"], h["market"])
            row = conn.execute("SELECT name FROM security_names WHERE yahoo_symbol=?", (ticker,)).fetchone()
            if row:
                h["description"] = row["name"]
    return book


def lookup_name(ticker):
    import yfinance as yf

    security = yf.Ticker(ticker)
    security.history(period="5d", timeout=5)
    meta = security.history_metadata
    return str(meta.get("longName") or meta.get("shortName") or "").strip()


def resolve_names(positions):
    with server.get_connection() as conn:
        attach_names(conn, {"positions": positions})
    for h in positions:
        if h.get("description"):
            continue
        ticker = server.yahoo_symbol_for(h["symbol"], h["market"])
        try:
            name = lookup_name(ticker)
        except Exception:
            # A missing quote must not prevent imports or daily snapshots.
            continue
        if name:
            h["description"] = name
            with server.get_connection() as conn:
                conn.execute("INSERT OR REPLACE INTO security_names VALUES(?,?)", (ticker, name))


def preserve_missing_cash(conn, owner, book):
    if book["cash"] is None:
        row = conn.execute("SELECT json_extract(payload, '$.cash') AS cash FROM family_positions WHERE owner=?",
                           (owner,)).fetchone()
        if row:
            book["cash"] = row["cash"]


def save(conn, owner, book):
    conn.execute("""INSERT INTO family_positions(owner, payload, saved_at) VALUES(?,?,?)
                    ON CONFLICT(owner) DO UPDATE SET payload=excluded.payload, saved_at=excluded.saved_at""",
                 (owner, json.dumps(book), server.utc_now()))


def targets(conn):
    return [h for row in conn.execute("SELECT payload FROM family_positions")
            for h in json.loads(row["payload"])["positions"]]


def metrics(value, cost, previous, income):
    change = value - previous if previous else None
    return dict(value=value, cost=cost, change=change,
                change_pct=100 * change / previous if previous else None,
                roi=value-cost, roi_pct=100 * (value-cost) / cost if cost else None,
                income=income)


def current(conn, owner):
    record = conn.execute("SELECT * FROM family_positions WHERE owner=?", (owner,)).fetchone()
    if not record:
        return None
    book = json.loads(record["payload"])
    attach_names(conn, book)
    positions = book["positions"]
    for h in positions:
        key = h["symbol"], h["market"]
        quote = conn.execute("""SELECT * FROM latest_prices WHERE symbol=? AND market=?
            AND error IS NULL AND price_cad > 0""", key).fetchone()
        if quote and h["currency"] == "USD" and quote["fx_to_cad"] == 1:
            quote = None  # Shared quote cache uses 1 when FX is unavailable.
        qty = h["quantity"]
        value = quote["price_cad"] * qty if quote else h["imported_value"]
        previous = quote["previous_close_cad"] if quote else None
        h["as_of"] = (quote["quote_time"] or quote["fetched_at"]) if quote else None
        rate = server.cached_dividend_income_rate(conn, *key, h["currency"])
        meta = server.stock_cache_meta(conn, server.yahoo_symbol_for(*key))
        income = None
        if rate:
            income = qty * rate["annual_dividend_per_share"]
        elif meta and meta["status"] == "ok":
            income = 0
        h.update(metrics(value, h["cost"], previous * qty if previous else None, income))
    value = sum(h["value"] for h in positions)
    cost = sum(h["cost"] for h in positions)
    previous = sum(h["value"] - h["change"] for h in positions) if all(
        h["change"] is not None for h in positions) else None
    income = sum(h["income"] for h in positions) if all(h["income"] is not None for h in positions) else None
    book.update(saved_at=record["saved_at"], totals=metrics(value, cost, previous, income))
    book["totals"]["portfolio_value"] = value + book["cash"] if book["cash"] is not None else None
    return book


def kids_summary(conn):
    rows = []
    for owner in OWNERS:
        book = current(conn, owner)
        row = {"owner": owner, "totals": None}
        if book:
            row.update(totals=book["totals"], cash=book["cash"],
                       csv_prices=sum(not h["as_of"] for h in book["positions"]))
        rows.append(row)

    totals = [row["totals"] for row in rows if row["totals"]]
    if not totals:
        return {"accounts": rows, "combined": None}

    def complete_sum(key):
        if all(t[key] is not None for t in totals):
            return sum(t[key] for t in totals)
        return None

    value = complete_sum("value")
    change = complete_sum("change")
    # Rebuild the denominators across accounts instead of averaging percentages.
    previous = value - change if change is not None else None
    combined = metrics(value, complete_sum("cost"), previous, complete_sum("income"))
    combined["portfolio_value"] = complete_sum("portfolio_value")
    return {"accounts": rows, "combined": combined}


def view(conn, owner):
    book = current(conn, owner)
    if book:
        book["dates"] = [row["day"] for row in conn.execute(
            "SELECT day FROM family_daily_books WHERE owner=? ORDER BY day DESC", (owner,))]
    return book


def refresh_data():
    with server.get_connection() as conn:
        holdings = targets(conn)
    if holdings:
        server.ensure_stock_analytics_cache_for_holdings(holdings)
        resolve_names(holdings)


def refresh_book_data():
    # A save just after close can overlap the scheduled run.
    with _refresh_lock:
        status = server.refresh_current_prices()
        if status["status"] == "skipped":
            return False
        refresh_data()
        return True


def capture(day):
    with server.get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        for owner in OWNERS:
            if conn.execute("SELECT 1 FROM family_daily_books WHERE owner=? AND day=?", (owner, day)).fetchone():
                continue
            book = current(conn, owner)
            if book:
                conn.execute("INSERT INTO family_daily_books VALUES(?,?,?)",
                             (owner, day, json.dumps(book)))


def run_daily(now, close):
    if now.time() < close:
        return
    day = now.date().isoformat()
    with server.get_connection() as conn:
        due = conn.execute("""SELECT 1 FROM family_positions p WHERE NOT EXISTS
            (SELECT 1 FROM family_daily_books b WHERE b.owner=p.owner AND b.day=?)""", (day,)).fetchone()
    if due and refresh_book_data():
        capture(day)


def watch(owner, symbol, market, description="", *, remove=False):
    symbol, market = server.normalize_fundamentals_symbol(symbol, market)
    if not symbol or not server.yahoo_symbol_for(symbol, market):
        raise ValueError("A valid ticker is required.")
    with server.get_connection() as conn:
        if remove:
            conn.execute("DELETE FROM family_watchlist WHERE owner=? AND symbol=? AND market=?",
                         (owner, symbol, market))
        else:
            conn.execute("""INSERT INTO family_watchlist VALUES (?,?,?,?)
                            ON CONFLICT(owner,symbol,market) DO UPDATE SET description=excluded.description""",
                         (owner, symbol, market, (description or "").strip()))
    return server.get_fundamentals(owner=owner)
