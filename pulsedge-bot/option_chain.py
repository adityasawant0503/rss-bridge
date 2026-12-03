"""Fetch the live inputs for the PulsEdge options desk.

Writes pulsedge/data/trade/live/:
  chain_NIFTY.json   option chain: every strike of the nearest expiries with OI, change in OI,
                     volume, IV, last price, bid/ask (NSE, or Dhan when DHAN_* secrets are set)
  daily.json         Nifty and India VIX daily OHLC for the last 2 years (Yahoo Finance)
  intraday.json      Nifty 5-minute bars for the last 30 sessions, with Nifty ETF volume
                     (index bars carry no volume) for the volume profile

Runs in GitHub Actions (NSE and Yahoo answer there). Each source is optional: a failed one is
reported in status.json and the desk falls back to what it has.

  python pulsedge-bot/option_chain.py [--out DIR] [--symbols NIFTY,BANKNIFTY] [--expiries 3]
"""
import argparse
import datetime as dt
import gzip
import http.cookiejar
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "pulsedge", "data", "trade", "live")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
DHAN_IDS = {"NIFTY": 13, "BANKNIFTY": 25, "FINNIFTY": 27}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


class Http:
    def __init__(self, headers=None):
        self.jar = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.headers = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9", "Accept-Encoding": "gzip", **(headers or {})}

    def get(self, url, headers=None, data=None, timeout=15):
        req = urllib.request.Request(url, data=data, headers={**self.headers, **(headers or {})})
        with self.op.open(req, timeout=timeout) as r:
            raw = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            return raw.decode("utf-8", "replace")

    def json(self, url, **kw):
        return json.loads(self.get(url, **kw))


def num(x, d=0.0):
    try:
        return float(x) if x not in (None, "", "-") else d
    except (TypeError, ValueError):
        return d


def leg(o):
    """One side of a strike, NSE or Dhan field names -> compact dict."""
    if not o:
        return None
    return {
        "oi": num(o.get("openInterest", o.get("oi"))),
        "chOi": num(o.get("changeinOpenInterest", num(o.get("oi")) - num(o.get("previous_oi"), num(o.get("oi"))))),
        "vol": num(o.get("totalTradedVolume", o.get("volume"))),
        "iv": num(o.get("impliedVolatility", o.get("implied_volatility"))),
        "ltp": num(o.get("lastPrice", o.get("last_price"))),
        "bid": num(o.get("bidprice", o.get("buyPrice1", o.get("top_bid_price")))),
        "ask": num(o.get("askPrice", o.get("sellPrice1", o.get("top_ask_price")))),
    }


# ---------------------------------------------------------------- NSE
def nse_session():
    h = Http({"Accept": "application/json, text/plain, */*", "Referer": "https://www.nseindia.com/option-chain"})
    for url in ("https://www.nseindia.com/", "https://www.nseindia.com/option-chain"):
        try:
            h.get(url, headers={"Accept": "text/html"})
        except Exception as e:  # noqa: BLE001
            log("nse warm-up", url, e)
        time.sleep(1)
    return h


def nse_expiry(s):
    return dt.datetime.strptime(s, "%d-%b-%Y").date().isoformat()


def nse_chain(symbol, n_exp):
    h = nse_session()
    rows, spot, stamp, expiries = [], None, None, []
    # current API (2025-): contract info for the expiry list, then one call per expiry
    try:
        info = h.json(f"https://www.nseindia.com/api/option-chain-contract-info?symbol={symbol}")
        expiries = info.get("expiryDates", [])[:n_exp]
        for e in expiries:
            time.sleep(1)
            d = h.json(f"https://www.nseindia.com/api/option-chain-v3?type=Indices&symbol={symbol}&expiry={e}")
            rec = d.get("records", {})
            spot = spot or num(rec.get("underlyingValue"))
            stamp = stamp or rec.get("timestamp")
            for r in rec.get("data", []):
                rows.append({"k": num(r.get("strikePrice")), "e": nse_expiry(r.get("expiryDates", r.get("expiryDate", e))),
                             "ce": leg(r.get("CE")), "pe": leg(r.get("PE"))})
    except Exception as e:  # noqa: BLE001
        log("nse v3 failed:", e)
    if not rows:  # older endpoint, all expiries in one call
        d = h.json(f"https://www.nseindia.com/api/option-chain-indices?symbol={symbol}")
        rec = d.get("records", {})
        spot, stamp = num(rec.get("underlyingValue")), rec.get("timestamp")
        expiries = rec.get("expiryDates", [])[:n_exp]
        for r in rec.get("data", []):
            if r.get("expiryDate") in expiries:
                rows.append({"k": num(r.get("strikePrice")), "e": nse_expiry(r["expiryDate"]), "ce": leg(r.get("CE")), "pe": leg(r.get("PE"))})
    if not rows:
        raise RuntimeError("NSE returned no option rows")
    when = dt.datetime.strptime(stamp, "%d-%b-%Y %H:%M:%S").replace(tzinfo=IST).isoformat() if stamp else None
    return {"symbol": symbol, "source": "NSE", "time": when, "spot": spot,
            "expiries": [nse_expiry(e) for e in expiries], "rows": rows}


