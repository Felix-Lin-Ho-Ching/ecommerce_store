"""Probe the assigned storefront from an independent host. No application secrets are needed."""

import argparse
import json
import os
import smtplib
import ssl
from contextlib import closing
from email.message import EmailMessage
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit


def probe(base):
    url = urlsplit(base)
    if (
        not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.path
        or (
            url.scheme != "https"
            and (url.scheme != "http" or url.hostname != "127.0.0.1")
        )
    ):
        raise ValueError(
            "Use an HTTPS origin or local loopback HTTP origin without a path."
        )
    connection = HTTPSConnection if url.scheme == "https" else HTTPConnection
    for path in ("/healthz", "/readyz"):
        try:
            with closing(connection(url.hostname, url.port, timeout=10)) as conn:
                conn.request("GET", path)
                response = conn.getresponse()
                if response.status != 200 or json.loads(response.read(512)) != {
                    "ok": True
                }:
                    return "Failed " + path
        except (OSError, HTTPException, ValueError):
            return "Failed " + path
    token = os.getenv("METRICS_TOKEN", "")
    if token:
        if len(token) < 32:
            return "Invalid metrics token"
        try:
            with closing(connection(url.hostname, url.port, timeout=10)) as conn:
                conn.request(
                    "GET", "/api/metrics", headers={"Authorization": "Bearer " + token}
                )
                response = conn.getresponse()
                if response.status != 200:
                    return "Failed /api/metrics"
                data = json.loads(response.read(16384))
                if (
                    data["backup"]["failed"]
                    or data["mail"].get("failed", 0)
                    or data["failed_refunds"]
                ):
                    return "Attention needed /api/metrics"
                if data["unlinked_checkouts"] and data["oldest_pending_seconds"] > 3600:
                    return "Unlinked checkout /api/metrics"
        except (
            KeyError,
            TypeError,
            ValueError,
            OSError,
            HTTPException,
            AttributeError,
        ):
            return "Failed /api/metrics"
    return "Healthy"


def notify(state):
    note = EmailMessage()
    note["From"] = os.environ["MAIL_FROM"]
    note["To"] = os.environ["STORE_ALERT_EMAIL"]
    note["Subject"] = "Store availability update"
    note.set_content("Storefront check · " + state)
    with smtplib.SMTP_SSL(
        os.environ["MAIL_HOST"],
        int(os.getenv("MAIL_PORT", "465")),
        timeout=12,
        context=ssl.create_default_context(),
    ) as sender:
        sender.login(os.environ["MAIL_USER"], os.environ["MAIL_PASSWORD"])
        sender.send_message(note)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    parser.add_argument(
        "--email-state",
        type=Path,
        help="Explicitly enable email on changes, recording state in this private file",
    )
    args = parser.parse_args()
    result = probe(args.origin)
    print(result)
    if args.email_state:
        file = args.email_state
        last = file.read_text(encoding="utf8") if file.exists() else "Healthy"
        if last != result:
            notify(result)
            file.write_text(result, encoding="utf8")
    return int(result != "Healthy")


if __name__ == "__main__":
    raise SystemExit(main())
