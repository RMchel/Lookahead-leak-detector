import ast
import math
from typing import Any, Callable


def _static_ast_scan(code_text: str) -> list[dict[str, Any]]:
    """Deep AST x-ray for look-ahead bias patterns in Python strategy code."""
    leaks: list[dict[str, Any]] = []
    try:
        tree = ast.parse(code_text)
    except SyntaxError as exc:
        return [{"line": exc.lineno or 1, "code": "SYNTAX_ERROR", "severity": 40, "detail": f"Syntax error: {exc.msg}"}]

    for node in ast.walk(tree):
        line = getattr(node, "lineno", 1)
        if isinstance(node, ast.Call):
            fn_name = node.func.attr if isinstance(node.func, ast.Attribute) else (node.func.id if isinstance(node.func, ast.Name) else "")
            if fn_name in ("shift", "tshift") and node.args:
                arg0 = node.args[0]
                if isinstance(arg0, ast.UnaryOp) and isinstance(arg0.op, ast.USub):
                    if isinstance(arg0.operand, ast.Constant) and isinstance(arg0.operand.value, (int, float)) and arg0.operand.value > 0:
                        leaks.append({"line": line, "code": "NEGATIVE_SHIFT", "severity": 45, "detail": f"{fn_name}(-{arg0.operand.value}) pulls future bars into the present"})
            if fn_name in ("bfill", "backfill"):
                leaks.append({"line": line, "code": "BACKWARD_FILL", "severity": 40, "detail": f"{fn_name}() propagates future values backward into past bars"})
            if fn_name in ("max", "min", "mean", "median", "std") and isinstance(node.func, ast.Name) and node.args:
                if not isinstance(node.args[0], ast.Subscript):
                    leaks.append({"line": line, "code": "GLOBAL_AGGREGATION", "severity": 35, "detail": f"Global {fn_name}() over full series instead of rolling window [:i+1]"})

        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            step = node.slice.step
            if isinstance(step, ast.UnaryOp) and isinstance(step.op, ast.USub):
                leaks.append({"line": line, "code": "REVERSE_SLICE", "severity": 40, "detail": "Reverse slice [::-1] flips chronological order (future -> past)"})

        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.BinOp) and isinstance(node.slice.op, ast.Add):
            right = node.slice.right
            if isinstance(right, ast.Constant) and isinstance(right.value, int) and right.value > 0:
                leaks.append({"line": line, "code": "FUTURE_INDEX_OFFSET", "severity": 45, "detail": f"Forward index offset [i + {right.value}] reads future candle data"})

    return leaks


def _sample_candles(n: int = 120) -> list[dict[str, float]]:
    """Generates deterministic synthetic OHLCV bars for testing."""
    rows, p = [], 100.0
    for i in range(n):
        wave = math.sin(i * 0.25) * 2.2 + (0.18 if i % 3 == 0 else -0.12)
        c = round(max(10.0, p + wave), 4)
        o = round(p, 4)
        hi, lo = round(max(o, c) + 0.6, 4), round(min(o, c) - 0.6, 4)
        rows.append({"ts": 1733700000 + i * 300, "open": o, "high": hi, "low": lo, "close": c, "volume": 1000.0 + i * 10})
        p = c
    return rows
def _dynamic_truncation_test(
    signal_fn: Callable[[list[dict[str, float]]], list[int]],
    candles: list[dict[str, float]],
    cutoffs: tuple[int, ...] = (50, 80, 100),
) -> list[dict[str, Any]]:
    """Checks if past signals at bar index < t change when future bars [t:] are revealed."""
    leaks: list[dict[str, Any]] = []
    full_signals = list(signal_fn(candles))
    if len(full_signals) != len(candles):
        return [{"bar": 0, "code": "LENGTH_MISMATCH", "severity": 30, "detail": f"Expected {len(candles)} signals, got {len(full_signals)}"}]

    for t in cutoffs:
        if t >= len(candles):
            continue
        past_signals = list(signal_fn(candles[:t]))
        for idx in range(min(t, len(past_signals))):
            if past_signals[idx] != full_signals[idx]:
                leaks.append({
                    "bar": idx,
                    "code": "REPAINT_ON_TRUNCATION",
                    "severity": 50,
                    "detail": f"Signal at bar #{idx} changed from {past_signals[idx]} (at t={t}) to {full_signals[idx]} when future bars were added",
                })
                break
    return leaks


