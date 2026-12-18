"""Production-mode loopback fixture. No payment, mail or fulfilment workers."""

import json
import os
import secrets
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

from waitress import create_server, wasyncore

from cms import content


def settings(directory):
    return {
        "DEMO_MODE": "0",
        "MCF_MODE": "disabled",
        "PUBLIC_URL": "https://paper.test",
        "ADMIN_EMAIL": "publisher@paper.test",
        "DRIVER_EMAIL": "driver@paper.test",
        "ADMIN_PASSWORD": secrets.token_hex(18),
        "DRIVER_PASSWORD": secrets.token_hex(18),
        "ACCOUNT_SECRET": secrets.token_hex(32),
        "BACKUP_DIR": str(directory),
        "MAIL_HOST": "smtp.paper.test",
        "MAIL_USER": "fixture",
        "MAIL_PASSWORD": "fixture",
        "MAIL_FROM": "store@paper.test",
        "STRIPE_SECRET_KEY": "sk_test_fixture",
        "STRIPE_WEBHOOK_SECRET": "whsec_fixture",
        "INVOICE_ISSUER": "Fixture",
    }


def legacy():
    """Old five-section draft with no theme, block, menu or page fields."""
    keys = [
        "name",
        "logo",
        "favicon",
        "primary",
        "secondary",
        "background",
        "text",
        "header",
        "headerHeight",
        "footer",
        "footerAlign",
        "headingFont",
        "bodyFont",
        "size",
        "radius",
        "spacing",
    ]
    return {
        "brand": {key: content.BRAND[key] for key in keys},
        "sections": [
            {
                k: v
                for k, v in content.component(kind).items()
                if k in ("kind", "visible", "align", "background", "layout")
            }
            | copy
            for kind, copy in content.COPY.items()
            if kind != "info"
        ],
    }


def main():
    for key in list(os.environ):
        if key.startswith(
            ("MCF_", "STRIPE_", "MAIL_", "FOAMFIELD_", "ADMIN_", "DRIVER_")
        ):
            del os.environ[key]
    with TemporaryDirectory() as folder:
        os.environ.update(
            settings(folder),
            STORE_MARKET="US",
            DATABASE_PATH=str(Path(folder) / "site.sqlite3"),
        )
        import server

        with closing(server.connect()) as db, db:
            db.execute(
                "UPDATE cms_versions SET document=? WHERE id=1", (json.dumps(legacy()),)
            )
        with server.Workers().running():
            channels: dict[int, object] = {}
            stop = Event()
            http = create_server(
                server.application,
                map=channels,
                host="127.0.0.1",
                port=0,
                threads=8,
                asyncore_loop_timeout=0.1,
            )
            # The browser treats loopback as a secure context. Keep the real secure cookie.
            server.BASE = f"http://127.0.0.1:{http.effective_port}"

            def serve():
                while not stop.is_set():
                    wasyncore.loop(map=channels, timeout=0.1, count=1)

            thread = Thread(target=serve)
            thread.start()
            try:
                print(
                    json.dumps(
                        [
                            server.BASE,
                            os.environ["ADMIN_EMAIL"],
                            os.environ["ADMIN_PASSWORD"],
                        ]
                    ),
                    flush=True,
                )
                sys.stdin.readline()
            finally:
                stop.set()
                thread.join()
                http.task_dispatcher.shutdown()
                wasyncore.close_all(channels, ignore_all=True)


if __name__ == "__main__":
    main()
