import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import json
import math
import random
import time
import urllib.request
import urllib.error
from datetime import datetime

# -- CONFIG --------------------------------------------------------------------
SYMBOL           = "GC=F"        # Gold Futures (Yahoo Finance ticker)
HISTORY_DAYS     = 90            # days of history to fetch for indicators
REFRESH_INTERVAL = 30            # seconds between live updates
FEATURE_COLS     = [
    "rsi14", "macd", "macd_signal", "macd_hist",
    "price_to_sma20", "price_to_sma50", "stoch14", "atr14"
]

# -- YAHOO FINANCE FETCHER -----------------------------------------------------

def fetch_yahoo(symbol: str, period: str = "3mo", interval: str = "1d") -> list[dict]:
    """Fetch OHLCV data from Yahoo Finance v8 API (no key required)."""
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        f"?range={period}&interval={interval}&includePrePost=false"
    )
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }
    req  = urllib.request.Request(url, headers=headers)
    resp = urllib.request.urlopen(req, timeout=15)
    raw  = json.loads(resp.read().decode())

    result    = raw["chart"]["result"][0]
    meta      = result["meta"]
    timestamps = result["timestamp"]
    quotes    = result["indicators"]["quote"][0]

    data = []
    for i, ts in enumerate(timestamps):
        o = quotes["open"][i]
        h = quotes["high"][i]
        l = quotes["low"][i]
        c = quotes["close"][i]
        v = quotes["volume"][i]
        if None in (o, h, l, c):
            continue
        data.append({
            "date":   datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d"),
            "open":   round(o, 2),
            "high":   round(h, 2),
            "low":    round(l, 2),
            "close":  round(c, 2),
            "volume": int(v or 0),
        })

    # append live intraday quote as latest candle
    live_price = meta.get("regularMarketPrice") or meta.get("previousClose")
    if live_price and data:
        today = datetime.utcnow().strftime("%Y-%m-%d")
        if data[-1]["date"] != today:
            prev_close = data[-1]["close"]
            data.append({
                "date":   today,
                "open":   prev_close,
                "high":   max(prev_close, live_price),
                "low":    min(prev_close, live_price),
                "close":  round(live_price, 2),
                "volume": 0,
                "live":   True,
            })
        else:
            data[-1]["close"] = round(live_price, 2)
            data[-1]["live"]  = True

    return data, meta


