import asyncio
import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, time as clock_time, timedelta
from pathlib import Path
import secrets
import threading
import time
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from backend import family_books, mortgage_rates, real_estate, net_worth, net_worth_history
from backend.net_worth_report import build_report

from server import (
    BASE_DIR,
    get_connection,
    apply_account_trade,
    authenticate_user,
    balance_snapshot_exists,
    create_user,
    delete_account,
    delete_transaction,
    delete_fundamentals_watchlist_stock,
    ensure_auth_user,
    get_accounts,
    get_dividend_income_estimate,
    get_weekly_income_report,
    income_snapshot_source,
    save_income_snapshot,
    get_balance_snapshots,
    get_fundamentals,
    get_stock_detail,
    get_summary,
    get_user_by_username,
    get_private_fund_marks,
    import_history_content,
    import_content,
    import_path,
    latest_price_status,
    list_login_events,
    list_transactions,
    list_users,
    record_login_event,
    refresh_current_prices,
    save_balance_snapshot,
    save_account,
    save_account_holding_order,
    save_fundamentals_watchlist_stock,
    save_private_fund_mark,
    save_transaction,
    update_account,
    update_balance_snapshot_values,
    update_latest_cash_balance,
    update_latest_cash_balances,
    update_admin_cash_cells,
)


FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
AUTH_USERNAME = os.environ.get("PORTFOLIO_USERNAME", "admin")
AUTH_PASSWORD = os.environ.get("PORTFOLIO_PASSWORD", "changeme")
AUTH_SECRET_KEY = os.environ.get("PORTFOLIO_SECRET_KEY", "local-dev-change-this-secret")
COOKIE_SECURE = os.environ.get("PORTFOLIO_COOKIE_SECURE", "false").lower() in {"1", "true", "yes", "on"}
SESSION_COOKIE = "portfolio_session"
SESSION_SECONDS = int(os.environ.get("PORTFOLIO_SESSION_SECONDS", str(12 * 60 * 60)))
PRICE_REFRESH_SECONDS = int(os.environ.get("PORTFOLIO_PRICE_REFRESH_SECONDS", "60"))
PRICE_REFRESH_ENABLED = os.environ.get("PORTFOLIO_PRICE_REFRESH_ENABLED", "true").lower() not in {"0", "false", "no"}
PRICE_REFRESH_TIMEZONE_NAME = os.environ.get("PORTFOLIO_PRICE_REFRESH_TIMEZONE", "America/Edmonton")
PRICE_REFRESH_START = os.environ.get("PORTFOLIO_PRICE_REFRESH_START", "07:45")
PRICE_REFRESH_END = os.environ.get("PORTFOLIO_PRICE_REFRESH_END", "16:00")
PRICE_REFRESH_TIMEZONE = ZoneInfo(PRICE_REFRESH_TIMEZONE_NAME)

price_refresh_stop = threading.Event()
price_refresh_thread: threading.Thread | None = None
net_worth_stop = threading.Event()
net_worth_thread: threading.Thread | None = None

app = FastAPI(title="Local Portfolio Tracker", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        "http://localhost:5173",
        "http://localhost:5174",
    ],
    allow_origin_regex=r"http://(127\.0\.0\.1|localhost):517\d",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CashBalancePayload(BaseModel):
    currency: str = "CAD"
    amount: float = 0


class RentalCondoPayload(BaseModel):
    mls: str


class NetWorthPayload(BaseModel):
    name: str
    category: str
    value: float
    mortgage: float = 0
    valuation_date: str
    notes: str = ''


class AccountPayload(BaseModel):
    name: str
    owner: str = ""
    account_entity: str = "Personal"
    account_type: str = "Investment"
    base_currency: str = "CAD"
    notes: str = ""
    cash_balance: Optional[float] = None
    cash_currency: str = "CAD"
    cash_balances: Optional[list[CashBalancePayload]] = None


class ImportPathPayload(BaseModel):
    path: str
    account_name: str = ""
    cash_balance: Optional[float] = None
    cash_currency: str = "CAD"


class LoginPayload(BaseModel):
    username: str
    password: str


