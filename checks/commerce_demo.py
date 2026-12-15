"""Loopback browser fixture. Share the synthetic mailbox only over private stdin/stdout."""

import os
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread


def main():
    for key in list(os.environ):
        if key.startswith(
            ("MCF_", "STRIPE_", "MAIL_", "FOAMFIELD_", "ADMIN_", "DRIVER_")
        ):
            os.environ.pop(key)
    with TemporaryDirectory() as folder:
        os.environ.update(
            STORE_MARKET="US" if "--us" in sys.argv else "AU", DEMO_MODE="1",
            DEMO_SAMPLE_CATALOG="0" if "--clean" in sys.argv else "1",
            MCF_MODE="disabled",
            PUBLIC_URL="",
            DATABASE_PATH=str(Path(folder) / "commerce.sqlite3"),
        )
        import server
        from store.accounts import signed

        with server.StorefrontServer(("127.0.0.1", 0), server.Handler) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            print("http://127.0.0.1:" + str(http.server_port), flush=True)
            try:
                for line in sys.stdin:
                    with closing(server.connect()) as db:
                        row = db.execute(
                            "SELECT id FROM challenges WHERE email=?", (line.strip(),)
                        ).fetchone()
                        print("/#access=" + signed(db, True, row[0]), flush=True)
            finally:
                http.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