def fetch_live_price(symbol: str) -> float | None:
    """Quick fetch of just the current market price."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=1m"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        req  = urllib.request.Request(url, headers=headers)
        resp = urllib.request.urlopen(req, timeout=10)
        raw  = json.loads(resp.read().decode())
        return raw["chart"]["result"][0]["meta"]["regularMarketPrice"]
    except Exception:
        return None


# -- TECHNICAL INDICATORS ------------------------------------------------------

class Indicators:
    @staticmethod
    def sma(closes, period):
        result = [None] * len(closes)
        for i in range(period - 1, len(closes)):
            result[i] = sum(closes[i - period + 1: i + 1]) / period
        return result

    @staticmethod
    def ema(closes, period):
        result = [None] * len(closes)
        k = 2 / (period + 1)
        for i, c in enumerate(closes):
            if i == 0:
                result[i] = c
            else:
                prev = result[i - 1] if result[i - 1] is not None else c
                result[i] = c * k + prev * (1 - k)
        for i in range(period - 1):
            result[i] = None
        return result

    @staticmethod
    def rsi(closes, period=14):
        result = [None] * len(closes)
        gains, losses = [], []
        for i in range(1, len(closes)):
            d = closes[i] - closes[i - 1]
            gains.append(max(d, 0))
            losses.append(abs(min(d, 0)))
        for i in range(period - 1, len(gains)):
            ag = sum(gains[i - period + 1: i + 1]) / period
            al = sum(losses[i - period + 1: i + 1]) / period
            result[i + 1] = round(100 - (100 / (1 + ag / al)), 2) if al else 100.0
        return result

    @staticmethod
    def macd(closes, fast=12, slow=26, signal=9):
        ef = Indicators.ema(closes, fast)
        es = Indicators.ema(closes, slow)
        ml = [(f - s) if (f and s) else None for f, s in zip(ef, es)]
        vm = [v if v is not None else 0 for v in ml]
        sl = Indicators.ema(vm, signal)
        hi = [(m - s) if (m is not None and s is not None) else None
              for m, s in zip(ml, sl)]
        return ml, sl, hi

    @staticmethod
    def bollinger(closes, period=20, k=2.0):
        mid = Indicators.sma(closes, period)
        up  = [None] * len(closes)
        lo  = [None] * len(closes)
        for i in range(period - 1, len(closes)):
            w   = closes[i - period + 1: i + 1]
            m   = mid[i]
            std = math.sqrt(sum((x - m) ** 2 for x in w) / period)
            up[i] = round(m + k * std, 2)
            lo[i] = round(m - k * std, 2)
        return up, mid, lo

    @staticmethod
    def atr(highs, lows, closes, period=14):
        tr = []
        for i in range(len(closes)):
            if i == 0:
                tr.append(highs[i] - lows[i])
            else:
                tr.append(max(highs[i] - lows[i],
                              abs(highs[i] - closes[i - 1]),
                              abs(lows[i]  - closes[i - 1])))
        result = [None] * len(closes)
        for i in range(period - 1, len(closes)):
            result[i] = round(sum(tr[i - period + 1: i + 1]) / period, 4)
        return result

    @staticmethod
    def stochastic(highs, lows, closes, period=14):
        result = [None] * len(closes)
        for i in range(period - 1, len(closes)):
            h = max(highs[i - period + 1: i + 1])
            l = min(lows[i - period + 1: i + 1])
            result[i] = round(((closes[i] - l) / (h - l)) * 100, 2) if h != l else 50.0
        return result


# -- FEATURE BUILDER -----------------------------------------------------------

def build_features(data: list[dict]) -> list[dict]:
    closes  = [d["close"]  for d in data]
    highs   = [d["high"]   for d in data]
    lows    = [d["low"]    for d in data]

    sma20       = Indicators.sma(closes, 20)
    sma50       = Indicators.sma(closes, 50)
    rsi14       = Indicators.rsi(closes, 14)
    ml, sl, hi  = Indicators.macd(closes)
    bb_u, bb_m, bb_l = Indicators.bollinger(closes)
    atr14       = Indicators.atr(highs, lows, closes, 14)
    stoch14     = Indicators.stochastic(highs, lows, closes, 14)

    enriched = []
    for i, d in enumerate(data):
        row = dict(d)
        row["sma20"]         = sma20[i]
        row["sma50"]         = sma50[i]
        row["rsi14"]         = rsi14[i]
        row["macd"]          = ml[i]
        row["macd_signal"]   = sl[i]
        row["macd_hist"]     = hi[i]
        row["bb_upper"]      = bb_u[i]
        row["bb_mid"]        = bb_m[i]
        row["bb_lower"]      = bb_l[i]
        row["atr14"]         = atr14[i]
        row["stoch14"]       = stoch14[i]
        row["price_to_sma20"] = round(d["close"] / sma20[i], 4) if sma20[i] else None
        row["price_to_sma50"] = round(d["close"] / sma50[i], 4) if sma50[i] else None
        enriched.append(row)
    return enriched


# -- RULE-BASED SIGNAL ---------------------------------------------------------

def rule_signal(row: dict) -> str:
    score = 0
    close = row["close"]
    if row["rsi14"] is not None:
        score += 2 if row["rsi14"] < 30 else (-2 if row["rsi14"] > 70 else 0)
    if row["macd"] is not None and row["macd_signal"] is not None:
        score += 1 if row["macd"] > row["macd_signal"] else -1
    if row["macd_hist"] is not None:
        score += 1 if row["macd_hist"] > 0 else -1
    if row["bb_lower"] and row["bb_upper"]:
        if close < row["bb_lower"]:  score += 2
        elif close > row["bb_upper"]: score -= 2
    if row["sma20"]: score += 1 if close > row["sma20"] else -1
    if row["sma50"]: score += 1 if close > row["sma50"] else -1
    if row["stoch14"] is not None:
        score += 1 if row["stoch14"] < 20 else (-1 if row["stoch14"] > 80 else 0)
    return "BUY" if score >= 3 else ("SELL" if score <= -3 else "HOLD")


# -- RANDOM FOREST (scratch) ---------------------------------------------------

class DTree:
    def __init__(self, max_depth=5, min_samples=4):
        self.max_depth = max_depth; self.min_samples = min_samples; self.tree = None

    def _gini(self, y):
        n = len(y)
        if not n: return 0
        c = {}
        for l in y: c[l] = c.get(l, 0) + 1
        return 1 - sum((v / n) ** 2 for v in c.values())

    def _best_split(self, X, y, feats):
        bg, bf, bt = -1, None, None
        base = self._gini(y); n = len(y)
        for f in feats:
            vals = sorted(set(x[f] for x in X))
            for i in range(len(vals) - 1):
                t  = (vals[i] + vals[i+1]) / 2
                ly = [y[j] for j in range(n) if X[j][f] <= t]
                ry = [y[j] for j in range(n) if X[j][f] >  t]
                if not ly or not ry: continue
                g = base - (len(ly)/n*self._gini(ly) + len(ry)/n*self._gini(ry))
                if g > bg: bg, bf, bt = g, f, t
        return bf, bt

    def _maj(self, y):
        c = {}
        for l in y: c[l] = c.get(l, 0) + 1
        return max(c, key=c.get)

    def _build(self, X, y, d, feats):
        if d >= self.max_depth or len(y) < self.min_samples or len(set(y)) == 1:
            return {"leaf": True, "label": self._maj(y)}
        f, t = self._best_split(X, y, feats)
        if f is None: return {"leaf": True, "label": self._maj(y)}
        ml = [X[j][f] <= t for j in range(len(X))]
        return {"leaf": False, "f": f, "t": t,
                "left":  self._build([X[j] for j in range(len(X)) if ml[j]],
                                     [y[j] for j in range(len(y)) if ml[j]], d+1, feats),
                "right": self._build([X[j] for j in range(len(X)) if not ml[j]],
                                     [y[j] for j in range(len(y)) if not ml[j]], d+1, feats)}

    def fit(self, X, y, feats): self.tree = self._build(X, y, 0, feats)

    def _pred1(self, x, n):
        if n["leaf"]: return n["label"]
        return self._pred1(x, n["left"] if x[n["f"]] <= n["t"] else n["right"])

    def predict(self, X): return [self._pred1(x, self.tree) for x in X]


class RandomForest:
    def __init__(self, n=30, depth=5, mf=4):
        self.n = n; self.depth = depth; self.mf = mf; self.trees = []

    def fit(self, X, y, feats):
        self.trees = []; random.seed(99)
        sz = len(X)
        for _ in range(self.n):
            idx = [random.randint(0, sz-1) for _ in range(sz)]
            fs  = random.sample(feats, min(self.mf, len(feats)))
            t   = DTree(self.depth)
            t.fit([X[i] for i in idx], [y[i] for i in idx], fs)
            self.trees.append(t)

    def predict(self, X):
        ap = [t.predict(X) for t in self.trees]
        res = []
        for i in range(len(X)):
            votes = [ap[t][i] for t in range(self.n)]
            c = {}
            for v in votes: c[v] = c.get(v, 0) + 1
            res.append(max(c, key=c.get))
        return res

    def predict_proba(self, X):
        ap = [t.predict(X) for t in self.trees]
        labs = ["BUY", "HOLD", "SELL"]
        res = []
        for i in range(len(X)):
            votes = [ap[t][i] for t in range(self.n)]
            res.append({l: votes.count(l)/self.n for l in labs})
        return res


# -- MAIN REAL-TIME LOOP -------------------------------------------------------

ICONS = {"BUY": "[BUY] ", "SELL": "[SELL]", "HOLD": "[HOLD]"}
COLORS = {"BUY": "\033[92m", "SELL": "\033[91m", "HOLD": "\033[93m"}
RESET  = "\033[0m"
BOLD   = "\033[1m"
DIM    = "\033[2m"

def clear(): print("\033[2J\033[H", end="")

def color_signal(sig):
    return f"{COLORS[sig]}{BOLD}{ICONS[sig]}{RESET}"

def pct_bar(p, width=20, char="#"):
    filled = int(p * width)
    return char * filled + "-" * (width - filled)

def run_analysis():
    """Fetch, compute, train, predict -- returns result dict."""
    data, meta = fetch_yahoo(SYMBOL, period="3mo", interval="1d")
    enriched   = build_features(data)

    # build ML dataset
    X_all, y_all = [], []
    for row in enriched:
        if any(row.get(f) is None for f in FEATURE_COLS): continue
        X_all.append({f: row[f] for f in FEATURE_COLS})
        y_all.append(rule_signal(row))

    model = RandomForest(n=25, depth=5, mf=4)
    split = int(len(X_all) * 0.8)
    model.fit(X_all[:split], y_all[:split], FEATURE_COLS)

    # predict on ALL available rows
    preds  = model.predict(X_all)
    probas = model.predict_proba(X_all)

    # last row = latest signal
    last_row   = enriched[-1]
    last_feat  = X_all[-1]
    last_ml    = preds[-1]
    last_prob  = probas[-1]
    last_rule  = rule_signal(last_row)

    # recent history for table (last 10)
    valid_rows = [r for r in enriched if all(r.get(f) is not None for f in FEATURE_COLS)]
    recent10   = valid_rows[-10:]
    recent_preds  = model.predict([{f: r[f] for f in FEATURE_COLS} for r in recent10])
    recent_probas = model.predict_proba([{f: r[f] for f in FEATURE_COLS} for r in recent10])

    return {
        "meta":          meta,
        "last_row":      last_row,
        "last_ml":       last_ml,
        "last_prob":     last_prob,
        "last_rule":     last_rule,
        "recent10":      recent10,
        "recent_preds":  recent_preds,
        "recent_probas": recent_probas,
        "fetched_at":    datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
    }


def display(r: dict, tick: int):
    clear()
    lr    = r["last_row"]
    meta  = r["meta"]
    lml   = r["last_ml"]
    lrule = r["last_rule"]
    lprob = r["last_prob"]
    now   = r["fetched_at"]

    # -- HEADER --
    print(f"{BOLD}{'='*68}{RESET}")
    print(f"{BOLD}  *** GOLD AI/ML REAL-TIME TRADING SIGNAL  .  Tick #{tick}{RESET}")
    print(f"{DIM}  Ticker: {SYMBOL}  .  Refreshes every {REFRESH_INTERVAL}s  .  {now}{RESET}")
    print(f"{BOLD}{'='*68}{RESET}\n")

    # -- LIVE PRICE CARD --
    close   = lr["close"]
    prev    = meta.get("previousClose", close)
    chg     = close - prev
    chg_pct = (chg / prev * 100) if prev else 0
    arrow   = "^" if chg >= 0 else "v"
    clr     = "\033[92m" if chg >= 0 else "\033[91m"

    print(f"  GOLD (XAUUSD)  {BOLD}${close:,.2f}{RESET}  "
          f"{clr}{arrow} {abs(chg):.2f} ({abs(chg_pct):.2f}%){RESET}  "
          f"{'[LIVE]' if lr.get('live') else '[Close]'}")
    print(f"  Day High: ${lr['high']:,.2f}   Day Low: ${lr['low']:,.2f}   "
          f"Vol: {lr['volume']:,}")
    print()

    # -- SIGNALS --
    print(f"  {'-'*64}")
    print(f"  {'SIGNAL TYPE':<22} {'RESULT':<12} {'CONFIDENCE'}")
    print(f"  {'-'*64}")
    print(f"  {'Rule-Based (Indicators)':<22} {color_signal(lrule)}")
    print(f"  {'ML Model (RandomForest)':<22} {color_signal(lml)}   "
          f"B:{lprob['BUY']*100:.0f}% H:{lprob['HOLD']*100:.0f}% S:{lprob['SELL']*100:.0f}%")
    print(f"  {'-'*64}\n")

    # -- CONFIDENCE BARS --
    for sig, label in [("BUY", "[BUY ] "), ("HOLD", "[HOLD] "), ("SELL", "[SELL] ")]:
        p = lprob[sig]
        print(f"  {label}  {pct_bar(p, 28)}  {p*100:>4.0f}%")
    print()

    # -- INDICATORS --
    print(f"  {'-'*64}")
    print(f"  {BOLD}TECHNICAL INDICATORS{RESET}")
    print(f"  {'-'*64}")
    rsi = lr.get("rsi14")
    rsi_lbl = "Oversold" if rsi and rsi < 30 else ("Overbought" if rsi and rsi > 70 else "Neutral")
    print(f"  RSI-14        : {rsi:.1f}  [{rsi_lbl}]" if rsi else "  RSI-14        : N/A")
    mac = lr.get("macd"); macs = lr.get("macd_signal"); mach = lr.get("macd_hist")
    if mac and macs:
        cross = "Bullish cross ^" if mac > macs else "Bearish cross v"
        print(f"  MACD          : {mac:.3f}  Signal: {macs:.3f}  Hist: {mach:.3f}  [{cross}]")
    st = lr.get("stoch14")
    st_lbl = "Oversold" if st and st < 20 else ("Overbought" if st and st > 80 else "Neutral")
    print(f"  Stochastic-14 : {st:.1f}  [{st_lbl}]" if st else "  Stochastic-14 : N/A")
    bbu = lr.get("bb_upper"); bbl = lr.get("bb_lower")
    if bbu and bbl:
        bb_pos = "Above Upper" if close > bbu else ("Below Lower" if close < bbl else "Inside Bands")
        print(f"  Bollinger     : Upper {bbu:.2f}  Lower {bbl:.2f}  [{bb_pos}]")
    sma20 = lr.get("sma20"); sma50 = lr.get("sma50")
    if sma20: print(f"  SMA-20        : {sma20:.2f}  ({'^ Price above' if close > sma20 else 'v Price below'})")
    if sma50: print(f"  SMA-50        : {sma50:.2f}  ({'^ Price above' if close > sma50 else 'v Price below'})")
    atr = lr.get("atr14")
    if atr: print(f"  ATR-14        : {atr:.2f}  [Volatility: {'High' if atr > 20 else 'Normal'}]")
    print()

    # -- RECENT HISTORY TABLE --
    print(f"  {'-'*64}")
    print(f"  {BOLD}RECENT SIGNALS (last 10 sessions){RESET}")
    print(f"  {'-'*64}")
    print(f"  {'Date':<12} {'Close':>8}  {'RSI':>6}  {'Rule':>6}  {'ML':>5}  Prob%")
    print(f"  {'-'*64}")
    for i, row in enumerate(r["recent10"]):
        ml_s  = r["recent_preds"][i]
        prob  = r["recent_probas"][i]
        rule_s = rule_signal(row)
        clr_ml = COLORS.get(ml_s, "")
        rsi_v  = row.get("rsi14")
        tag    = " << LIVE" if row.get("live") else ""
        print(
            f"  {row['date']:<12} {row['close']:>8.2f}  "
            f"{(f'{rsi_v:.0f}') if rsi_v else 'N/A':>6}  "
            f"{rule_s:>6}  "
            f"{clr_ml}{ml_s:>5}{RESET}  "
            f"B:{prob['BUY']*100:.0f}% S:{prob['SELL']*100:.0f}%{tag}"
        )
    print(f"\n  {DIM}Next refresh in {REFRESH_INTERVAL}s -- Press Ctrl+C to stop{RESET}\n")


def main():
    tick = 0
    print(f"\n{BOLD}  Connecting to Yahoo Finance -- fetching live Gold data...{RESET}\n")
    while True:
        tick += 1
        try:
            result = run_analysis()
            display(result, tick)

            # save latest to JSON
            lr = result["last_row"]
            out = {
                "fetched_at":  result["fetched_at"],
                "ticker":      SYMBOL,
                "close":       lr["close"],
                "rsi14":       lr.get("rsi14"),
                "macd":        lr.get("macd"),
                "stoch14":     lr.get("stoch14"),
                "rule_signal": result["last_rule"],
                "ml_signal":   result["last_ml"],
                "confidence":  result["last_prob"],
            }
            with open("gold_live_signal.json", "w") as f:
                json.dump(out, f, indent=2)

        except urllib.error.URLError as e:
            print(f"\n  [!] Network error: {e} -- retrying in {REFRESH_INTERVAL}s...")
        except Exception as e:
            print(f"\n  [!] Error: {e} -- retrying in {REFRESH_INTERVAL}s...")

        time.sleep(REFRESH_INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n  {DIM}Stopped. Final signal saved to gold_live_signal.json{RESET}\n")