def audit_strategy(code_text: str, candles: list[dict[str, float]] | None = None) -> dict[str, Any]:
    """Full Look-Ahead Bias Audit: combines AST static X-ray + dynamic history truncation test."""
    bars = candles if candles and len(candles) >= 20 else _sample_candles(120)
    static_leaks = _static_ast_scan(code_text)
    dynamic_leaks: list[dict[str, Any]] = []

    ns: dict[str, Any] = {"__builtins__": {"len": len, "range": range, "min": min, "max": max, "sum": sum, "abs": abs, "round": round, "enumerate": enumerate, "zip": zip, "float": float, "int": int, "list": list}}
    try:
        exec(compile(code_text, "<strategy>", "exec"), ns, ns)
        fn = ns.get("generate_signals")
        if callable(fn):
            dynamic_leaks = _dynamic_truncation_test(fn, bars)
    except Exception as exc:
        dynamic_leaks.append({"bar": 0, "code": "RUNTIME_ERROR", "severity": 25, "detail": f"Execution error: {exc}"})

    penalty = sum(x["severity"] for x in static_leaks) + sum(x["severity"] for x in dynamic_leaks)
    score = max(0, min(100, 100 - penalty))
    return {
        "score": score,
        "passed": score >= 95,
        "static_leaks": static_leaks,
        "dynamic_leaks": dynamic_leaks,
        "total_leaks": len(static_leaks) + len(dynamic_leaks),
    }


def _simulate_equity(candles: list[dict[str, float]], signals: list[int], fee_pct: float = 0.05, delay: int = 0) -> dict[str, Any]:
    """Simulates realistic execution on next bar open with fees and optional +1 bar delay."""
    if delay > 0:
        signals = [0] * delay + signals[:-delay]
    equity, peak, max_dd = 100.0, 100.0, 0.0
    curve = [100.0]
    pos, entry, wins, trades = 0, 0.0, 0, 0
    fee = fee_pct / 100.0

    for i in range(1, len(candles)):
        sig = signals[i - 1] if i - 1 < len(signals) else 0
        price = candles[i]["open"]
        if sig != pos:
            if pos != 0 and entry > 0:
                ret = ((price - entry) / entry) * pos - (fee * 2)
                equity *= (1.0 + ret)
                trades += 1
                if ret > 0:
                    wins += 1
            pos = sig if sig in (-1, 0, 1) else 0
            entry = price if pos != 0 else 0.0
        peak = max(peak, equity)
        max_dd = max(max_dd, ((peak - equity) / peak) * 100.0 if peak > 0 else 0.0)
        curve.append(round(equity, 2))

    return {
        "net_pnl_pct": round(equity - 100.0, 2),
        "win_rate": round((wins / trades) * 100.0, 1) if trades else 0.0,
        "max_dd_pct": round(max_dd, 2),
        "trades": trades,
        "equity_curve": curve,
    }


def run_strategy_exam(code_text: str, candles: list[dict[str, float]] | None = None, fee_pct: float = 0.05) -> dict[str, Any]:
    """Full Strategy Exam: Look-Ahead Bias Audit + Realistic Backtest + +1 Bar Delay Stress Test."""
    bars = candles if candles and len(candles) >= 20 else _sample_candles(120)
    audit = audit_strategy(code_text, bars)
    ns: dict[str, Any] = {"__builtins__": {"len": len, "range": range, "min": min, "max": max, "sum": sum, "abs": abs, "round": round, "enumerate": enumerate, "zip": zip, "float": float, "int": int, "list": list}}
    try:
        exec(compile(code_text, "<strategy>", "exec"), ns, ns)
        fn = ns.get("generate_signals")
        sigs = list(fn(bars)) if callable(fn) else [0] * len(bars)
    except Exception:
        sigs = [0] * len(bars)

    base_bt = _simulate_equity(bars, sigs, fee_pct=fee_pct, delay=0)
    delayed_bt = _simulate_equity(bars, sigs, fee_pct=fee_pct, delay=1)
    return {
        "audit": audit,
        "backtest": base_bt,
        "delayed_pnl_pct": delayed_bt["net_pnl_pct"],
    }


BUILTIN_STRATEGIES: dict[str, str] = {
    "1_CLEAN_SMA_CROSS (Честная / Clean)": '''def generate_signals(candles):
    signals = []
    for i in range(len(candles)):
        if i < 5:
            signals.append(0)
            continue
        past_window = [c["close"] for c in candles[i - 5 : i + 1]]
        sma = sum(past_window) / len(past_window)
        signals.append(1 if candles[i]["close"] > sma else 0)
    return signals
''',
    "2_LEAK_FUTURE_PEEK (Подглядывание +1 бар)": '''def generate_signals(candles):
    signals = []
    for i in range(len(candles)):
        if i + 1 < len(candles) and candles[i + 1]["close"] > candles[i]["close"] * 1.005:
            signals.append(1)
        else:
            signals.append(0)
    return signals
''',
    "3_LEAK_GLOBAL_MAX (Глобальный максимум из будущего)": '''def generate_signals(candles):
    closes = [c["close"] for c in candles]
    peak = max(closes)
    return [1 if c >= peak * 0.98 else 0 for c in closes]
''',
}
