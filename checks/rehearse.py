"""Loopback smoke load and two-stage backup drill against disposable synthetic data."""

import json
import os
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch


def run(folder):
    db_path = folder / "local.sqlite3"
    # Do not inherit operator secrets, remote accounts or database paths.
    env = {
        k: os.environ[k]
        for k in ("SYSTEMROOT", "PATH", "TEMP", "TMP")
        if k in os.environ
    }
    env.update(
        DEMO_MODE="1",
        DEMO_SAMPLE_CATALOG="0",
        STORE_MARKET="US",
        MCF_MODE="disabled",
        DATABASE_PATH=str(db_path),
    )
    with patch.dict(os.environ, env, clear=True):
        import server
        from deploy.monitor import probe
        from store import ops

        if not server.DEMO or Path(server.DB_PATH).resolve() != db_path.resolve():
            raise RuntimeError("Use a fresh interpreter for the rehearsal")
        with closing(server.connect()) as db, db:
            db.execute("""INSERT INTO products(id,name,category,series,price,image,description,feature)
                          VALUES('paper','Paper','Home','Example',500,'','Synthetic','One pack')""")
            db.execute(
                "INSERT INTO variants VALUES ('pack','paper','Pack','PACK',500,30,1)"
            )

        with server.StorefrontServer(("127.0.0.1", 0), server.Handler) as http:

            def check_page(path):
                start = time.monotonic()
                with closing(
                    HTTPConnection("127.0.0.1", http.server_port, timeout=15)
                ) as conn:
                    conn.request("GET", path)
                    response = conn.getresponse()
                    content = response.read()
                    if response.status != 200 or not content:
                        raise RuntimeError("Failed rehearsal " + path)
                    if path == "/readyz" and json.loads(content).get("ok") is not True:
                        raise RuntimeError("Readiness probe failed")
                return (time.monotonic() - start) * 1000

            worker = Thread(target=http.serve_forever)
            worker.start()
            try:
                origin = f"http://127.0.0.1:{http.server_port}"
                if probe(origin) != "Healthy":
                    raise RuntimeError("External check failed against local server")
                with closing(server.connect()) as db, db:
                    db.execute("UPDATE maintenance SET failed=1")
                if probe(origin) != "Failed /readyz":
                    raise RuntimeError("Probe missed a simulated backup failure")
                with closing(server.connect()) as db, db:
                    db.execute("UPDATE maintenance SET failed=0")
                with ThreadPoolExecutor(max_workers=6) as pool:
                    samples = [
                        pool.submit(check_page, url)
                        for url in [
                            "/",
                            "/products/paper",
                            "/api/catalog",
                            "/api/basket",
                            "/readyz",
                        ]
                        * 16
                    ]
                    first = ops.backup(db_path, folder, "demo")
                    remote = folder / "second.sqlite3"
                    ops.copy_database(first, remote, "demo")
                    durations = sorted(sample.result() for sample in samples)
            finally:
                http.shutdown()
                worker.join()
        restored = folder / "restored.sqlite3"
        ops.copy_database(remote, restored, "demo")
        with closing(sqlite3.connect(restored)) as db:
            ops.checked(db, "demo")
            if db.execute("SELECT sku,stock FROM variants").fetchall() != [
                ("PACK", 30)
            ]:
                raise RuntimeError("Recovered stock mismatch")
        print(
            f"{len(durations)} loopback requests passed, 6 workers, p95 {durations[75]:.0f} ms. Both copies and recovered stock verified."
        )


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        run(Path(temp))
