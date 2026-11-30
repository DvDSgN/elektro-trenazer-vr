"""Školský asistent – lokálny server + okno dashboardu (Edge v režime aplikácie).

Spustenie:  pythonw app.py        (alebo ikona na ploche)
Ladenie:    python app.py --demo --no-browser
"""
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import fetch_data

BASE = Path(__file__).parent
DEMO = "--demo" in sys.argv
NO_BROWSER = "--no-browser" in sys.argv

state = {"refreshing": False, "last_ping": 0.0, "had_ping": False}
lock = threading.Lock()


def refresh():
    with lock:
        if state["refreshing"]:
            return
        state["refreshing"] = True

    def work():
        try:
            fetch_data.demo() if DEMO else fetch_data.collect()
        except Exception as e:  # nech aplikácia nespadne
            (BASE / "app.log").write_text(f"refresh: {e}\n", encoding="utf-8")
        finally:
            state["refreshing"] = False

    threading.Thread(target=work, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype="application/json; charset=utf-8", code=200):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send((BASE / "dashboard.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/data":
            f = fetch_data.DATA_FILE
            self._send(f.read_bytes() if f.exists() else json.dumps({"empty": True}))
        elif self.path == "/api/status":
            self._send(json.dumps({"refreshing": state["refreshing"]}))
        elif self.path == "/api/ping":
            state["last_ping"], state["had_ping"] = time.time(), True
            self._send("{}")
        else:
            self._send("{}", code=404)

    def do_POST(self):
        if self.path == "/api/refresh":
            refresh()
            self._send(json.dumps({"refreshing": True}))
        else:
            self._send("{}", code=404)


def find_edge():
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            p = Path(base) / "Microsoft/Edge/Application/msedge.exe"
            if p.exists():
                return str(p)
    return None


def open_window(url):
    if NO_BROWSER:
        print("Dashboard beží na", url)
        return
    edge = find_edge()
    if edge:
        subprocess.Popen([edge, f"--app={url}", "--window-size=1320,860"])
    else:
        webbrowser.open(url)


def watchdog():
    """Keď sa okno zavrie (nechodia pingy), server sa vypne."""
    started = time.time()
    while True:
        time.sleep(3)
        if state["had_ping"] and time.time() - state["last_ping"] > 20:
            os._exit(0)
        if not state["had_ping"] and time.time() - started > 90:
            os._exit(0)


def fatal(msg):
    (BASE / "app.log").write_text(msg, encoding="utf-8")
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, "Školský asistent – chyba", 0x10)
    except Exception:
        print(msg)
    sys.exit(1)


def main():
    try:
        port = int(fetch_data.load_config().get("app", {}).get("port", 8765))
    except Exception as e:
        fatal(str(e))
    url = f"http://127.0.0.1:{port}/"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:  # už beží – len otvor ďalšie okno
        open_window(url)
        return
    refresh()
    open_window(url)
    if not NO_BROWSER:
        threading.Thread(target=watchdog, daemon=True).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
