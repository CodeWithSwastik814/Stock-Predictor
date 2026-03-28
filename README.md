# GoldRealTime 📈

A self-contained Python terminal dashboard for **real-time Gold Futures (GC=F) trading signals** — powered by technical indicators and a from-scratch Random Forest ML model. No external libraries required.

---

## Features

- **Live price feed** via Yahoo Finance v8 API (no API key needed), auto-refreshing every 30 seconds
- **7 technical indicators** computed from scratch:
  - RSI-14
  - MACD (12/26/9)
  - Bollinger Bands (20-period)
  - SMA-20 & SMA-50
  - ATR-14
  - Stochastic-14
- **Dual signal engine:**
  - Rule-based signals from indicator thresholds
  - ML model (pure-Python Random Forest, 25 trees, depth 5) with BUY / HOLD / SELL confidence probabilities
- **Color-coded terminal UI** with ASCII confidence bars and a 10-session rolling history table
- **JSON export** — saves latest signal to `gold_live_signal.json` on every refresh tick

---

## How It Works

```
Yahoo Finance API (3 months of daily OHLCV + live price)
        ↓
Build feature matrix (RSI, MACD, Bollinger, SMA, ATR, Stochastic)
        ↓
Train Random Forest on 80% of rows (rule-generated labels)
        ↓
Predict signal on latest candle → display in terminal
        ↓
Sleep 30s → repeat
```

---

## Requirements

- **Python 3.10+** (uses `float | None` union type hints)
- **No third-party packages** — stdlib only (`json`, `math`, `urllib`, `datetime`, `time`)

---

## Installation

```bash
git clone https://github.com/your-username/GoldRealTime.git
cd GoldRealTime
```

No `pip install` needed.

---

## Usage

```bash
python GoldRealTime.py
```

Press `Ctrl+C` to stop. The last signal snapshot is always saved to `gold_live_signal.json`.

---

## Output

### Terminal Dashboard
```
====================================================================
  *** GOLD AI/ML REAL-TIME TRADING SIGNAL  .  Tick #1
  Ticker: GC=F  .  Refreshes every 30s  .  2025-01-01 12:00:00 UTC
====================================================================

  GOLD (XAUUSD)  $2,650.30  ^ 12.40 (0.47%)  [LIVE]
  Day High: $2,658.00   Day Low: $2,635.10   Vol: 142,000

  SIGNAL TYPE             RESULT       CONFIDENCE
  [Rule-Based]            [BUY]
  [ML Model]              [BUY]        B:72% H:20% S:8%

  [BUY ] ####################----  72%
  [HOLD] ######--------------      20%
  [SELL] ##------------------       8%
```

### JSON Export (`gold_live_signal.json`)
```json
{
  "fetched_at": "2025-01-01 12:00:00 UTC",
  "ticker": "GC=F",
  "close": 2650.30,
  "rsi14": 58.4,
  "macd": 3.21,
  "stoch14": 65.2,
  "rule_signal": "BUY",
  "ml_signal": "BUY",
  "confidence": { "BUY": 0.72, "HOLD": 0.20, "SELL": 0.08 }
}
```

---

## Configuration

Edit the constants at the top of `GoldRealTime.py`:

| Variable | Default | Description |
|---|---|---|
| `SYMBOL` | `GC=F` | Yahoo Finance ticker (Gold Futures) |
| `HISTORY_DAYS` | `90` | Days of history for indicator calculation |
| `REFRESH_INTERVAL` | `30` | Seconds between live updates |

---

## Disclaimer

This tool is for **educational and informational purposes only**. It is not financial advice. Always do your own research before making any trading decisions.

---

## License

MIT
