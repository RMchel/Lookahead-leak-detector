# 🔬 lookahead-leak-detector — Strategy Look-Ahead Bias X-Ray & Stress Examiner

Zero-dependency Python library (stdlib only) and interactive browser studio for detecting **look-ahead bias**, **future peeking**, and **signal repainting** in trading strategies — plus built-in realistic backtesting and `+1 bar` execution delay stress testing.

> **Русское описание:** Лёгкая библиотека на чистом Python (`0 сторонних зависимостей`, только стандартная библиотека `stdlib`) и интерактивная браузерная студия для проверки торговых стратегий на **подглядывание в будущее (`Look-Ahead Bias`)** и **перерисовку сигналов (`Repainting`)** + встроенный честный бэктест с комиссией и стресс-тест задержки входа на `+1 бар`.

---

## 🎯 Core Purpose & Bonus Capabilities

1. **Primary Focus — Look-Ahead Leak Detection (`0–100 Score`):**
   - **AST Code X-Ray:** Scans Python strategy code for hidden future leaks (`shift(-1)`, `[i + 1]`, reverse slices `[::-1]`, backward fills `bfill()`, and global `max()/min()/mean()` over full series).
   - **Dynamic History Truncation Test (`candles[:t]`):** Runs your strategy on truncated past slices and verifies whether past signals change when future bars are revealed.
2. **Bonus Inside — Interactive Strategy Examiner:**
   - Upload your own `.py` strategy file or edit code live in the browser.
   - Upload your own `.csv` candlestick dataset (compatible with [`OHLCV-doctor`](https://github.com/RMchel/OHLCV-doctor) clean exports).
   - Compare **Next-Open Net PnL %** vs **PnL with `+1 Bar Execution Delay`** to catch overfitted strategies immediately.
---

## 🚀 Quick Launch — Interactive Web Studio (RU / EN)

Copy and paste these 2 commands into your terminal (PowerShell / Bash):

```bash
git clone https://github.com/RMchel/lookahead-leak-detector.git
python lookahead-leak-detector/leak_studio.py
