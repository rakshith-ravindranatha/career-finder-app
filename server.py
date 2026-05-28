"""
server.py  –  PO-Jobs local server
────────────────────────────────────────────────────────────────────────────
Lightweight HTTP server (no dependencies beyond stdlib) that:
  • GET  /          → serves dashboard.html
  • POST /run       → runs fetch_jobs.py, returns JSON result
  • GET  /status    → returns last_scan + job count as JSON

Start with:  python server.py
Then open:   http://localhost:5757
"""

import http.server, json, os, subprocess, sys, threading, webbrowser, datetime

PORT     = 5757
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DASH     = os.path.join(BASE_DIR, "dashboard.html")
DATA     = os.path.join(BASE_DIR, "jobs_data.json")
SCRIPT   = os.path.join(BASE_DIR, "fetch_jobs.py")

_run_lock = threading.Lock()   # prevent concurrent scans


class Handler(http.server.BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        # quiet server log (keep terminal clean)
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        print(f"  [{ts}] {fmt % args}")

    # ── CORS helper (in case dashboard is opened from file://) ───────────────
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    # ── GET ──────────────────────────────────────────────────────────────────
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._serve_file(DASH, "text/html; charset=utf-8")
        elif self.path == "/status":
            self._serve_status()
        else:
            self.send_response(404)
            self.end_headers()

    # ── POST /run ─────────────────────────────────────────────────────────────
    def do_POST(self):
        if self.path != "/run":
            self.send_response(404)
            self.end_headers()
            return

        if not _run_lock.acquire(blocking=False):
            self._json({"ok": False, "error": "Scan already in progress"}, 409)
            return

        try:
            result = subprocess.run(
                [sys.executable, SCRIPT],
                capture_output=True, text=True, cwd=BASE_DIR, timeout=120
            )
            ok = result.returncode == 0

            # count new jobs from stdout
            new_count = 0
            for line in result.stdout.splitlines():
                if "new job(s) added" in line:
                    try:
                        new_count = int(line.strip().split()[1])
                    except Exception:
                        pass

            # read updated state
            status = _read_status()
            self._json({
                "ok":        ok,
                "new_jobs":  new_count,
                "total":     status["total"],
                "last_scan": status["last_scan"],
                "stdout":    result.stdout[-2000:] if not ok else "",
                "stderr":    result.stderr[-1000:] if not ok else "",
            })
        except subprocess.TimeoutExpired:
            self._json({"ok": False, "error": "Scan timed out (120s)"}, 504)
        except Exception as e:
            self._json({"ok": False, "error": str(e)}, 500)
        finally:
            _run_lock.release()

    # ── helpers ───────────────────────────────────────────────────────────────
    def _serve_file(self, path, ctype):
        try:
            with open(path, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self._cors()
            self.end_headers()
            self.wfile.write(data)
        except FileNotFoundError:
            self.send_response(404)
            self.end_headers()

    def _serve_status(self):
        self._json(_read_status())

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)


def _read_status():
    try:
        with open(DATA, encoding="utf-8") as f:
            d = json.load(f)
        ls = d.get("last_scan", "—")
        # pretty-format
        try:
            dt = datetime.datetime.fromisoformat(ls)
            ls = dt.strftime("%d/%m/%Y %H:%M")
        except Exception:
            pass
        return {"total": len(d.get("jobs", [])), "last_scan": ls}
    except Exception as e:
        return {"total": 0, "last_scan": "—", "error": str(e)}


if __name__ == "__main__":
    server = http.server.HTTPServer(("localhost", PORT), Handler)
    url = f"http://localhost:{PORT}"
    print(f"""
╔══════════════════════════════════════════════╗
║         Career Finder  •  Local Server             ║
╠══════════════════════════════════════════════╣
║  Dashboard → {url:<32}║
║  Press Ctrl+C to stop                        ║
╚══════════════════════════════════════════════╝
""")
    # open browser after a short delay
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Server stopped.")
