"""Run against an isolated local invoice service. It commits the first issue but drops the response."""

import json
import sqlite3
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests


def main():
    with tempfile.TemporaryDirectory() as t:

        def db():
            return sqlite3.connect(t + "/remote.db", timeout=15)

        with db() as c:
            c.execute(
                "CREATE TABLE invoices (id INTEGER PRIMARY KEY, reference TEXT UNIQUE, amount INTEGER)"
            )

        class Remote(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                with db() as c:
                    r = c.execute(
                        "SELECT id,amount FROM invoices WHERE reference=?", (self.path,)
                    ).fetchone()
                self.send_response(200 if r else 404)
                self.end_headers()
                self.wfile.write(json.dumps(r).encode())

            def do_POST(self):
                total = int(self.rfile.read(int(self.headers["content-length"])))
                with db() as c:
                    created = c.execute(
                        "INSERT OR IGNORE INTO invoices(reference,amount) VALUES(?,?)",
                        (self.path, total),
                    ).rowcount
                if created:
                    self.close_connection = True
                    return
                self.do_GET()

        class Server(ThreadingHTTPServer):
            request_queue_size = 100

        srv = Server(("127.0.0.1", 0), Remote)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_port}/job-01"

            def issue(i):
                try:
                    return requests.post(url, data=b"10851", timeout=5).json()
                except requests.ConnectionError:
                    return requests.get(url, timeout=5).json()

            assert issue(0) == [1, 10851]
            with ThreadPoolExecutor(20) as pool:
                assert list(pool.map(issue, range(20))) == [[1, 10851]] * 20
            with db() as c:
                assert c.execute("SELECT count(*) FROM invoices").fetchone()[0] == 1
            print("Sandbox loss + 20 retries: one remote reference, 10851 cents.")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    main()
