"""The port at which the button in Zotero and a second start knock. It is open before the rest of the program is there: who comes early waits, and what is wanted is known at once. Only this computer can knock."""
import json, threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

def knock(port, name, file=""):
    """-> True if a window is open already; it shows itself (and the paper, or opens the file). Where nobody is this takes two seconds: a start tries to open the gate first."""
    try: urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/show", json.dumps(dict(paper=name, file=file)).encode(), {"X-Reader": "1"}), timeout=5).read(); return True
    except OSError: return False
def is_file(path): return path.lower().endswith((".pdf", ".epub"))

class Gate:
    def __init__(self, port):
        self.answer, self.there = None, threading.Event(); self.pinged, self.wanted, self.inside, self.later = False, None, 0, []; self.lock = threading.Lock(); gate = self  # wanted: what Zotero sent last; inside: how many of its questions are not answered yet; later: second starts while this one is not ready
        class Handler(BaseHTTPRequestHandler):
            def reply(self, d, code=200):
                b = json.dumps(d, ensure_ascii=False).encode(); self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            def do_GET(self): gate.pinged = gate.pinged or self.path == "/ping"; self.reply({"viewer": 1} if self.path == "/ping" else {}, 200 if self.path == "/ping" else 404)
            def do_POST(self):  # other web pages cannot set this header without permission
                if self.headers.get("X-Reader") != "1" or self.headers.get("Host") != f"127.0.0.1:{port}": return self.reply({}, 403)
                try: q = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)))); q.get
                except (ValueError, AttributeError) as e: return self.reply({"error": repr(e)}, 400)
                if self.path != "/zotero" and not gate.there.is_set(): gate.later.append(q); return self.reply(dict(paper=str(q.get("paper", ""))))  # it does not wait: it ends when it is told that a window is there
                with gate.lock: gate.inside += 1; gate.wanted = q if self.path == "/zotero" else gate.wanted
                try: a = gate.answer(self.path, q) if gate.there.wait(120) else ({"error": "start"}, 503)
                finally:
                    with gate.lock: gate.inside -= 1
                self.reply(*a)
            def log_message(self, *a): pass
        class Server(ThreadingHTTPServer): allow_reuse_address = False; daemon_threads = True
        try: self.server = Server(("127.0.0.1", port), Handler); threading.Thread(target=self.server.serve_forever, daemon=True).start()
        except OSError: self.server = None
    def open(self, answer):
        """answer(path, question) -> (answer, code); None: they wait again"""
        self.answer = answer; self.there.set() if answer else self.there.clear()
    def shut(self):
        if self.server: self.server.shutdown(); self.server.server_close()
