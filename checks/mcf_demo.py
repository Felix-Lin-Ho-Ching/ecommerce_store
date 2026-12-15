"""Start a disposable, credential-free MCF demo with an approved synthetic puzzle."""

import os
import sys
from contextlib import closing
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image


def main():
    with TemporaryDirectory(prefix="foamfield-mcf-") as directory:
        port = int(os.environ.get("FOAMFIELD_QA_PORT", "4318"))
        for key in list(os.environ):
            if key.startswith(("MCF_", "STRIPE_", "ADMIN_", "DRIVER_", "FOAMFIELD_", "MAIL_", "SMTP_", "SHIPPO_", "STAFF_", "STORE_ALERT_", "STORE_MONITORING")) or key in (
                "PUBLIC_URL",
                "LOCAL_POSTCODES",
            ):
                os.environ.pop(key)
        os.environ.update(STORE_MARKET="US" if "--us" in sys.argv else "AU", DEMO_MODE="1", DEMO_SAMPLE_CATALOG="0",
                          MCF_MODE="mock", DATABASE_PATH=str(Path(directory) / "test.sqlite3"))
        import server
        from mcf.config import Permit, digest
        from mcf.service import Service, candidate

        variant = "toy-" + "1" * 20
        image = BytesIO()
        Image.new("RGB", (32, 32), "teal").save(image, format="WEBP")
        with closing(server.connect()) as db, db:
            server.add_user(db, "buyer@fixture.test", "fictional-buyer", "customer")
            db.execute(
                """INSERT INTO products(id,name,category,series,description,price,image,feature,photo)
                          VALUES (?,'Sky puzzle','Puzzles','Junior','Synthetic puzzle',1200,?,
                                  'Test listing',?)""",
                (variant, "/product-photos/" + variant + "/sample.webp", image.getvalue()),
            )
            db.execute("INSERT INTO variants VALUES (?,?,'Standard','SHOP-1',1200,0,1)", (variant, variant))
            if "--shopping" in sys.argv:
                server.adjust_stock(db, variant, 12, "Manual checkout fixture")
                db.execute("INSERT INTO costs VALUES(?,400)", (variant,))
            permit = Permit(
                variant, "Puzzles", digest(candidate(db, variant)), "SELLER-1", "B000000001", "Sky puzzle"
            )
        server.MCF = Service(replace(server.MCF_CONFIG, approvals={variant: permit}), server.connect)
        with server.StorefrontServer(("127.0.0.1", port), server.Handler) as http:
            print(f"Mock-only demo at http://127.0.0.1:{port}/admin?section=mcf", flush=True)
            http.serve_forever()


if __name__ == "__main__":
    main()