class UserPayload(BaseModel):
    access_scope: str = "household"
    username: str
    password: str
    is_admin: bool = False
    active: bool = True


class PrivateFundMarkPayload(BaseModel):
    mark_date: str
    beginning_balance: float = 0
    net_income: float = 0
    withdrawal: float = 0
    contribution: float = 0
    ending_balance: float = 0
    currency: str = "USD"
    notes: str = ""


class TransactionPayload(BaseModel):
    account_id: int
    transaction_date: str
    transaction_type: str
    symbol: str = ""
    market: str = ""
    description: str = ""
    currency: str = "CAD"
    quantity: Optional[float] = None
    price: Optional[float] = None
    dividend_per_share: Optional[float] = None
    gross_amount: float = 0
    fees: float = 0
    tax: float = 0
    net_amount: Optional[float] = None
    notes: str = ""


class AccountTradePayload(BaseModel):
    transaction_date: str
    shares: float
    price: float
    drip: bool = False
    holding_id: str = ""
    manual_holding_id: Optional[int] = None
    symbol: str = ""
    market: str = ""
    description: str = ""


class CashBalancesPayload(BaseModel):
    cash_balances: list[CashBalancePayload]


class CashCellPayload(BaseModel):
    account_id: int
    currency: str
    amount: float
    expected_amount: float


class AdminCashPayload(BaseModel):
    updates: list[CashCellPayload]


class HoldingOrderPayload(BaseModel):
    holding_order: list[str]


class FundamentalsWatchlistPayload(BaseModel):
    symbol: str
    market: str = "CDN"
    description: str = ""


class AccountHistoryValuePayload(BaseModel):
    account_id: int
    value: float


class BalanceSnapshotUpdatePayload(BaseModel):
    total_value: Optional[float] = None
    imported_value: Optional[float] = None
    book_value: Optional[float] = None
    gain_loss: Optional[float] = None
    gain_loss_pct: Optional[float] = None
    day_change: Optional[float] = None
    day_change_pct: Optional[float] = None
    account_values: Optional[list[AccountHistoryValuePayload]] = None


def _base64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _base64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _sign(value: str) -> str:
    digest = hmac.new(AUTH_SECRET_KEY.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).digest()
    return _base64url_encode(digest)


def create_session(username: str) -> str:
    payload = {
        "sub": username,
        "exp": int(time.time()) + SESSION_SECONDS,
    }
    body = _base64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    return f"{body}.{_sign(body)}"


def verify_session(token: str | None) -> Optional[str]:
    if not token or "." not in token:
        return None

    body, signature = token.rsplit(".", 1)
    if not hmac.compare_digest(signature, _sign(body)):
        return None

    try:
        payload = json.loads(_base64url_decode(body))
    except Exception:
        return None

    if payload.get("exp", 0) < int(time.time()):
        return None

    username = payload.get("sub")
    return username


def session_user(request: Request) -> dict:
    username = verify_session(request.cookies.get(SESSION_COOKIE))
    if not username:
        raise HTTPException(status_code=401, detail="Authentication required.")
    user = get_user_by_username(username)
    if not user or not user["active"]:
        raise HTTPException(status_code=401, detail="Authentication required.")
    if user["access_scope"] not in ("household", *family_books.OWNERS):
        raise HTTPException(status_code=403, detail="Invalid access scope.")
    return user


def book_scope(user: dict = Depends(session_user)):
    return None if user["access_scope"] == "household" else user["access_scope"]


def require_auth(user: dict = Depends(session_user)) -> str:
    # Household is the default for every existing private route, including admin routes.
    if user["access_scope"] != "household":
        raise HTTPException(status_code=403, detail="Household access required.")
    return user["username"]


def can_view_kids(user: dict) -> bool:
    return user["access_scope"] == "household" and (user["is_admin"] or user["username"] == "michelle")


def require_kids_access(user: dict = Depends(session_user)):
    if not can_view_kids(user):
        raise HTTPException(status_code=403, detail="Kids summary access required.")


