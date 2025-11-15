
from fastapi import FastAPI
from fastapi.responses import JSONResponse, HTMLResponse
import yfinance as yf

app = FastAPI(
    title="SMC Super Flow Dashboard",
    description="Sectors + Crypto + Gold + Indices with Buy/Sell bias, probability, and basic levels.",
    version="4.0.0",
)

SECTORS = [
    {"symbol": "XLK", "name": "Technology", "group": "Growth"},
    {"symbol": "XLF", "name": "Financials", "group": "Banks"},
    {"symbol": "XLE", "name": "Energy", "group": "Oil"},
    {"symbol": "XLY", "name": "Consumer Discretionary", "group": "Retail"},
    {"symbol": "XLP", "name": "Consumer Staples", "group": "Defensive"},
    {"symbol": "XLV", "name": "Healthcare", "group": "Defensive"},
]

CRYPTO = [
    {"symbol": "BTC-USD", "name": "Bitcoin"},
    {"symbol": "ETH-USD", "name": "Ethereum"},
    {"symbol": "SOL-USD", "name": "Solana"},
]

EXTRA_ASSETS = [
    {"symbol": "XAUUSD=X", "name": "Gold"},
    {"symbol": "^NDX", "name": "Nasdaq 100"},
    {"symbol": "^GSPC", "name": "S&P 500"},
    {"symbol": "DX-Y.NYB", "name": "US Dollar Index"},
    {"symbol": "^TNX", "name": "US 10Y Yield"},
]

BENCH = "SPY"


def get_ohlcv(symbol: str, days: int = 40):
    data = yf.download(symbol, period=f"{days}d", interval="1d", progress=False)
    if data.empty:
        return [], [], [], []
    closes = data["Close"].dropna().tolist()
    vols = data["Volume"].dropna().tolist()
    highs = data["High"].dropna().tolist()
    lows = data["Low"].dropna().tolist()
    return closes, vols, highs, lows


def calc_flow(closes, bench_closes, vols):
    if len(closes) < 15 or len(bench_closes) < 15:
        return None

    ret_5d = closes[-1] / closes[-6] - 1
    ret_1d = closes[-1] / closes[-2] - 1
    bench_5d = bench_closes[-1] / bench_closes[-6] - 1
    bench_1d = bench_closes[-1] / bench_closes[-2] - 1

    rs_5d = ret_5d - bench_5d
    rs_1d = ret_1d - bench_1d
    vol_ratio = vols[-1] / (sum(vols[-11:-1]) / 10)

    dump = closes[-1] < closes[-2] and rs_5d < 0 and vol_ratio > 1.3
    acc = closes[-1] > closes[-2] and rs_5d > 0 and vol_ratio > 1.0

    bias = "Neutral"
    prob = 50
    if dump:
        bias = "Sell"
        prob = max(55, min(95, int((-rs_5d * 100) * vol_ratio)))
    elif acc:
        bias = "Buy"
        prob = max(55, min(95, int((rs_5d * 100) * vol_ratio)))

    prob = max(0, min(prob, 95))

    return {
        "bias": bias,
        "probability": prob,
        "rel_strength_5d": round(rs_5d * 100, 2),
        "rel_strength_1d": round(rs_1d * 100, 2),
        "vol_ratio": round(vol_ratio, 2),
    }


def basic_levels(closes, bias: str):
    if len(closes) < 3:
        return None
    price = closes[-1]

    if bias == "Buy":
        entry = price * 0.995
        sl = price * 0.985
        tp1 = price * 1.01
        tp2 = price * 1.02
    elif bias == "Sell":
        entry = price * 1.005
        sl = price * 1.015
        tp1 = price * 0.99
        tp2 = price * 0.98
    else:
        return None

    rr_min = None
    if sl != price:
        rr_min = round(abs(tp1 - price) / abs(sl - price), 2)

    return {
        "current_price": round(price, 4),
        "entry": round(entry, 4),
        "sl": round(sl, 4),
        "tp1": round(tp1, 4),
        "tp2": round(tp2, 4),
        "rr_min": rr_min,
    }


@app.get("/")
def root():
    return {
        "msg": "SMC Super Flow API v4",
        "endpoints": ["/all", "/dashboard"],
    }


@app.get("/all")
def all_data():
    bench_closes, bench_vols, bench_highs, bench_lows = get_ohlcv(BENCH)
    if len(bench_closes) < 15:
        return JSONResponse({"error": "not_enough_benchmark_data"})

    out = {"sectors": [], "crypto": [], "assets": []}

    for s in SECTORS:
        closes, vols, highs, lows = get_ohlcv(s["symbol"])
        if len(closes) < 15:
            continue
        flow = calc_flow(closes, bench_closes, vols)
        if flow is None:
            continue
        levels = basic_levels(closes, flow["bias"])
        out["sectors"].append({
            "symbol": s["symbol"],
            "name": s["name"],
            "group": s["group"],
            **flow,
            "levels": levels,
        })

    for c in CRYPTO:
        closes, vols, highs, lows = get_ohlcv(c["symbol"])
        if len(closes) < 15:
            continue
        flow = calc_flow(closes, bench_closes, vols)
        if flow is None:
            continue
        levels = basic_levels(closes, flow["bias"])
        out["crypto"].append({
            "symbol": c["symbol"],
            "name": c["name"],
            **flow,
            "levels": levels,
        })

    for a in EXTRA_ASSETS:
        closes, vols, highs, lows = get_ohlcv(a["symbol"])
        if len(closes) < 15:
            continue
        flow = calc_flow(closes, bench_closes, vols)
        if flow is None:
            continue
        levels = basic_levels(closes, flow["bias"])
        out["assets"].append({
            "symbol": a["symbol"],
            "name": a["name"],
            **flow,
            "levels": levels,
        })

    return JSONResponse(out)


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    with open("dashboard.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())
