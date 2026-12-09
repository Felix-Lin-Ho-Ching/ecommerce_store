"""Verify defensive response contracts with synthetic data on an ephemeral loopback server."""

import base64
from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
import importlib
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from PIL import Image, PngImagePlugin


ROOT = Path(__file__).resolve().parents[1]
ENV = (
    'ADMIN_EMAIL', 'ADMIN_PASSWORD', 'DRIVER_EMAIL', 'DRIVER_PASSWORD', 'DRIVER_ACCOUNTS_JSON',
    'STRIPE_SECRET_KEY', 'STRIPE_WEBHOOK_SECRET', 'PUBLIC_URL', 'LOCAL_POSTCODES',
    'FOAMFIELD_LEGACY_DATABASE_MODE',
)
EMAIL = 'violet.example@customer.test'
PASSWORD = 'fixture-' + secrets.token_hex(16)
REQUEST_DETAIL = 'Fictional request from Violet Example'
ORDER_PRIVATE = {
    'name': 'Violet Example', 'email': EMAIL, 'address': '9 Imaginary Lane, Example Bay',
    'proof': 'Synthetic delivery note for Violet', 'carrier': 'Fictional Carrier, reference SAMPLE123',
    'return_reason': 'Synthetic return note for Violet', 'intent': 'synthetic payment reference',
}
HISTORY_PRIVATE = 'Synthetic internal history note'


class SecurityChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = Path(cls.enterClassContext(TemporaryDirectory(prefix='foamfield-security-')))
        cls.directory = directory
        cls.env = {key: value for key, value in os.environ.items() if key.upper() not in ENV}
        cls.env.update(DEMO_MODE='1', DATABASE_PATH=str(directory / 'demo.sqlite3'))
        cls.credential_markers = {
            'ADMIN_EMAIL': 'configured-staff@fixture.test', 'ADMIN_PASSWORD': secrets.token_hex(18),
            'STRIPE_SECRET_KEY': secrets.token_hex(19), 'STRIPE_WEBHOOK_SECRET': secrets.token_hex(20),
        }
        with patch.dict(os.environ, cls.env | cls.credential_markers, clear=True):
            cls.app = importlib.import_module('server')
        public = directory / 'public'
        shutil.copytree(ROOT / 'public', public)
        cls.private_file_marker = secrets.token_hex(16)
        for filename in ('privacy-draft.html', 'private-export.csv', 'private-config.json'):
            (public / filename).write_text(cls.private_file_marker, encoding='utf-8')
        cls.enterClassContext(patch.object(cls.app, 'PUBLIC', public))
        server = cls.enterClassContext(cls.app.StorefrontServer(('127.0.0.1', 0), cls.app.Handler))
        cls.port = server.server_port
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(server.shutdown)

    def request(self, path, data=None, *, cookie=None, method=None, headers=None):
        headers = dict(headers or {})
        if cookie:
            headers['Cookie'] = cookie
        if data is not None:
            headers['Content-Type'] = 'application/json'
        body = json.dumps(data) if data is not None else None
        method = method or ('POST' if data is not None else 'GET')
        with closing(HTTPConnection('127.0.0.1', self.port, timeout=5)) as conn:
            conn.request(method, path, body, headers)
            response = conn.getresponse()
            return response.status, {key.lower(): value for key, value in response.getheaders()}, response.read()

    def sign_in(self, email='dispatch@foamfield.test', password='demo-dispatch', *, signup=False, headers=None):
        status, response_headers, body = self.request('/api/signup' if signup else '/api/login',
                                                     {'email': email, 'password': password}, headers=headers)
        self.assertEqual(status, 200, body)
        return response_headers['set-cookie']

    def assert_absent(self, body, values):
        for value in values:
            self.assertFalse(value.encode() in body, 'Response or log contained a synthetic private marker')

    def test_only_reviewed_files_are_published(self):
        for path in ('/privacy-draft.html', '/private-export.csv', '/private-config.json', '/requirements.txt',
                     '/server.py', '/templates/panel.html', '/.git/config', '/work/demo.sqlite3'):
            with self.subTest(path=path):
                status, _, body = self.request(path)
                self.assertEqual(status, 404)
                self.assert_absent(body, [self.private_file_marker])
        self.assertEqual(self.request('/app.js')[0], 200)

    def test_public_pages_have_privacy_headers_and_no_configured_credentials(self):
        for path in ('/', '/admin', '/collections', '/tracking?token=fixture', '/confirmation?token=fixture',
                     '/?demo=fixture', '/shop.html?token=fixture'):
            with self.subTest(path=path):
                status, headers, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertEqual(headers['cache-control'], 'no-store')
                self.assertEqual(headers['referrer-policy'], 'no-referrer')
                self.assertEqual(headers['x-content-type-options'], 'nosniff')
                self.assertIn("default-src 'self'", headers['content-security-policy'])
                self.assertIn("frame-ancestors 'none'", headers['content-security-policy'])
                self.assert_absent(body, self.credential_markers.values())
        for path in ('/app.js', '/admin.js', '/shop.js', '/api/catalog', '/api/me', '/api/locations'):
            status, _, body = self.request(path)
            self.assertEqual(status, 200)
            self.assert_absent(body, self.credential_markers.values())
        with closing(self.app.connect()) as db:
            self.assertIsNone(db.execute('SELECT id FROM users WHERE email=?',
                                         (self.credential_markers['ADMIN_EMAIL'],)).fetchone())

    def test_submissions_and_account_data_are_private(self):
        cookie = self.sign_in(EMAIL, PASSWORD, signup=True).split(';', 1)[0]
        for kind in ('support', 'register', 'workshop', 'host', 'dealer', 'affiliate', 'warranty', 'subscribe'):
            with self.subTest(kind=kind):
                status, _, body = self.request('/api/' + kind, {'email': EMAIL, 'detail': REQUEST_DETAIL})
                self.assertEqual(status, 200)
                self.assertEqual(set(json.loads(body)), {'ok' if kind == 'subscribe' else 'id'})
                self.assert_absent(body, (EMAIL, REQUEST_DETAIL))
        with closing(self.app.connect()) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM requests WHERE email=? AND detail=?',
                                        (EMAIL, REQUEST_DETAIL)).fetchone()[0], 7)
            self.assertEqual(db.execute('SELECT count(*) FROM subscriptions WHERE email=?', (EMAIL,)).fetchone()[0], 1)
            user = db.execute('SELECT salt,hash FROM users WHERE email=?', (EMAIL,)).fetchone()
            self.assertEqual(user['hash'], self.app.password_hash(PASSWORD, user['salt']))
        for path, expected in (('/api/admin-directory', 403), ('/api/orders', 401), ('/api/catalog', 200),
                               ('/api/locations', 200), ('/api/me', 200), ('/api/manage-catalog', 403)):
            status, headers, body = self.request(path)
            self.assertEqual(status, expected, path)
            self.assertEqual(headers['cache-control'], 'no-store')
            self.assert_absent(body, (EMAIL, PASSWORD, REQUEST_DETAIL, user['hash']))
        status, _, body = self.request('/api/me', cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(set(json.loads(body)['user']), {'id', 'email', 'role'})
        self.assert_absent(body, (PASSWORD, user['hash']))
        for role_cookie, exposes_requests in ((cookie, False), (self.sign_in().split(';', 1)[0], True)):
            status, _, body = self.request('/api/orders', cookie=role_cookie)
            self.assertEqual(status, 200)
            self.assertEqual(len(json.loads(body)['requests']), 7 if exposes_requests else 0)
            self.assertEqual(REQUEST_DETAIL.encode() in body, exposes_requests)

    def test_tracking_discloses_notes_only_to_the_account_owner(self):
        owner_email = 'tracking-owner@fixture.test'
        owner = self.sign_in(owner_email, PASSWORD, signup=True).split(';', 1)[0]
        unrelated = self.sign_in('other-owner@fixture.test', PASSWORD, signup=True).split(';', 1)[0]
        order_token, guest_token = self.app.token(), self.app.token()
        with closing(self.app.connect()) as db, db:
            owner_id = db.execute('SELECT id FROM users WHERE email=?', (owner_email,)).fetchone()[0]
            for order_id, token, account_id, reason in (
                ('FF-FIXTURE-OWNER', order_token, owner_id, ORDER_PRIVATE['return_reason']),
                ('FF-FIXTURE-GUEST', guest_token, None, None),
            ):
                db.execute('''INSERT INTO orders(id,tracking,customer_id,email,name,address,postcode,method,items,
                              subtotal,shipping,total,payment,state,proof,carrier,return_reason,intent)
                              VALUES (?,?,?,?,?,?,?,'parcel','[]',500,0,500,'paid','delivered',?,?,?,?)''',
                           (order_id, token, account_id, ORDER_PRIVATE['email'], ORDER_PRIVATE['name'],
                            ORDER_PRIVATE['address'], '2000', ORDER_PRIVATE['proof'], ORDER_PRIVATE['carrier'],
                            reason, ORDER_PRIVATE['intent']))
                db.execute('INSERT INTO records(order_id,event,detail) VALUES (?,?,?)',
                           (order_id, 'Delivered', HISTORY_PRIVATE))
        for token, cookie, return_requested in ((order_token, None, True), (order_token, unrelated, True),
                                                 (guest_token, owner, False)):
            status, headers, body = self.request('/api/track?' + urlencode({'token': token}), cookie=cookie)
            self.assertEqual(status, 200)
            self.assertEqual(headers['cache-control'], 'no-store')
            self.assert_absent(body, [*ORDER_PRIVATE.values(), HISTORY_PRIVATE, token])
            order = json.loads(body)
            self.assertEqual(set(order), {'id', 'items', 'subtotal', 'shipping', 'total', 'payment', 'state',
                                           'method', 'created', 'discount', 'refunded', 'restocked', 'history',
                                           'return_requested'})
            self.assertEqual(order['state'], 'delivered')
            self.assertEqual(order['return_requested'], return_requested)
            self.assertEqual(set(order['history'][0]), {'event', 'created'})
        status, _, body = self.request('/api/track?' + urlencode({'token': order_token}), cookie=owner)
        self.assertEqual(status, 200)
        for key in ('proof', 'carrier', 'return_reason'):
            self.assertEqual(json.loads(body)[key], ORDER_PRIVATE[key])
        self.assertEqual(self.request('/api/track?token=unknown-fixture')[0], 404)

    def test_session_cookie_attributes_and_logout(self):
        for base_url, secure in (('', False), ('https://preview.fixture.test', True)):
            with self.subTest(secure=secure), patch.object(self.app, 'BASE', base_url):
                header = self.sign_in(headers={'X-Forwarded-Proto': 'https'})
                cookie, *attributes = header.split('; ')
                expected = {'HttpOnly', 'SameSite=Lax', 'Path=/'}
                if secure:
                    expected.add('Secure')
                self.assertEqual(set(attributes), expected | {'Max-Age=86400'})
                status, headers, _ = self.request('/api/logout', {}, cookie=cookie)
                self.assertEqual(status, 200)
                self.assertEqual(set(headers['set-cookie'].split('; ')[1:]), expected | {'Max-Age=0'})
                self.assertIsNone(json.loads(self.request('/api/me', cookie=cookie)[2])['user'])

    def test_errors_and_logs_omit_private_markers(self):
        marker = 'synthetic-error-detail-' + secrets.token_hex(8)
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream), self.assertLogs(level='ERROR') as logs:
            with patch.object(self.app, 'render_public_html', side_effect=RuntimeError(marker)):
                status, headers, body = self.request('/tracking?' + urlencode({'token': marker}))
            self.assertEqual(status, 500)
            self.assertEqual(json.loads(body), {'error': 'Something went wrong. Please try again.'})
            self.assertIn('FoamField', headers['server'])
            self.assertNotIn('Python', headers['server'])
            protocol_status, _, protocol_body = self.request('/?fixture=' + marker, method='OPTIONS')
            invalid_status, _, invalid_body = self.request('/api/login', {'email': 'invalid', 'password': PASSWORD})
            self.assertEqual((protocol_status, invalid_status), (501, 400))
            self.assert_absent(protocol_body + invalid_body, (marker, PASSWORD, 'Traceback'))
        self.assertEqual(logs.output, ['ERROR:root:Storefront request failed.'])
        self.assert_absent(stream.getvalue().encode(), (marker, PASSWORD, 'Traceback'))

    def test_uploads_serve_normalized_images_and_keep_archived_images_private(self):
        original = io.BytesIO()
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text('Author', EMAIL)
        Image.new('RGB', (1300, 10), 'white').save(original, format='PNG', pnginfo=metadata)
        photo = base64.b64encode(original.getvalue()).decode()
        admin = self.sign_in().split(';', 1)[0]
        invalid = base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg"/>').decode()
        payload = {'id': 'commander', 'action': 'add', 'label': 'Synthetic test photo'}
        self.assertEqual(self.request('/api/manage-gallery', {**payload, 'photo': photo})[0], 403)
        self.assertEqual(self.request('/api/manage-gallery', {**payload, 'photo': invalid}, cookie=admin)[0], 400)
        self.assertEqual(self.request('/api/manage-gallery', {**payload, 'photo': photo}, cookie=admin)[0], 200)
        with closing(self.app.connect()) as db, db:
            gallery = db.execute('SELECT id,photo FROM gallery WHERE label=?', (payload['label'],)).fetchone()
            private_gallery_id = self.app.token()
            product_photo_path = '/product-photos/private-fixture/review.webp'
            db.execute('''INSERT INTO products(id,name,category,series,price,image,description,feature,active,photo)
                          VALUES ('private-fixture','Archived fixture','Blasters','Sample',500,?,'Fixture','Fixture',0,?)''',
                       (product_photo_path, gallery['photo']))
            db.execute('INSERT INTO gallery VALUES (?,?,?,?)',
                       (private_gallery_id, 'private-fixture', 'Synthetic archived photo', gallery['photo']))
        status, headers, body = self.request(f'/gallery-photos/{gallery["id"]}.webp')
        self.assertEqual(status, 200)
        self.assertEqual(headers['content-type'], 'image/webp')
        self.assertEqual(headers['x-content-type-options'], 'nosniff')
        with Image.open(io.BytesIO(body)) as image:
            self.assertEqual(image.format, 'WEBP')
            self.assertEqual(image.width, 1200)
            self.assertTrue({'exif', 'xmp', 'icc_profile'}.isdisjoint(image.info))
        self.assert_absent(body, (EMAIL,))
        for path in (product_photo_path, f'/gallery-photos/{private_gallery_id}.webp'):
            self.assertEqual(self.request(path)[0], 404)
            status, headers, _ = self.request(path, cookie=admin)
            self.assertEqual(status, 200)
            self.assertEqual(headers['cache-control'], 'no-store')

    def test_database_mode_marker_and_legacy_opt_in(self):
        def import_demo(path, **settings):
            env = self.env | {'DATABASE_PATH': str(path)} | settings
            return subprocess.run([sys.executable, '-c', 'import server'], cwd=ROOT, env=env,
                                  capture_output=True, text=True, timeout=10)

        with closing(self.app.connect()) as db:
            self.assertEqual(db.execute('SELECT mode FROM instance_mode WHERE id=1').fetchone()[0], 'demo')
        db_path = self.directory / 'isolated-mode-fixture.sqlite3'
        with closing(sqlite3.connect(db_path)) as db, db:
            db.executescript("CREATE TABLE instance_mode(id, mode); INSERT INTO instance_mode VALUES(1, 'live');")
        wrong_mode = import_demo(db_path, FOAMFIELD_LEGACY_DATABASE_MODE='demo')
        self.assertEqual(wrong_mode.returncode, 1)
        self.assertIn('Database mode does not match', wrong_mode.stderr)
        with closing(sqlite3.connect(db_path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM sqlite_schema WHERE name = ?', ('users',)).fetchone()[0], 0)
        legacy_path = self.directory / 'isolated-legacy-fixture.sqlite3'
        with closing(sqlite3.connect(legacy_path)) as db, db:
            db.executescript("CREATE TABLE subscriptions(email TEXT PRIMARY KEY); INSERT INTO subscriptions VALUES('legacy@fixture.test');")
        unclassified = import_demo(legacy_path)
        self.assertEqual(unclassified.returncode, 1)
        self.assertIn('Legacy database has no mode marker', unclassified.stderr)
        classified = import_demo(legacy_path, FOAMFIELD_LEGACY_DATABASE_MODE='demo')
        self.assertEqual(classified.returncode, 0, classified.stderr)
        self.assertEqual(import_demo(legacy_path).returncode, 0)
        with closing(sqlite3.connect(legacy_path)) as db:
            self.assertEqual(db.execute('SELECT mode FROM instance_mode WHERE id=1').fetchone()[0], 'demo')
            self.assertEqual(db.execute('SELECT email FROM subscriptions').fetchone()[0], 'legacy@fixture.test')


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
    unittest.main(verbosity=2)