def require_admin(username: str = Depends(require_auth)) -> str:
    user = get_user_by_username(username)
    if not user or not user["is_admin"]:
        raise HTTPException(status_code=403, detail="Admin access required.")
    return username


def parse_clock_time(value: str, default: str) -> clock_time:
    text = (value or default).strip()
    try:
        hour_text, minute_text = text.split(":", 1)
        return clock_time(int(hour_text), int(minute_text))
    except Exception:
        hour_text, minute_text = default.split(":", 1)
        return clock_time(int(hour_text), int(minute_text))


PRICE_REFRESH_START_TIME = parse_clock_time(PRICE_REFRESH_START, "07:45")
PRICE_REFRESH_END_TIME = parse_clock_time(PRICE_REFRESH_END, "16:00")


def is_price_refresh_window(now: datetime | None = None) -> bool:
    local_now = now.astimezone(PRICE_REFRESH_TIMEZONE) if now else datetime.now(PRICE_REFRESH_TIMEZONE)
    current = local_now.time()
    return PRICE_REFRESH_START_TIME <= current < PRICE_REFRESH_END_TIME


def price_refresh_schedule_status():
    return {
        "enabled": PRICE_REFRESH_ENABLED,
        "timezone": PRICE_REFRESH_TIMEZONE_NAME,
        "start": PRICE_REFRESH_START_TIME.strftime("%H:%M"),
        "end": PRICE_REFRESH_END_TIME.strftime("%H:%M"),
        "in_window": is_price_refresh_window(),
    }


def snapshot_market_date_for_now(now: datetime | None = None) -> str | None:
    local_now = now.astimezone(PRICE_REFRESH_TIMEZONE) if now else datetime.now(PRICE_REFRESH_TIMEZONE)
    current = local_now.time()
    if current >= PRICE_REFRESH_END_TIME:
        return local_now.date().isoformat()
    if current < PRICE_REFRESH_START_TIME:
        return (local_now.date() - timedelta(days=1)).isoformat()
    return None


def local_date_from_iso(value: str | None) -> str | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo("UTC"))
    return parsed.astimezone(PRICE_REFRESH_TIMEZONE).date().isoformat()


def maybe_save_end_of_day_snapshot():
    market_date = snapshot_market_date_for_now()
    if not market_date:
        return None

    status = latest_price_status()
    if local_date_from_iso(status.get("latest_fetched_at")) != market_date:
        return None

    result = None
    if not balance_snapshot_exists(market_date):
        result = save_balance_snapshot(market_date, source="auto")
    if income_snapshot_source(market_date) != "auto":
        save_income_snapshot(market_date, source="auto")
    return result


def price_refresh_loop():
    while not price_refresh_stop.is_set():
        try:
            today = datetime.now(PRICE_REFRESH_TIMEZONE).date().isoformat()
            if income_snapshot_source(today) is None:
                save_income_snapshot(today, source="baseline")
            if is_price_refresh_window():
                refresh_current_prices()
            else:
                maybe_save_end_of_day_snapshot()
        except Exception as exc:
            print(f"price refresh loop error: {exc}", flush=True)
        price_refresh_stop.wait(PRICE_REFRESH_SECONDS)


def net_worth_snapshot_loop():
    while not net_worth_stop.is_set():
        try:
            net_worth_history.maybe_capture_weekly()
        except Exception as exc:
            print(f"net worth snapshot error: {exc}", flush=True)
        try:
            family_books.run_daily(datetime.now(PRICE_REFRESH_TIMEZONE), PRICE_REFRESH_END_TIME)
        except Exception as exc:
            print(f"TFSA daily book error: {exc}", flush=True)
        net_worth_stop.wait(60)


@app.on_event("startup")
def start_background_workers():
    global price_refresh_thread, net_worth_thread
    ensure_auth_user(AUTH_USERNAME, AUTH_PASSWORD, is_admin=True)
    real_estate.clear_saved_listings()
    if net_worth_thread is None:
        net_worth_stop.clear()
        net_worth_thread = threading.Thread(target=net_worth_snapshot_loop, name='net-worth-snapshots', daemon=True)
        net_worth_thread.start()
    if not PRICE_REFRESH_ENABLED or price_refresh_thread:
        return
    price_refresh_stop.clear()
    price_refresh_thread = threading.Thread(target=price_refresh_loop, name="price-refresh", daemon=True)
    price_refresh_thread.start()


