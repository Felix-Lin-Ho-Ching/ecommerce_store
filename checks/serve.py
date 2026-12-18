"""Run the real storefront on loopback with a fresh database for browser checks."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


if __name__ == '__main__':
    for name in list(os.environ):
        if name.upper().startswith('MCF_'):
            os.environ.pop(name)
    for name in (
        'ADMIN_EMAIL', 'ADMIN_PASSWORD', 'DRIVER_EMAIL', 'DRIVER_PASSWORD',
        'DRIVER_ACCOUNTS_JSON', 'LOCAL_POSTCODES', 'PUBLIC_URL',
        'STRIPE_SECRET_KEY', 'STRIPE_WEBHOOK_SECRET',
        'FOAMFIELD_DEMO_CLEANUP_INTERVAL_SECONDS', 'FOAMFIELD_DEMO_SUPPORT_RETENTION_DAYS',
        'FOAMFIELD_DEMO_NEWSLETTER_RETENTION_DAYS',
    ):
        os.environ.pop(name, None)

    with TemporaryDirectory(prefix='foamfield-qa-') as directory:
        os.environ['DEMO_MODE'] = '1'
        os.environ['DEMO_SAMPLE_CATALOG'] = '1'
        os.environ['STORE_MARKET'] = 'AU'
        os.environ['DATABASE_PATH'] = str(Path(directory) / 'demo.sqlite3')

        from server import Handler, StorefrontServer

        port = int(os.environ['FOAMFIELD_QA_PORT'])
        with StorefrontServer(('127.0.0.1', port), Handler) as server:
            server.serve_forever()
