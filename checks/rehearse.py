"""Loopback smoke load and two-stage backup drill against disposable synthetic data."""

import json
import os
import secrets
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
        BACKUP_KEY=secrets.token_hex(32),
        METRICS_TOKEN=secrets.token_hex(32),
        MCF_MODE="disabled",
        DATABASE_PATH=str(db_path),
    )
    with patch.dict(os.environ, env, clear=True):
        from waitress import create_server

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

        with server.Workers().running():
            http = create_server(
                server.application,
                host="127.0.0.1",
                port=0,
                threads=8,
                asyncore_loop_timeout=0.1,
            )

            def check_page(path):
                start = time.monotonic()
                with closing(
                    HTTPConnection("127.0.0.1", int(http.effective_port), timeout=15)
                ) as conn:
                    conn.request("GET", path)
                    response = conn.getresponse()
                    content = response.read()
                    if response.status != 200 or not content:
                        raise RuntimeError("Failed rehearsal " + path)
                    if path == "/readyz" and json.loads(content).get("ok") is not True:
                        raise RuntimeError("Readiness probe failed")
                return (time.monotonic() - start) * 1000

            worker = Thread(target=http.run)
            worker.start()
            try:
                origin = f"http://127.0.0.1:{int(http.effective_port)}"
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
                    target = folder / "vault"
                    target.mkdir()
                    remote = ops.secure_copy(first, target)
                    durations = sorted(sample.result() for sample in samples)
            finally:
                http.task_dispatcher.shutdown()
                http.close()
                worker.join(timeout=5)
                if worker.is_alive():
                    raise RuntimeError("Waitress failed to stop")
        restored = folder / "restored.sqlite3"
        start = time.monotonic()
        ops.vault.unseal(remote, restored)
        damaged = folder / "damaged.enc"
        damaged.write_bytes(remote.read_bytes()[:-1])
        try:
            ops.vault.unseal(damaged, folder / "untrusted.sqlite3")
        except ValueError:
            if (folder / "untrusted.sqlite3").exists():
                raise RuntimeError("Unverified backup exposed")
        else:
            raise RuntimeError("Backup corruption went undetected")
        with closing(sqlite3.connect(restored)) as db:
            ops.checked(db, "demo")
            if db.execute("SELECT sku,stock FROM variants").fetchall() != [
                ("PACK", 30)
            ]:
                raise RuntimeError("Recovered stock mismatch")
        print(
            f"{len(durations)} loopback requests passed, 6 workers, p95 {durations[75]:.0f} ms. Encrypted backup verified. Restore and integrity checks took {(time.monotonic() - start) * 1000:.1f} ms."
        )


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        run(Path(temp))
