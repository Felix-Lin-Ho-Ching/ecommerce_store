"""Package only the storefront runtime, then smoke-test the extracted archive on a fresh demo DB."""

import json
import os
import secrets
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def main():
    files = [
        "server.py",
        "auth.py",
        "store/__init__.py",
        "store/common.py",
        "store/market.py",
        "store/eligibility.py",
        "store/authorize.py",
        "store/vault.py",
        "store/mail.py",
        "store/ops.py",
        "store/marketing.py",
        "store/finance.py",
        "store/payments.py",
        "store/tax.py",
        "store/parcels.py",
        "store/team.py",
        "store/accounts.py",
        "store/retail.py",
        "store/gallery.py",
        "store/desk.py",
        "store/carrier.py",
        "store/jobs.py",
        "store/workspace.py",
        "store/supply.py",
        "requirements.txt",
        "catalog.json",
        "cms/__init__.py",
        "cms/content.py",
        "cms/render.py",
        "cms/video.py",
        "cms/schema.sql",
        "templates/home/banner.html",
        "templates/home/perks.html",
        "templates/home/catalog.html",
        "templates/home/guides.html",
        "templates/home/newsletter.html",
        "templates/home/info.html",
        "mcf/__init__.py",
        "mcf/config.py",
        "mcf/contracts.py",
        "mcf/mock.py",
        "mcf/service.py",
        "mcf/spapi.py",
        "mcf/schema.sql",
        "licenses/Barlow-Condensed-OFL.txt",
        "licenses/DM-Sans-OFL.txt",
        "templates/panel.html",
        "templates/store-header.html",
        "templates/store-footer.html",
    ]
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(
            (
                "MCF_",
                "FOAMFIELD_",
                "STRIPE_",
                "ANET_",
                "PAYMENT_GATEWAY",
                "ADMIN_",
                "DRIVER_",
                "MAIL_",
                "BACKUP_",
                "ACCOUNT_",
            )
        )
    }
    with TemporaryDirectory() as tmp:
        env.update(
            STORE_MARKET="US",
            DEMO_MODE="1",
            DEMO_SAMPLE_CATALOG="0",
            MCF_MODE="mock",
            DATABASE_PATH=str(Path(tmp) / "source.sqlite3"),
            PUBLIC_URL="",
        )
        names = subprocess.check_output(
            [
                sys.executable,
                "-c",
                "import server,json; print(json.dumps(sorted(server.PUBLIC_FILES)))",
            ],
            cwd=ROOT,
            env=env,
        )
        files.extend("public/" + name for name in json.loads(names))
        dest = ROOT / "dist"
        dest.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=dest) as stage:
            archive = Path(stage) / "foamfield.zip"
            with ZipFile(archive, "w", ZIP_DEFLATED) as package:
                for name in sorted(files):
                    file = ROOT / name
                    if file.resolve() != file or not file.is_file():
                        raise ValueError("Missing or unexpected runtime path")
                    package.write(file, name)
            with ZipFile(archive) as package:
                if package.testzip() is not None:
                    raise ValueError("Build archive failed integrity check")
                package.extractall(tmp)
            env["DATABASE_PATH"] = str(Path(tmp) / "smoke.sqlite3")
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import server; from contextlib import closing\n"
                        "with closing(server.connect()) as db:\n"
                        '    assert server.CURRENCY=="usd" and server.catalog(db) == [] and server.MCF.dashboard(db)["mode"]=="mock"\n'
                        '    assert server.cms.dashboard(db, True)["draft"] == 1\n'
                        '    assert not server.cms.applied(db)["brand"]["sample"]\n'
                        "assert all(server.public_file(name) for name in server.PUBLIC_FILES)\n"
                        'assert server.render_public_html(server.PUBLIC/"index.html")\n'
                    ),
                ],
                cwd=tmp,
                env=env,
                check=True,
            )
            # Import only. No listeners, background workers or provider calls.
            env.update(
                DEMO_MODE="0",
                MCF_MODE="disabled",
                DATABASE_PATH=str(Path(tmp) / "release.sqlite3"),
                PUBLIC_URL="https://packaging.test",
                INVOICE_ISSUER="Test fixture",
                BACKUP_DIR=tmp,
                ADMIN_EMAIL="ops@fixture.test",
                DRIVER_EMAIL="driver@fixture.test",
                ADMIN_PASSWORD=secrets.token_hex(24),
                DRIVER_PASSWORD=secrets.token_hex(24),
                STRIPE_SECRET_KEY="sk_test_fixture",
                STRIPE_WEBHOOK_SECRET="whsec_fixture",
                MAIL_HOST="mail.fixture.test",
                MAIL_FROM="sender@fixture.test",
                MAIL_USER="example",
                MAIL_PASSWORD=secrets.token_hex(16),
                ACCOUNT_SECRET=secrets.token_hex(32),
            )
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import server; from contextlib import closing\n"
                        "with closing(server.connect()) as db:\n"
                        "    assert db.execute('SELECT mode FROM payment_environment').fetchone()[0]=='test'\n"
                        "    assert db.execute('SELECT count(*) FROM store_migrations').fetchone()[0]==len(server.store.MIGRATIONS)\n"
                        "    assert server.render_public_html(server.PUBLIC/'index.html')\n"
                        "    assert not server.store.parcels.approved([],False)\n"
                    ),
                ],
                cwd=tmp,
                env=env,
                check=True,
            )
            # Exercise the operator CLI on the synthetic deployment database.
            for action, source, target in (
                ("backup", "release.sqlite3", "archive.sqlite3"),
                ("restore", "archive.sqlite3", "recovered.sqlite3"),
            ):
                subprocess.run(
                    [
                        sys.executable,
                        "-W",
                        "error::RuntimeWarning",
                        "-m",
                        "store.ops",
                        action,
                        source,
                        target,
                    ],
                    cwd=tmp,
                    env=env,
                    check=True,
                )
            archive.replace(dest / archive.name)
        print(
            f"Built and smoke-tested dist/foamfield.zip ({len(files)} runtime files)."
        )


if __name__ == "__main__":
    main()