@app.on_event("shutdown")
def stop_background_workers():
    global net_worth_thread
    net_worth_stop.set()
    if net_worth_thread is not None:
        net_worth_thread.join(timeout=5)
        if not net_worth_thread.is_alive():
            net_worth_thread = None
    price_refresh_stop.set()


@app.get("/api/health")
def health():
    return {"ok": True}


def request_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    return request.client.host if request.client else ""


@app.post("/api/login")
def login(payload: LoginPayload, request: Request, response: Response):
    user = authenticate_user(payload.username, payload.password)
    audit_user = user or get_user_by_username(payload.username)
    record_login_event(
        payload.username,
        user_id=audit_user["id"] if audit_user else None,
        success=bool(user),
        ip_address=request_ip(request),
        user_agent=request.headers.get("user-agent", ""),
    )
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    response.set_cookie(
        SESSION_COOKIE,
        create_session(user["username"]),
        max_age=SESSION_SECONDS,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
    )
    return {"ok": True, "username": user["username"], "is_admin": user["is_admin"], "access_scope": user["access_scope"], "can_view_kids": can_view_kids(user)}


@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="lax", secure=COOKIE_SECURE)
    return {"ok": True}


@app.get("/api/me")
def me(user: dict = Depends(session_user)):
    return {"authenticated": True, "username": user["username"], "is_admin": user["is_admin"],
            "access_scope": user["access_scope"], "can_view_kids": can_view_kids(user)}


@app.get("/api/users")
def users(username: str = Depends(require_admin)):
    return {"users": list_users(), "login_events": list_login_events(100)}


@app.post("/api/users")
def add_user(payload: UserPayload, username: str = Depends(require_admin)):
    try:
        user = create_user(
            payload.username,
            payload.password,
            is_admin=payload.is_admin,
            access_scope=payload.access_scope,
            active=payload.active,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"user": user, "users": list_users(), "login_events": list_login_events(100)}


@app.get("/api/summary")
def summary(username: str = Depends(require_auth)):
    payload = get_summary()
    payload.setdefault("price_refresh", {})["schedule"] = price_refresh_schedule_status()
    return payload


@app.get("/api/accounts")
def accounts(username: str = Depends(require_auth)):
    return {"accounts": get_accounts()}


@app.get('/api/net-worth')
def net_worth_items(username: str = Depends(require_auth)):
    return {'items': net_worth.list_items()}


@app.get('/api/net-worth/report')
def net_worth_report(username: str = Depends(require_auth)):
    snapshot = get_summary()
    report = build_report(snapshot.get('accounts', []), net_worth.list_items())
    report_date = datetime.now(PRICE_REFRESH_TIMEZONE).strftime('%Y-%m-%d')
    return Response(content=report, media_type='application/pdf', headers={
        'Content-Disposition': f'attachment; filename="net-worth-{report_date}.pdf"',
        'Cache-Control': 'no-store',
    })


@app.post('/api/net-worth')
def add_net_worth_item(payload: NetWorthPayload, username: str = Depends(require_auth)):
    try:
        return {'item': net_worth.save_item(payload.model_dump())}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get('/api/net-worth/snapshots')
def net_worth_snapshots(username: str = Depends(require_auth)):
    return {'snapshots': net_worth_history.list_snapshots(),
            'schedule': 'Fridays at 5 p.m. America/Edmonton'}


@app.post('/api/net-worth/snapshots')
def save_net_worth_snapshot(username: str = Depends(require_auth)):
    return {'snapshot': net_worth_history.capture_snapshot()}


@app.get('/api/net-worth/changes')
def net_worth_changes(before: int, after: int, username: str = Depends(require_auth)):
    try:
        return net_worth_history.compare_snapshots(before, after)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get('/api/net-worth/changes/report')
