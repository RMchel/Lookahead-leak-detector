import csv
import io
import json
import os
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse
import leak_detector as ld

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = 8789
CUSTOM_CANDLES = []


def _parse_csv_candles(raw_text: str) -> list[dict[str, float]]:
    rows = []
    reader = csv.DictReader(io.StringIO(raw_text.strip()))
    for r in reader:
        low_keys = {k.strip().lower(): v for k, v in r.items() if k}
        if "close" in low_keys:
            c = float(low_keys["close"])
            o = float(low_keys.get("open", c))
            h = float(low_keys.get("high", max(o, c)))
            l = float(low_keys.get("low", min(o, c)))
            v = float(low_keys.get("volume", 1000.0))
            rows.append({"open": o, "high": h, "low": l, "close": c, "volume": v})
    return rows


class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send_json(self, data, status=200):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            html = open(os.path.join(BASE_DIR, "leak_ui.html"), encoding="utf-8").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
        elif path == "/api/presets":
            self._send_json({"strategies": ld.BUILTIN_STRATEGIES, "custom_bars": len(CUSTOM_CANDLES)})

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8-sig", errors="ignore")
        if path == "/api/upload_csv":
            global CUSTOM_CANDLES
            CUSTOM_CANDLES = _parse_csv_candles(raw)
            self._send_json({"loaded_bars": len(CUSTOM_CANDLES)})
        elif path == "/api/exam":
            body = json.loads(raw or "{}")
            code = body.get("code", "")
            fee = float(body.get("fee_pct", 0.05))
            bars = CUSTOM_CANDLES if len(CUSTOM_CANDLES) >= 20 else None
            self._send_json(ld.run_strategy_exam(code, candles=bars, fee_pct=fee))


def main():
    url = f"http://127.0.0.1:{PORT}"
    print(f"Lookahead Leak Detector Studio running at {url} (Press Ctrl+C to stop)")
    webbrowser.open(url)
    HTTPServer(("127.0.0.1", PORT), StudioHandler).serve_forever()


if __name__ == "__main__":
    main()