# ---------------------------------------------------------------- Dhan (needs the Data API plan)
def dhan_chain(symbol, n_exp):
    cid, tok = os.environ.get("DHAN_CLIENT_ID"), os.environ.get("DHAN_ACCESS_TOKEN")
    if not (cid and tok):
        raise RuntimeError("DHAN_CLIENT_ID / DHAN_ACCESS_TOKEN not set")
    h = Http({"access-token": tok, "client-id": cid, "Content-Type": "application/json", "Accept": "application/json"})
    body = {"UnderlyingScrip": DHAN_IDS[symbol], "UnderlyingSeg": "IDX_I"}
    exps = h.json("https://api.dhan.co/v2/optionchain/expirylist", data=json.dumps(body).encode())["data"][:n_exp]
    rows, spot = [], None
    for e in exps:
        time.sleep(3.2)  # Dhan allows one option-chain call every 3 seconds
        d = h.json("https://api.dhan.co/v2/optionchain", data=json.dumps({**body, "Expiry": e}).encode())["data"]
        spot = spot or num(d.get("last_price"))
        for k, v in d.get("oc", {}).items():
            rows.append({"k": num(k), "e": e, "ce": leg(v.get("ce")), "pe": leg(v.get("pe"))})
    return {"symbol": symbol, "source": "Dhan", "time": dt.datetime.now(IST).isoformat(timespec="seconds"),
            "spot": spot, "expiries": exps, "rows": rows}


# ---------------------------------------------------------------- Yahoo
def yahoo(sym, rng, interval):
    h = Http()
    url = f"https://query2.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?range={rng}&interval={interval}"
    try:
        d = h.json(url)
    except Exception:  # noqa: BLE001
        d = h.json(url.replace("query2", "query1"))
    r = d["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    out = {"t": [], "o": [], "h": [], "l": [], "c": [], "v": []}
    for i, t in enumerate(r.get("timestamp") or []):
        if q["close"][i] is None:
            continue
        out["t"].append(t)
        for k, f in (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close")):
            out[k].append(round(q[f][i], 2))
        out["v"].append(int(q["volume"][i] or 0))
    return out


def daily_block():
    n, v = yahoo("^NSEI", "2y", "1d"), yahoo("^INDIAVIX", "2y", "1d")
    day = lambda ts: [int(dt.datetime.fromtimestamp(x, IST).strftime("%Y%m%d")) for x in ts]  # noqa: E731
    return {"NIFTY": {"d": day(n["t"]), "o": n["o"], "h": n["h"], "l": n["l"], "c": n["c"]},
            "INDIAVIX": {"d": day(v["t"]), "o": v["o"], "h": v["h"], "l": v["l"], "c": v["c"]}}


def intraday_block():
    n = yahoo("^NSEI", "1mo", "5m")
    out = {"t": n["t"], "o": n["o"], "h": n["h"], "l": n["l"], "c": n["c"], "v": n["v"], "volSource": None}
    if sum(n["v"]) == 0:  # index bars have no volume: borrow the Nifty ETF's, matched by timestamp
        try:
            etf = yahoo("NIFTYBEES.NS", "1mo", "5m")
            m = dict(zip(etf["t"], etf["v"]))
            out["v"] = [m.get(t, 0) for t in n["t"]]
            out["volSource"] = "NIFTYBEES.NS"
        except Exception as e:  # noqa: BLE001
            log("etf volume failed:", e)
    else:
        out["volSource"] = "^NSEI"
    return out


def write(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, separators=(",", ":"))
    return os.path.getsize(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--symbols", default="NIFTY")
    ap.add_argument("--expiries", type=int, default=3)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    status = {"run": dt.datetime.now(IST).isoformat(timespec="seconds"), "ok": {}, "errors": {}}

    for sym in a.symbols.split(","):
        chain = None
        for name, fn in (("dhan", dhan_chain), ("nse", nse_chain)):
            try:
                chain = fn(sym, a.expiries)
                break
            except Exception as e:  # noqa: BLE001
                status["errors"][f"{name}:{sym}"] = str(e)[:200]
                log(name, sym, "failed:", e)
        if chain:
            status["ok"][f"chain:{sym}"] = f"{chain['source']} {len(chain['rows'])} rows, spot {chain['spot']}, {chain['time']}"
            write(os.path.join(a.out, f"chain_{sym}.json"), chain)

    for name, fn in (("daily", daily_block), ("intraday", intraday_block)):
        try:
            d = fn()
            status["ok"][name] = f"{write(os.path.join(a.out, name + '.json'), d)} bytes"
        except Exception as e:  # noqa: BLE001
            status["errors"][name] = str(e)[:200]
            log(name, "failed:", e)

    write(os.path.join(a.out, "status.json"), status)
    print(json.dumps(status, indent=1))


if __name__ == "__main__":
    main()
