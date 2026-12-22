"""
Localhost-only FastAPI server for the React advisory dashboard.

Strictly read-only against brokers (zero order-execution routes).
Run with:
    uvicorn backend.api:app --host 127.0.0.1 --port 8765 --reload
"""

from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.service import AdvisoryService

app = FastAPI(title="India Advisory Desk (Read-Only)", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:4173",
        "http://localhost:4173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)

service = AdvisoryService()


class WatchlistPayload(BaseModel):
    symbol: str
    exchange: str = "NSE"
    name: str = ""
    sector: str = "General"
    template: str = "NON_FINANCIAL"
    horizon: str = "swing"
    conviction: str = "medium"
    notes: str = ""


class CsvImportPayload(BaseModel):
    csv_text: str


@app.get("/api/health")
def health():
    return service.get_health()


@app.get("/api/dashboard")
def dashboard():
    return service.get_dashboard()


@app.get("/api/advice")
def advice_list():
    return {"cards": service.get_advice_list()}


@app.get("/api/advice/{symbol}")
def advice_detail(symbol: str):
    card = service.get_advice_detail(symbol)
    if not card:
        raise HTTPException(status_code=404, detail=f"{symbol.upper()} is not in your watchlist.")
    return card


@app.get("/api/portfolio")
def portfolio():
    return service.get_portfolio()


@app.post("/api/portfolio/import-csv")
def import_csv(payload: CsvImportPayload):
    try:
        return service.import_portfolio_csv(payload.csv_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/watchlist")
def get_watchlist():
    return {"watchlist": service.get_watchlist()}


@app.post("/api/watchlist")
def add_watchlist(payload: WatchlistPayload):
    try:
        return {"watchlist": service.add_watchlist_item(payload.model_dump())}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/watchlist/{symbol}")
def delete_watchlist(symbol: str):
    return {"watchlist": service.remove_watchlist_item(symbol)}


@app.get("/api/news")
def get_news(scope: Optional[str] = Query(None), symbol: Optional[str] = Query(None)):
    return {"news": service.get_news(scope=scope, symbol=symbol)}


@app.get("/api/journal")
def get_journal(limit: int = Query(50, ge=1, le=200), symbol: Optional[str] = Query(None)):
    return {"entries": service.get_journal(limit=limit, symbol=symbol)}


@app.post("/api/journal/snapshot")
def snapshot_journal():
    ids = service.snapshot_journal()
    return {"saved_count": len(ids), "ids": ids}


@app.get("/api/brokers")
def brokers():
    return service.get_broker_status()


@app.get("/api/nse")
def nse_feed():
    return service.get_nse_feed()
