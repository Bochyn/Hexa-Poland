import functools
import http.server
import tempfile
import threading
import unittest
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.__main__ import PreviewServer

BURST = 100


class BurstTest(unittest.TestCase):
    def test_parallel_burst_gets_no_dropped_connections(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "m.js").write_text("export const x = 1;\n")
            handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=d)
            handler.func.log_message = lambda *a: None
            with PreviewServer(("127.0.0.1", 0), handler) as srv:
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                url = f"http://127.0.0.1:{srv.server_address[1]}/m.js"
                start = threading.Barrier(BURST)

                def get(_):
                    start.wait()
                    try:
                        with urllib.request.urlopen(url, timeout=10) as r:
                            return r.status
                    except OSError as e:
                        return repr(e)

                with ThreadPoolExecutor(BURST) as pool:
                    results = list(pool.map(get, range(BURST)))
                srv.shutdown()
        failed = [r for r in results if r != 200]
        self.assertEqual(failed, [], f"{len(failed)} of {BURST} requests failed")


if __name__ == "__main__":
    unittest.main()