def net_worth_change_report(before: int, after: int, username: str = Depends(require_auth)):
    comparison = net_worth_changes(before, after, username)
    snapshot = comparison['after']
    report = build_report(snapshot['accounts'], snapshot['items'], comparison=comparison)
    return Response(content=report, media_type='application/pdf', headers={
        'Content-Disposition': 'attachment; filename="net-worth-change.pdf"',
        'Cache-Control': 'no-store',
    })


@app.put('/api/net-worth/{item_id}')
def edit_net_worth_item(item_id: int, payload: NetWorthPayload, username: str = Depends(require_auth)):
    try:
        return {'item': net_worth.save_item(payload.model_dump(), item_id)}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete('/api/net-worth/{item_id}')
def remove_net_worth_item(item_id: int, username: str = Depends(require_auth)):
    try:
        net_worth.delete_item(item_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {'deleted': True}


@app.get("/api/transactions")
def transactions(account_id: Optional[int] = None, limit: int = 250, username: str = Depends(require_auth)):
    return list_transactions(account_id, limit)


@app.post("/api/transactions")
def add_transaction(payload: TransactionPayload, username: str = Depends(require_auth)):
    try:
        return save_transaction(
            payload.account_id,
            payload.transaction_date,
            payload.transaction_type,
            payload.symbol,
            payload.market,
            payload.description,
            payload.currency,
            payload.quantity,
            payload.price,
            payload.dividend_per_share,
            payload.gross_amount,
            payload.fees,
            payload.tax,
            payload.net_amount,
            payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/transactions/{transaction_id}")
def remove_transaction(transaction_id: int, username: str = Depends(require_auth)):
    try:
        return delete_transaction(transaction_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/accounts/{account_id}/trades")
def account_trade(account_id: int, payload: AccountTradePayload, username: str = Depends(require_auth)):
    try:
        return apply_account_trade(
            account_id,
            payload.transaction_date,
            payload.shares,
            payload.price,
            payload.drip,
            payload.holding_id,
            payload.manual_holding_id,
            payload.symbol,
            payload.market,
            payload.description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/income/weekly")
def weekly_income(username: str = Depends(require_auth)):
    today = datetime.now(PRICE_REFRESH_TIMEZONE).date().isoformat()
    return get_weekly_income_report(today)


@app.post("/api/income/snapshots/today")
def save_today_income(username: str = Depends(require_admin)):
    today = datetime.now(PRICE_REFRESH_TIMEZONE).date().isoformat()
    save_income_snapshot(today)
    return get_weekly_income_report(today)


@app.get("/api/admin/cash")
def admin_cash(username: str = Depends(require_admin)):
    return {"accounts": get_accounts()}


@app.patch("/api/admin/cash")
def edit_admin_cash(payload: AdminCashPayload, username: str = Depends(require_admin)):
    try:
        return update_admin_cash_cells([item.dict() for item in payload.updates])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/accounts/{account_id}")
def remove_account(account_id: int, username: str = Depends(require_admin)):
    try:
        return delete_account(account_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.patch("/api/accounts/{account_id}/cash")
def edit_account_cash(account_id: int, payload: CashBalancesPayload, username: str = Depends(require_auth)):
    try:
        return update_latest_cash_balances(
            account_id,
            [item.dict() for item in payload.cash_balances],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/accounts/{account_id}/holdings/order")
def edit_account_holding_order(account_id: int, payload: HoldingOrderPayload, username: str = Depends(require_auth)):
    try:
        return save_account_holding_order(account_id, payload.holding_order)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/accounts/{account_id}/private-fund-marks")
def private_fund_marks(account_id: int, username: str = Depends(require_auth)):
    try:
        return get_private_fund_marks(account_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/accounts/{account_id}/private-fund-marks")
def add_private_fund_mark(account_id: int, payload: PrivateFundMarkPayload, username: str = Depends(require_auth)):
    try:
        return save_private_fund_mark(
            account_id,
            payload.mark_date,
            payload.beginning_balance,
            payload.net_income,
            payload.withdrawal,
            payload.contribution,
            payload.ending_balance,
            payload.currency,
            payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/prices/status")
def price_status(username: str = Depends(require_auth)):
    return {
        **latest_price_status(),
        "schedule": price_refresh_schedule_status(),
    }


@app.post("/api/prices/refresh")
def refresh_prices(username: str = Depends(require_auth)):
    return refresh_current_prices()


@app.get("/api/stocks/{symbol}/income-estimate")
def dividend_income_estimate(symbol: str, market: str = "CDN", username: str = Depends(require_auth)):
    try:
        return get_dividend_income_estimate(symbol, market)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/stocks/{symbol}")
def stock_detail(symbol: str, market: str = "", refresh: bool = False, scope: Optional[str] = Depends(book_scope)):
    try:
        return get_stock_detail(symbol, market, refresh, market_only=scope is not None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/fundamentals")
def fundamentals(refresh: bool = False, scope: Optional[str] = Depends(book_scope)):
    return get_fundamentals(refresh, owner=scope)


@app.get("/api/buying/rates")
def buying_rates(user: dict = Depends(session_user)):
    return mortgage_rates.get_rates()


@app.post("/api/buying/listing")
def buying_listing(payload: RentalCondoPayload, response: Response, user: dict = Depends(session_user)):
    return listing_response(payload, response)


@app.post("/api/real-estate/condos")
def lookup_rental_condo(payload: RentalCondoPayload, response: Response, username: str = Depends(require_auth)):
    return listing_response(payload, response)


def listing_response(payload, response):
    response.headers["Cache-Control"] = "no-store"
    try:
        return {"listing": real_estate.fetch_listing(payload.mls)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except real_estate.ListingNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except real_estate.ListingUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/fundamentals/watchlist")
def add_fundamentals_watchlist_stock(payload: FundamentalsWatchlistPayload, scope: Optional[str] = Depends(book_scope)):
    try:
        if scope:
            return family_books.watch(scope, payload.symbol, payload.market, payload.description)
        return save_fundamentals_watchlist_stock(payload.symbol, payload.market, payload.description)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/fundamentals/watchlist/{symbol}")
def remove_fundamentals_watchlist_stock(symbol: str, market: str = "CDN", scope: Optional[str] = Depends(book_scope)):
    try:
        if scope:
            return family_books.watch(scope, symbol, market, remove=True)
        return delete_fundamentals_watchlist_stock(symbol, market)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/balance-snapshots")
def balance_snapshots(limit: int = 90, username: str = Depends(require_auth)):
    return get_balance_snapshots(limit)


@app.post("/api/balance-snapshots/{market_date}")
def save_snapshot_for_date(market_date: str, username: str = Depends(require_auth)):
    try:
        return save_balance_snapshot(market_date, source="manual")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/balance-snapshots/{market_date}")
def edit_snapshot_for_date(
    market_date: str,
    payload: BalanceSnapshotUpdatePayload,
    username: str = Depends(require_auth),
):
    try:
        return update_balance_snapshot_values(
            market_date,
            payload.dict(exclude_unset=True),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/accounts")
def create_or_update_account(payload: AccountPayload, username: str = Depends(require_auth)):
    try:
        result = save_account(
            payload.name,
            payload.owner,
            payload.account_type,
            payload.base_currency,
            payload.notes,
            payload.account_entity,
        )
        field_set = getattr(payload, "model_fields_set", getattr(payload, "__fields_set__", set()))
        if "cash_balances" in field_set and payload.cash_balances is not None:
            result["cash"] = update_latest_cash_balances(
                result["account"]["id"],
                [item.dict() for item in payload.cash_balances],
            )
        elif "cash_balance" in field_set and payload.cash_balance is not None:
            result["cash"] = update_latest_cash_balance(
                result["account"]["id"],
                payload.cash_balance,
                payload.cash_currency,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return result


@app.put("/api/accounts/{account_id}")
def edit_account(account_id: int, payload: AccountPayload, username: str = Depends(require_auth)):
    try:
        result = update_account(
            account_id,
            payload.name,
            payload.owner,
            payload.account_type,
            payload.base_currency,
            payload.notes,
            payload.account_entity,
        )
        field_set = getattr(payload, "model_fields_set", getattr(payload, "__fields_set__", set()))
        if "cash_balances" in field_set and payload.cash_balances is not None:
            result["cash"] = update_latest_cash_balances(
                account_id,
                [item.dict() for item in payload.cash_balances],
            )
        elif "cash_balance" in field_set:
            result["cash"] = update_latest_cash_balance(
                account_id,
                payload.cash_balance,
                payload.cash_currency,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return result


@app.get("/api/kids", dependencies=[Depends(require_kids_access)])
def kids_summary(response: Response):
    response.headers["Cache-Control"] = "no-store"
    with get_connection() as conn:
        conn.execute("BEGIN")
        return family_books.kids_summary(conn)


def family_owner(owner: str, scope: Optional[str] = Depends(book_scope)):
    if owner not in family_books.OWNERS:
        raise HTTPException(status_code=404, detail="Unknown portfolio.")
    if scope is not None and owner != scope:
        raise HTTPException(status_code=403, detail="This book is private.")
    return owner


@app.get("/api/family/{owner}")
def family_book(owner: str = Depends(family_owner), day: Optional[str] = None,
                user: dict = Depends(session_user)):
    with get_connection() as conn:
        if not day:
            return family_books.view(conn, owner)
        row = conn.execute("SELECT payload FROM family_daily_books WHERE owner=? AND day=?",
                           (owner, day)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="No book for this date.")
        return family_books.attach_names(conn, json.loads(row["payload"]))


class FamilyCash(BaseModel):
    cash: float


@app.patch("/api/family/{owner}/cash")
def update_family_cash(payload: FamilyCash, owner: str = Depends(family_owner),
                       user: dict = Depends(session_user)):
    cash = payload.cash
    if not 0 <= cash <= 1e10 or cash != round(cash, 2):
        raise HTTPException(status_code=400, detail="Enter a nonnegative CAD balance with up to two decimal places.")
    with get_connection() as conn:
        result = conn.execute("""UPDATE family_positions SET payload=json_set(payload, '$.cash', ?)
                                 WHERE owner=?""", (cash, owner))
        if not result.rowcount:
            raise HTTPException(status_code=404, detail="Save holdings before editing cash.")
        return family_books.view(conn, owner)


@app.post("/api/family/{owner}")
async def import_family_book(background: BackgroundTasks, owner: str = Depends(family_owner),
                             file: UploadFile = File(...), save: bool = False,
                             user: dict = Depends(session_user)):
    try:
        book = family_books.parse(await file.read())
        if not save:
            await asyncio.to_thread(family_books.resolve_names, book["positions"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    with get_connection() as conn:
        if save:
            conn.execute("BEGIN IMMEDIATE")
        family_books.attach_names(conn, book)
        family_books.preserve_missing_cash(conn, owner, book)
        if not save:
            return book
        family_books.save(conn, owner, book)
        result = family_books.view(conn, owner)
    background.add_task(family_books.refresh_book_data)
    return result


@app.post("/api/import")
async def import_upload(
    file: UploadFile = File(...),
    cash_balance: str = Form(""),
    cash_currency: str = Form("CAD"),
    username: str = Depends(require_auth),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="No CSV file was uploaded.")

    try:
        return import_content(
            content,
            file.filename or "holdings.csv",
            cash_balance=cash_balance,
            cash_currency=cash_currency,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/history/import")
async def import_history_upload(
    file: UploadFile = File(...),
    username: str = Depends(require_auth),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="No CSV file was uploaded.")

    try:
        return import_history_content(content, file.filename or "history.csv")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/import-path")
def import_local_path(payload: ImportPathPayload, username: str = Depends(require_auth)):
    path = Path(payload.path).expanduser()
    if not path.exists():
        raise HTTPException(status_code=400, detail="The requested file path does not exist.")

    try:
        return import_path(path, payload.account_name, payload.cash_balance, payload.cash_currency)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def serve_react_app(full_path: str):
        requested = FRONTEND_DIST / full_path
        if full_path and requested.exists() and requested.is_file():
            return FileResponse(requested)
        return FileResponse(FRONTEND_DIST / "index.html")
