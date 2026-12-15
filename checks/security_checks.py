"""Verify defensive response contracts with synthetic data on an ephemeral loopback server."""

import base64
import importlib.util
import io
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import time
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import ModuleType
from unittest.mock import patch
from urllib.parse import urlencode

from PIL import Image, PngImagePlugin

ROOT = Path(__file__).resolve().parents[1]
ENV = (
    'ADMIN_EMAIL', 'ADMIN_PASSWORD', 'DRIVER_EMAIL', 'DRIVER_PASSWORD', 'DRIVER_ACCOUNTS_JSON',
    'STRIPE_SECRET_KEY', 'STRIPE_WEBHOOK_SECRET', 'PUBLIC_URL', 'LOCAL_POSTCODES',
    'FOAMFIELD_LEGACY_DATABASE_MODE', 'STAFF_TOTP_KEYS_JSON', 'STAFF_MFA_REQUIRED', 'SHIPPO_TOKEN',
    'SHIPPO_LIVE', 'OFFSITE_BACKUP_DIR', 'STORE_ALERT_EMAIL', 'STORE_MONITORING', 'MAIL_EVENTS_KEY',
    'FOAMFIELD_DEMO_CLEANUP_INTERVAL_SECONDS', 'FOAMFIELD_DEMO_SUPPORT_RETENTION_DAYS',
    'FOAMFIELD_DEMO_NEWSLETTER_RETENTION_DAYS',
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


class StorefrontFixture(unittest.TestCase):
    directory: Path
    env: dict[str, str]
    credential_markers: dict[str, str]
    app: ModuleType
    private_file_marker: str
    port: int

    @classmethod
    def setUpClass(cls):
        directory = Path(cls.enterClassContext(TemporaryDirectory(prefix='foamfield-security-')))
        cls.directory = directory
        cls.env = {key: value for key, value in os.environ.items()
                   if key.upper() not in ENV and not key.upper().startswith('MCF_')}
        cls.env.update(STORE_MARKET=getattr(cls,'market','AU'), DEMO_MODE='1', DEMO_SAMPLE_CATALOG='1',
                       DATABASE_PATH=str(directory / 'demo.sqlite3'))
        cls.credential_markers = {
            'ADMIN_EMAIL': 'configured-staff@fixture.test', 'ADMIN_PASSWORD': secrets.token_hex(18),
            'STRIPE_SECRET_KEY': secrets.token_hex(19), 'STRIPE_WEBHOOK_SECRET': secrets.token_hex(20),
        }
        # Each suite loads a fresh server bound to its own synthetic database.
        spec = importlib.util.spec_from_file_location('storefront_fixture', ROOT / 'server.py')
        if not spec or not spec.loader:
            raise RuntimeError('Cannot load the storefront fixture.')
        cls.app = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, cls.env | cls.credential_markers, clear=True):
            spec.loader.exec_module(cls.app)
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
        data = {'email': email, 'password': password}
        if signup:
            data['invite'] = self.app.issue_demo_invite(email)
        status, response_headers, body = self.request('/api/signup' if signup else '/api/login', data, headers=headers)
        self.assertEqual(status, 200, body)
        return response_headers['set-cookie']

    def import_demo(self, path, *, root=ROOT, **settings):
        env = self.env | {'DATABASE_PATH': str(path)} | settings
        return subprocess.run([sys.executable, '-c', 'import server'], cwd=root, env=env,
                              capture_output=True, check=False, text=True, timeout=10)

    def assert_absent(self, body, values):
        for value in values:
            self.assertFalse(value.encode() in body, 'Response or log contained a synthetic private marker')


class SecurityChecks(StorefrontFixture):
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

    def test_public_signup_and_failed_login_omit_registration_state(self):
        registered = 'registered@fixture.test'
        self.sign_in(registered, PASSWORD, signup=True)
        addresses = (registered, 'unregistered@fixture.test', 'dispatch@foamfield.test', 'driver@foamfield.test')
        cases: tuple[tuple[str, dict[str, str], int, str], ...] = (
            ('/api/signup', {}, 403, 'A valid private demo invitation is required.'),
            ('/api/signup', {'invite': self.app.token()}, 403, 'A valid private demo invitation is required.'),
            ('/api/login', {}, 401, 'Incorrect email or password.'),
        )
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            for route, fields, expected_status, expected_message in cases:
                responses = []
                for email in addresses:
                    status, headers, body = self.request(route, {'email': email, 'password': PASSWORD + 'x', **fields})
                    self.assertEqual(status, expected_status)
                    self.assertEqual(json.loads(body), {'error': expected_message})
                    self.assertNotIn('set-cookie', headers)
                    self.assertNotIn('location', headers)
                    self.assertEqual(headers['cache-control'], 'no-store')
                    self.assert_absent(body, (*addresses, PASSWORD, *fields.values()))
                    responses.append(({key: value for key, value in headers.items() if key != 'date'}, body))
                self.assertTrue(all(response == responses[0] for response in responses[1:]))
        self.assert_absent(stream.getvalue().encode(), (*addresses, PASSWORD))

    def test_local_demo_invitation_is_private_bound_and_single_use(self):
        address = 'invited@fixture.test'
        command = [sys.executable, '-m', 'checks.demo_invite', address]
        refused = subprocess.run(command, cwd=ROOT, env=self.env | {'DEMO_MODE': '0'}, capture_output=True, check=False,
                                 text=True, timeout=10)
        self.assertEqual(refused.returncode, 2)
        self.assertIn('only in demo mode', refused.stderr)
        issued = subprocess.run(command, cwd=ROOT, env=self.env, capture_output=True, check=False, text=True, timeout=10)
        self.assertEqual(issued.returncode, 0, issued.stderr)
        invite = issued.stdout.strip()
        self.assertIsNotNone(self.app.TOKEN_PATTERN.fullmatch(invite))
        with closing(self.app.connect()) as db:
            stored = db.execute('SELECT verifier,expires FROM signup_invites WHERE email=?', (address,)).fetchone()
            self.assertEqual(stored['verifier'], self.app.token_verifier(invite))
            self.assertNotEqual(stored['verifier'], invite)
            expires = stored['expires']
        signup = {'email': address, 'password': PASSWORD, 'invite': invite}
        wrong_address = self.request('/api/signup', {**signup, 'email': 'another@fixture.test'})
        self.assertEqual(wrong_address[0], 403)
        self.assertNotIn('set-cookie', wrong_address[1])
        with patch.object(self.app, 'DEMO', False):
            self.assertEqual(self.request('/api/signup', signup)[0], 403)
        with patch.object(self.app, 'time') as clock:
            clock.time.return_value = expires
            self.assertEqual(self.request('/api/signup', signup)[0], 403)
        new_invite = self.app.issue_demo_invite(address)
        self.assertEqual(self.request('/api/signup', signup)[0], 403)
        signup['invite'] = new_invite
        status, headers, body = self.request('/api/signup', signup)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {'role': 'customer'})
        self.assert_absent(body, (address, PASSWORD, new_invite))
        self.assertIn('set-cookie', headers)
        self.assertEqual(self.request('/api/signup', signup)[0], 403)
        with closing(self.app.connect()) as db:
            self.assertIsNone(db.execute('SELECT 1 FROM signup_invites WHERE email=?', (address,)).fetchone())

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
                db.execute('INSERT INTO order_discounts VALUES (?,?,?)', (order_id, 'PRIVATE-FIXTURE', 50))
        for token, cookie, return_requested in ((order_token, None, True), (order_token, unrelated, True),
                                                 (guest_token, owner, False)):
            status, headers, body = self.request('/api/track?' + urlencode({'token': token}), cookie=cookie)
            self.assertEqual(status, 200)
            self.assertEqual(headers['cache-control'], 'no-store')
            self.assert_absent(body, [*ORDER_PRIVATE.values(), HISTORY_PRIVATE, token, 'PRIVATE-FIXTURE'])
            order = json.loads(body)
            self.assertEqual(order['discount'], {'amount': 50})
            self.assertEqual(set(order), {'id', 'items', 'subtotal', 'shipping', 'total', 'payment', 'state',
                                           'method', 'created', 'discount', 'refunded', 'restocked', 'history',
                                           'return_requested'})
            self.assertEqual(order['state'], 'delivered')
            self.assertEqual(order['return_requested'], return_requested)
            self.assertEqual(set(order['history'][0]), {'event', 'created'})
        status, _, body = self.request('/api/track?' + urlencode({'token': order_token}), cookie=owner)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)['discount']['code'], 'PRIVATE-FIXTURE')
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

    def test_session_expiry_boundary_and_cleanup(self):
        now = int(self.app.time.time())
        with patch.object(self.app, 'time') as clock:
            clock.time.return_value = now
            cookie = self.sign_in().split(';', 1)[0]
            raw = cookie.removeprefix('ff_sess=')
            verifier = self.app.token_verifier(raw)
            expiry = now + self.app.SESSION_TTL
            with closing(self.app.connect()) as db:
                self.assertIsNone(db.execute('SELECT 1 FROM sessions WHERE id=?', (raw,)).fetchone())
                self.assertEqual(db.execute('SELECT expires FROM sessions WHERE id=?', (verifier,)).fetchone()[0], expiry)
            clock.time.return_value = expiry - 1
            self.assertEqual(self.request('/api/admin-directory', cookie=cookie)[0], 200)
            self.assertIsNone(json.loads(self.request('/api/me', cookie='ff_sess=' + verifier)[2])['user'])
            clock.time.return_value = expiry
            self.assertEqual(self.request('/api/admin-directory', cookie=cookie)[0], 403)
            self.assertEqual(json.loads(self.request('/api/me', cookie=cookie)[2]), {'user': None})
            self.sign_in()
            with closing(self.app.connect()) as db:
                self.assertIsNone(db.execute('SELECT 1 FROM sessions WHERE id=?', (verifier,)).fetchone())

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
        variant = {'id': ['commander'], 'product_id': 'commander', 'label': 'Standard',
                   'sku': 'FF-COMMANDER', 'price': 2495, 'active': True}
        self.assertEqual(self.request('/api/manage-variant', variant, cookie=admin)[0], 400)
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
        unreviewed = self.app.PUBLIC / 'private-fixture-packaging.webp'
        unreviewed.write_bytes(body)
        status, _, data = self.request('/api/manage-catalog', cookie=admin)
        self.assertEqual(status, 200)
        self.assert_absent(data, (unreviewed.name,))
        self.assertEqual(self.request('/' + unreviewed.name)[0], 404)

    def test_database_mode_marker_and_legacy_opt_in(self):
        with closing(self.app.connect()) as db:
            self.assertEqual(db.execute('SELECT mode FROM instance_mode WHERE id=1').fetchone()[0], 'demo')
        db_path = self.directory / 'isolated-mode-fixture.sqlite3'
        with closing(sqlite3.connect(db_path)) as db, db:
            db.executescript("CREATE TABLE instance_mode(id, mode); INSERT INTO instance_mode VALUES(1, 'live');")
        wrong_mode = self.import_demo(db_path, FOAMFIELD_LEGACY_DATABASE_MODE='demo')
        self.assertEqual(wrong_mode.returncode, 1)
        self.assertIn('Database mode does not match', wrong_mode.stderr)
        with closing(sqlite3.connect(db_path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM sqlite_schema WHERE name = ?', ('users',)).fetchone()[0], 0)
        legacy_path = self.directory / 'isolated-legacy-fixture.sqlite3'
        with closing(sqlite3.connect(legacy_path)) as db, db:
            db.executescript("CREATE TABLE subscriptions(email TEXT PRIMARY KEY); INSERT INTO subscriptions VALUES('legacy@fixture.test');")
        unclassified = self.import_demo(legacy_path)
        self.assertEqual(unclassified.returncode, 1)
        self.assertIn('Legacy database has no mode marker', unclassified.stderr)
        classified = self.import_demo(legacy_path, FOAMFIELD_LEGACY_DATABASE_MODE='demo')
        self.assertEqual(classified.returncode, 0, classified.stderr)
        with closing(sqlite3.connect(legacy_path)) as db, db:
            db.execute("UPDATE products SET image='/commander.webp',description='Staff-edited copy' WHERE id='commander'")
            db.execute("UPDATE products SET image='/product-photos/eaglepoint/edited.webp' WHERE id='eaglepoint'")
        self.assertEqual(self.import_demo(legacy_path).returncode, 0)
        with closing(sqlite3.connect(legacy_path)) as db:
            self.assertEqual(db.execute('SELECT mode FROM instance_mode WHERE id=1').fetchone()[0], 'demo')
            self.assertEqual(db.execute('SELECT email FROM subscriptions').fetchone()[0], 'legacy@fixture.test')
            self.assertEqual(db.execute("SELECT image,description FROM products WHERE id='commander'").fetchone(),
                             ('/commander-hasbro.webp', 'Staff-edited copy'))
            self.assertEqual(db.execute("SELECT image FROM products WHERE id='eaglepoint'").fetchone()[0],
                             '/product-photos/eaglepoint/edited.webp')

    def test_startup_migrates_active_legacy_sessions_and_prunes_expired_rows(self):
        path = self.directory / 'legacy-sessions.sqlite3'
        self.assertEqual(self.import_demo(path).returncode, 0)
        active, expired = self.app.token(), self.app.token()
        now = int(self.app.time.time())
        with closing(sqlite3.connect(path)) as db, db:
            user_id = db.execute("SELECT id FROM users WHERE role='admin'").fetchone()[0]
            db.executemany('INSERT INTO sessions VALUES (?,?,?)',
                           ((active, user_id, now + 300), (expired, user_id, now - 1)))
            db.execute('INSERT INTO signup_invites VALUES (?,?,?)', ('expired@fixture.test', 'fixture', now - 1))
        self.assertEqual(self.import_demo(path).returncode, 0)
        self.assertEqual(self.import_demo(path).returncode, 0)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute('SELECT id FROM sessions').fetchall(), [(self.app.token_verifier(active),)])
            self.assertEqual(db.execute('SELECT count(*) FROM signup_invites').fetchone()[0], 0)
        with patch.object(self.app, 'DB_PATH', path):
            self.assertEqual(self.request('/api/admin-directory', cookie='ff_sess=' + active)[0], 200)
            self.assertEqual(self.request('/api/admin-directory', cookie='ff_sess=' + expired)[0], 403)

    def test_demo_backup_isolation_and_public_file_denial(self):
        directory = self.directory / 'backup-fixtures'
        directory.mkdir()
        demo_backup = directory / 'demo.snapshot.sqlite3'
        separate_demo = directory / 'separate.sqlite3'
        live_source = directory / 'live-fixture.sqlite3'
        live_backup = directory / 'live.snapshot.sqlite3'
        email = 'backup-marker@fixture.test'
        self.assertEqual(self.request('/api/subscribe', {'email': email})[0], 200)
        with closing(self.app.connect()) as source, closing(sqlite3.connect(demo_backup)) as backup:
            source.backup(backup)
        self.assertEqual(self.import_demo(separate_demo).returncode, 0)
        with closing(sqlite3.connect(demo_backup)) as db, closing(sqlite3.connect(separate_demo)) as fresh:
            self.assertEqual(db.execute('SELECT mode FROM instance_mode').fetchone()[0], 'demo')
            self.assertEqual(db.execute('SELECT email FROM subscriptions WHERE email=?', (email,)).fetchone()[0], email)
            self.assertIsNone(fresh.execute('SELECT 1 FROM subscriptions WHERE email=?', (email,)).fetchone())
        with closing(sqlite3.connect(live_source)) as source, closing(sqlite3.connect(live_backup)) as backup:
            source.executescript("CREATE TABLE instance_mode(id,mode); INSERT INTO instance_mode VALUES (1,'live');")
            source.backup(backup)
        rejected = self.import_demo(live_backup)
        self.assertEqual(rejected.returncode, 1)
        self.assertIn('Database mode does not match', rejected.stderr)
        with closing(sqlite3.connect(live_backup)) as db:
            self.assertEqual(db.execute('SELECT name FROM sqlite_schema WHERE type=\'table\'').fetchall(), [('instance_mode',)])
        misplaced = self.app.PUBLIC / demo_backup.name
        shutil.copyfile(demo_backup, misplaced)
        status, _, body = self.request('/' + misplaced.name)
        self.assertEqual(status, 404)
        self.assert_absent(body, (email,))
        for filename in ('server.py', 'auth.py', 'catalog.json'):
            shutil.copyfile(ROOT / filename, self.directory / filename)
        for folder in ('mcf', 'cms', 'templates', 'store'):
            shutil.copytree(ROOT / folder, self.directory / folder)
        public_database = self.app.PUBLIC / 'new-demo.sqlite3'
        rejected = self.import_demo(public_database, root=self.directory)
        self.assertEqual(rejected.returncode, 1)
        self.assertIn('outside the public directory', rejected.stderr)
        self.assertFalse(public_database.exists())

    def test_demo_cleanup_keeps_new_and_unrelated_records_across_repeated_runs(self):
        path = self.directory / 'retention-boundaries.sqlite3'
        self.assertEqual(self.import_demo(path).returncode, 0)
        now = int(time.time())
        support_cutoff = now - self.app.SUPPORT_RETENTION
        newsletter_cutoff = now - self.app.NEWSLETTER_RETENTION
        cases = (('before', -1), ('equal', 0), ('after', 1))
        with patch.object(self.app, 'DB_PATH', path), closing(self.app.connect()) as db:
            self.assertEqual(db.execute('PRAGMA secure_delete').fetchone()[0], 1)
            with db:
                for label, offset in cases:
                    email = label + '@retention.fixture.test'
                    db.execute('INSERT INTO sessions VALUES (?,?,?)', (label, 1, now + offset))
                    db.execute('INSERT INTO signup_invites VALUES (?,?,?)', (email, label, now + offset))
                    db.execute('INSERT INTO subscriptions VALUES (?,?)', (email, newsletter_cutoff + offset))
                    db.execute("INSERT INTO requests VALUES (?,'support',?,?,datetime(?,'unixepoch'))",
                               (label, email, REQUEST_DETAIL, support_cutoff + offset))
                    db.execute('INSERT INTO request_updates VALUES (?,?)',
                               (label, 'Closed' if offset == 0 else 'In review'))
                db.execute("INSERT INTO requests VALUES ('warranty','warranty',?,?,datetime(?,'unixepoch'))",
                           (EMAIL, REQUEST_DETAIL, support_cutoff - 1))
                db.execute("INSERT INTO request_updates VALUES ('warranty','Closed')")

            for _ in range(2):
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    self.app.cleanup_demo_data(db, now)
                for table, column, expected in (
                    ('sessions', 'id', ['after']),
                    ('signup_invites', 'email', ['after@retention.fixture.test']),
                    ('subscriptions', 'email', ['after@retention.fixture.test']),
                    ('requests', 'id', ['after', 'warranty']),
                    ('request_updates', 'id', ['after', 'warranty']),
                ):
                    self.assertEqual([row[0] for row in db.execute(f'SELECT {column} FROM {table} ORDER BY 1')], expected)
            with db:
                db.execute('BEGIN IMMEDIATE')
                self.app.cleanup_demo_data(db, now + 1)
            self.assertEqual([row[0] for row in db.execute('SELECT id FROM requests')], ['warranty'])
            self.assertEqual([row[0] for row in db.execute('SELECT id FROM request_updates')], ['warranty'])

    def test_demo_cleanup_rolls_back_and_refuses_a_live_database_marker(self):
        path = self.directory / 'retention-rollback.sqlite3'
        self.assertEqual(self.import_demo(path).returncode, 0)
        now = int(time.time())
        with patch.object(self.app, 'DB_PATH', path), closing(self.app.connect()) as db:
            db.executescript("""
                INSERT INTO sessions VALUES ('fixture',1,1);
                INSERT INTO requests VALUES ('fixture','support','fixture@sample.test','Synthetic detail','2000-01-01 00:00:00');
                INSERT INTO request_updates VALUES ('fixture','Closed');
                INSERT INTO subscriptions VALUES ('fixture@sample.test',1);
                CREATE TRIGGER fail_cleanup BEFORE DELETE ON subscriptions BEGIN SELECT raise(ABORT,'fixture'); END;
            """)
            with self.assertRaises(sqlite3.IntegrityError), db:
                db.execute('BEGIN IMMEDIATE')
                self.app.cleanup_demo_data(db, now)
            with db:
                db.execute('DROP TRIGGER fail_cleanup')
                db.execute("UPDATE instance_mode SET mode='live' WHERE id=1")
            with self.assertRaisesRegex(RuntimeError, 'requires a demo database'), db:
                db.execute('BEGIN IMMEDIATE')
                self.app.cleanup_demo_data(db, now)
            for table in ('sessions', 'requests', 'request_updates', 'subscriptions'):
                self.assertEqual(db.execute(f'SELECT count(*) FROM {table}').fetchone()[0], 1)

    def test_idle_demo_cleanup_retries_and_omits_private_details_from_logs(self):
        with patch.object(self.app.sqlite3, 'connect') as connect:
            connect.return_value.execute.side_effect = sqlite3.OperationalError('Synthetic setup failure')
            with self.assertRaises(sqlite3.OperationalError):
                self.app.connect()
            connect.return_value.close.assert_called_once_with()
        path = self.directory / 'idle-cleanup.sqlite3'
        self.assertEqual(self.import_demo(path).returncode, 0)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('INSERT INTO sessions VALUES (?,?,?)', (self.app.token_verifier(self.app.token()), 1, 1))
            db.execute('INSERT INTO signup_invites VALUES (?,?,?)', (EMAIL, self.app.token_verifier(self.app.token()), 1))
            db.execute('INSERT INTO subscriptions VALUES (?,?)', (EMAIL, 1))
        cleaned = Event()
        original = self.app.cleanup_demo_data
        failed = False

        def fail_once(db, now):
            nonlocal failed
            if not failed:
                failed = True
                raise sqlite3.OperationalError(REQUEST_DETAIL)
            original(db, now)
            cleaned.set()

        stream = io.StringIO()
        with (
            patch.object(self.app, 'DB_PATH', path),
            patch.object(self.app, 'CLEANUP_INTERVAL', 1),
            patch.object(self.app, 'cleanup_demo_data', side_effect=fail_once),
            redirect_stdout(stream), redirect_stderr(stream), self.assertLogs(level='ERROR') as logs,
            self.app.StorefrontServer(('127.0.0.1', 0), self.app.Handler) as idle,
        ):
            thread = Thread(target=idle.serve_forever, kwargs={'poll_interval': 0.05})
            thread.start()
            try:
                self.assertTrue(cleaned.wait(8), 'Cleanup did not retry on an idle server')
            finally:
                idle.shutdown()
                thread.join(5)
            self.assertFalse(thread.is_alive())
        self.assertEqual(logs.output, ['ERROR:root:Demo privacy cleanup failed. It will retry on the next scheduled run.'])
        self.assert_absent(stream.getvalue().encode(), (EMAIL, REQUEST_DETAIL, 'Traceback'))
        with closing(sqlite3.connect(path)) as db:
            for table in ('sessions', 'signup_invites', 'subscriptions'):
                self.assertEqual(db.execute(f'SELECT count(*) FROM {table}').fetchone()[0], 0)

    def test_startup_applies_configured_demo_retention_and_dates_legacy_signups_once(self):
        path = self.directory / 'legacy-retention.sqlite3'
        email = 'legacy-retention@fixture.test'
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('CREATE TABLE subscriptions(email TEXT PRIMARY KEY)')
            db.execute('INSERT INTO subscriptions VALUES (?)', (email,))
        before = int(time.time())
        classified = self.import_demo(path, FOAMFIELD_LEGACY_DATABASE_MODE='demo')
        self.assertEqual(classified.returncode, 0, classified.stderr)
        with closing(sqlite3.connect(path)) as db, db:
            created = db.execute('SELECT created FROM subscriptions WHERE email=?', (email,)).fetchone()[0]
            self.assertLessEqual(before, created)
            self.assertLessEqual(created, int(time.time()))
            db.execute('UPDATE subscriptions SET created=? WHERE email=?', (created - 30, email))
            db.execute('INSERT INTO subscriptions VALUES (?,?)', ('older@fixture.test', created - 4 * 86400))
            db.execute("INSERT INTO requests VALUES ('older','support',?,?,datetime(?,'unixepoch'))",
                       (EMAIL, REQUEST_DETAIL, created - 3 * 86400))
            db.execute("INSERT INTO requests VALUES ('newer','support',?,?,datetime(?,'unixepoch'))",
                       (EMAIL, REQUEST_DETAIL, created - 86400))
        result = self.import_demo(path, FOAMFIELD_DEMO_SUPPORT_RETENTION_DAYS='2',
                                  FOAMFIELD_DEMO_NEWSLETTER_RETENTION_DAYS='4')
        self.assertEqual(result.returncode, 0, result.stderr)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute('SELECT email,created FROM subscriptions').fetchall(), [(email, created - 30)])
            self.assertEqual(db.execute('SELECT id FROM requests').fetchall(), [('newer',)])
        with (patch.object(self.app, 'SUPPORT_RETENTION', 2 * 86400),
              patch.object(self.app, 'NEWSLETTER_RETENTION', 4 * 86400)):
            status, _, payload = self.request('/api/catalog')
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(payload)['retention_days'], {'support': 2, 'newsletter': 4})

    def test_invalid_demo_retention_configuration_reports_only_the_setting_name(self):
        for key, value in (
            ('FOAMFIELD_DEMO_CLEANUP_INTERVAL_SECONDS', '0'),
            ('FOAMFIELD_DEMO_SUPPORT_RETENTION_DAYS', REQUEST_DETAIL),
            ('FOAMFIELD_DEMO_NEWSLETTER_RETENTION_DAYS', '3651'),
        ):
            with self.subTest(key=key):
                path = self.directory / 'invalid-retention.sqlite3'
                result = self.import_demo(path, **{key: value})
                self.assertEqual(result.returncode, 1)
                self.assertIn(key, result.stderr)
                self.assert_absent((result.stdout + result.stderr).encode(), (REQUEST_DETAIL, 'Traceback'))
                self.assertFalse(path.exists())

    def test_demo_contact_privacy_and_repeat_subscription_do_not_refresh_retention(self):
        email = 'demo-contact@retention.fixture.test'
        outside_demo = 'external-contact@example.com'
        marker = 'synthetic contact detail ' + secrets.token_hex(12)
        session = self.sign_in().split(';', 1)[0]
        tracking = self.app.token()
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream), self.assertNoLogs(level='INFO'):
            status, headers, body = self.request('/api/support', {'email': email, 'detail': marker})
            self.assertEqual(status, 200)
            self.assertEqual(headers['cache-control'], 'no-store')
            ticket = json.loads(body)['id']
            self.assert_absent(body, (email, marker))
            status, _, body = self.request('/api/subscribe', {'email': email})
            self.assertEqual((status, json.loads(body)), (200, {'ok': True}))
            with closing(self.app.connect()) as db, db:
                created = db.execute('SELECT created FROM subscriptions WHERE email=?', (email,)).fetchone()[0]
                db.execute('UPDATE subscriptions SET created=? WHERE email=?', (created - 10, email))
            self.assertEqual(self.request('/api/subscribe', {'email': email})[0], 200)
            for kind in ('support', 'register', 'workshop', 'host', 'dealer', 'affiliate', 'warranty', 'subscribe'):
                status, _, body = self.request('/api/' + kind, {'email': outside_demo, 'detail': marker})
                self.assertEqual(status, 400)
                self.assert_absent(body, (outside_demo, marker))
            # The demo must reject the contact field before using a database or creating an order.
            with self.assertRaisesRegex(self.app.Failure, 'fictional email'):
                self.app.checkout(None, {'email': outside_demo}, None)
            self.assertEqual(self.request('/api/track?' + urlencode({'token': tracking}), cookie=session)[0], 404)
            self.assertEqual(self.request('/api/request-status', {'id': ticket, 'status': 'Closed'}, cookie=session)[0], 200)
            with closing(self.app.connect()) as db, db:
                self.assertEqual(db.execute('SELECT created FROM subscriptions WHERE email=?', (email,)).fetchone()[0], created - 10)
                self.assertIsNone(db.execute('SELECT 1 FROM subscriptions WHERE email=?', (outside_demo,)).fetchone())
                self.assertIsNone(db.execute('SELECT 1 FROM requests WHERE email=?', (outside_demo,)).fetchone())
                db.execute("UPDATE requests SET created='2000-01-01 00:00:00' WHERE id=?", (ticket,))
                self.app.cleanup_demo_data(db, int(time.time()))
            self.assertEqual(self.request('/api/request-status', {'id': ticket, 'status': 'Closed'}, cookie=session)[0], 404)
        self.assert_absent(stream.getvalue().encode(), (email, outside_demo, marker, session, tracking, 'Traceback'))
        with closing(self.app.connect()) as db:
            self.assertIsNone(db.execute('SELECT 1 FROM request_updates WHERE id=?', (ticket,)).fetchone())

    def test_driver_receives_only_active_delivery_data_and_unknown_roles_are_denied(self):
        driver = self.sign_in('driver@foamfield.test', 'demo-driver')
        dispatcher = self.sign_in()
        tracking, refund = self.app.token(), self.app.token()
        with closing(self.app.connect()) as db, db:
            driver_id = db.execute("SELECT id FROM users WHERE role='driver'").fetchone()[0]
            for suffix, assigned, method, payment, state in (
                ('ACTIVE', driver_id, 'local', 'paid', 'assigned'),
                ('OTHER', None, 'local', 'paid', 'assigned'),
                ('DONE', driver_id, 'local', 'paid', 'delivered'),
                ('PARCEL', driver_id, 'parcel', 'paid', 'shipped'),
                ('PENDING', driver_id, 'local', 'pending', 'assigned'),
            ):
                db.execute('''INSERT INTO orders(id,tracking,assigned,method,payment,state,name,address,postcode,
                              email,items,proof,carrier,return_reason,intent,refund_id)
                              VALUES (?,?,?,?,?,?,?,?,'2000',?,?,?,?,?,?,?)''',
                           ('FF-DRIVER-' + suffix, tracking if suffix == 'ACTIVE' else self.app.token(),
                            assigned, method, payment, state, ORDER_PRIVATE['name'], ORDER_PRIVATE['address'],
                            ORDER_PRIVATE['email'], json.dumps([{'name': 'Sample', 'qty': 1, 'price': 400}]),
                            ORDER_PRIVATE['proof'], ORDER_PRIVATE['carrier'],
                            ORDER_PRIVATE['return_reason'], ORDER_PRIVATE['intent'], refund))
            db.execute("INSERT INTO records(order_id,event,detail) VALUES ('FF-DRIVER-ACTIVE','Assigned',?)",
                       (HISTORY_PRIVATE,))
        status, _, body = self.request('/api/orders', cookie=driver)
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual([order['id'] for order in data['orders']], ['FF-DRIVER-ACTIVE'])
        self.assertEqual(data['orders'][0]['address'], ORDER_PRIVATE['address'])
        self.assertEqual(data['orders'][0]['name'], ORDER_PRIVATE['name'])
        self.assertEqual(data['orders'][0]['items'], [{'name': 'Sample', 'qty': 1}])
        self.assertEqual((data['drivers'], data['requests']), ([], []))
        self.assert_absent(body, (tracking, refund, HISTORY_PRIVATE, *(ORDER_PRIVATE[key] for key in
                                  ('email', 'proof', 'carrier', 'return_reason', 'intent'))))
        status, _, body = self.request('/api/orders', cookie=dispatcher)
        self.assertEqual(status, 200)
        self.assertIn(HISTORY_PRIVATE.encode(), body)
        with closing(self.app.connect()) as db, db:
            db.execute("UPDATE users SET role='unknown' WHERE id=?", (driver_id,))
        try:
            status, _, body = self.request('/api/orders', cookie=driver)
            self.assertEqual(status, 403)
            self.assert_absent(body, ORDER_PRIVATE.values())
        finally:
            with closing(self.app.connect()) as db, db:
                db.execute("UPDATE users SET role='driver' WHERE id=?", (driver_id,))

    def test_restore_rejects_superseded_passwords_after_restart(self):
        source = self.directory / 'password-source.sqlite3'
        snapshot = self.directory / 'password-snapshot.sqlite3'
        restored = self.directory / 'password-restored.sqlite3'
        self.assertEqual(self.import_demo(source).returncode, 0)
        email = 'formerly-active@fixture.test'
        old, changed = self.app.token(), self.app.token()
        with patch.object(self.app, 'DB_PATH', source):
            cookie = self.sign_in(email, old, signup=True)
            with closing(self.app.connect()) as db, closing(sqlite3.connect(snapshot)) as backup:
                db.backup(backup)
                old_hash = db.execute('SELECT hash FROM users WHERE email=?', (email,)).fetchone()[0]
                # Model a later password change without adding a public password reset route.
                salt = secrets.token_hex(16)
                with db:
                    db.execute('UPDATE users SET salt=?,hash=? WHERE email=?',
                               (salt, self.app.password_hash(changed, salt), email))
                    db.execute('DELETE FROM sessions')
            self.assertEqual(self.request('/api/login', {'email': email, 'password': old})[0], 401)
            self.sign_in(email, changed)
        result = self.restore_demo(snapshot, restored)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_absent((result.stdout + result.stderr).encode(), (email, old, changed, old_hash, cookie))
        for _ in range(2):
            self.assertEqual(self.import_demo(restored).returncode, 0)
        with patch.object(self.app, 'DB_PATH', restored):
            for account, password in ((email, old), (email, changed), ('dispatch@foamfield.test', 'demo-dispatch'),
                                      ('driver@foamfield.test', 'demo-driver')):
                status, headers, body = self.request('/api/login', {'email': account, 'password': password})
                self.assertEqual(status, 401)
                self.assertEqual(json.loads(body), {'error': 'Incorrect email or password.'})
                self.assertNotIn('set-cookie', headers)
            self.assertIsNone(json.loads(self.request('/api/me', cookie=cookie)[2])['user'])
            self.assert_absent(restored.read_bytes(), (old_hash,))
            with self.assertRaises(self.app.Failure):
                self.app.issue_demo_invite(email)
        with patch.object(self.app, 'DB_PATH', source):
            self.sign_in(email, changed)

    def test_only_approved_locked_demo_accounts_can_be_reactivated_offline(self):
        from checks import demo_reactivate

        source = self.directory / 'reissue-source.sqlite3'
        restored = self.directory / 'reissue-restored.sqlite3'
        email, fresh = 'approved@fixture.test', self.app.token()
        self.assertEqual(self.import_demo(source).returncode, 0)
        with closing(sqlite3.connect(source)) as db, db:
            self.app.add_user(db, email, PASSWORD, 'customer')
            db.execute("DELETE FROM users WHERE role='driver'")
        self.assertEqual(self.restore_demo(source, restored).returncode, 0)
        self.assertEqual(self.import_demo(restored).returncode, 0)
        refused = subprocess.run([sys.executable, '-m', 'checks.demo_reactivate', str(restored)],
                                 cwd=ROOT, env=self.env | {'DEMO_MODE': '0'}, capture_output=True, check=False,
                                 text=True, timeout=10)
        self.assertEqual(refused.returncode, 2)
        self.assertIn('only in demo mode', refused.stderr)
        with patch.dict(os.environ, self.env, clear=True):
            for path, address in ((source, email), (restored, 'other@fixture.test'), (restored, 'user@example.org')):
                with self.assertRaises(ValueError):
                    demo_reactivate.reactivate(path, address, fresh)
            with patch.dict(os.environ, DEMO_MODE='0'), self.assertRaises(ValueError):
                demo_reactivate.reactivate(restored, email, fresh)
            with closing(sqlite3.connect(restored)) as db, db:
                self.assertIsNone(db.execute("SELECT id FROM users WHERE role='driver'").fetchone())
                db.execute("UPDATE instance_mode SET mode='live'")
            with self.assertRaises(ValueError):
                demo_reactivate.reactivate(restored, email, fresh)
            with closing(sqlite3.connect(restored)) as db, db:
                db.execute("UPDATE instance_mode SET mode='demo'")
            output = io.StringIO()
            with (patch.object(sys, 'argv', ['demo_reactivate', str(restored)]),
                  patch.object(demo_reactivate, 'getpass', side_effect=[email, fresh, fresh]),
                  redirect_stdout(output), redirect_stderr(output)):
                demo_reactivate.main()
            self.assert_absent(output.getvalue().encode(), (email, fresh))
            with self.assertRaises(ValueError):
                demo_reactivate.reactivate(restored, email, PASSWORD)
        self.assertEqual(self.import_demo(restored).returncode, 0)
        with patch.object(self.app, 'DB_PATH', restored):
            self.assertEqual(self.request('/api/login', {'email': email, 'password': PASSWORD})[0], 401)
            cookie = self.sign_in(email, fresh)
            self.assertEqual(self.request('/api/admin-directory', cookie=cookie)[0], 403)
            self.assertEqual(self.request('/api/orders', cookie=cookie)[0], 200)
            self.assertEqual(self.request('/api/login', {'email': 'driver@foamfield.test', 'password': 'demo-driver'})[0], 401)

    def test_restore_failure_leaves_no_partial_copy_or_source_sidecars(self):
        source = self.directory / 'closed-backup.sqlite3'
        destination = self.directory / 'never-published.sqlite3'
        self.assertEqual(self.import_demo(source).returncode, 0)
        with closing(sqlite3.connect(source)) as db, db:
            db.execute('CREATE TRIGGER fixture BEFORE UPDATE ON users BEGIN SELECT RAISE(IGNORE); END')
        self.assertIn('custom triggers', self.restore_demo(source, destination).stderr)
        self.assertFalse(destination.exists())
        with closing(sqlite3.connect(source)) as db, db:
            db.execute('DROP TRIGGER fixture')
            db.execute('DROP TABLE orders')
        original = source.read_bytes()
        for suffix in ('-wal', '-shm', '-journal'):
            sidecar = Path(str(source) + suffix)
            sidecar.write_bytes(b'fixture')
            try:
                self.assertIn('standalone backup', self.restore_demo(source, destination).stderr)
                self.assertEqual(sidecar.read_bytes(), b'fixture')
            finally:
                sidecar.unlink()
        result = self.restore_demo(source, destination)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('Traceback', result.stderr)
        self.assertFalse(destination.exists())
        self.assertFalse(list(self.directory.glob('foamfield-restore-*')))
        self.assertFalse(list(self.directory.glob(source.name + '-*')))
        self.assertTrue(original == source.read_bytes(), 'The source snapshot changed')

    def test_restore_rotates_tracking_links_and_preserves_order_ownership(self):
        source = self.directory / 'tracking-source.sqlite3'
        restored = self.directory / 'tracking-restored.sqlite3'
        self.assertEqual(self.import_demo(source).returncode, 0)
        links = [self.app.token(), self.app.token()]
        with closing(sqlite3.connect(source)) as db, db:
            self.app.add_user(db, 'linked@fixture.test', PASSWORD, 'customer')
            owner = db.execute("SELECT id FROM users WHERE role='customer'").fetchone()[0]
            for index, link in enumerate(links):
                db.execute('''INSERT INTO orders(id,tracking,customer_id,items,state,email)
                              VALUES (?,?,?,'[]','assigned',?)''',
                           (f'FF-RESTORE-{index}', link, owner if index == 0 else None, EMAIL))
        result = self.restore_demo(source, restored)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_absent((result.stdout + result.stderr).encode(), [*links, EMAIL])
        with patch.object(self.app, 'DB_PATH', restored):
            for link in links:
                self.assertEqual(self.request('/api/track?token=' + link)[0], 404)
            self.assert_absent(restored.read_bytes(), links)
            with closing(self.app.connect()) as db:
                rows = db.execute('SELECT tracking,customer_id FROM orders ORDER BY id').fetchall()
            self.assertEqual([row['customer_id'] for row in rows], [owner, None])
            self.assertEqual(len({row['tracking'] for row in rows}), 2)
            for row in rows:
                link = row['tracking']
                self.assertTrue(self.app.TOKEN_PATTERN.fullmatch(link) is not None)
                status, _, body = self.request('/api/track?token=' + link)
                self.assertEqual(status, 200)
                self.assert_absent(body, (EMAIL, link))

    def restore_demo(self, source, target, **settings):
        return subprocess.run([sys.executable, '-m', 'checks.demo_restore', str(source), str(target)],
                              cwd=ROOT, env=self.env | settings, capture_output=True, check=False, text=True, timeout=10)

    def test_isolated_restore_preserves_the_snapshot_and_invalidates_its_credentials(self):
        source_path = self.directory / 'restore-source.sqlite3'
        backup_path = self.directory / 'restore-snapshot.sqlite3'
        restored_path = self.directory / 'restore-destination.sqlite3'
        rejected_path = self.directory / 'restore-rejected.sqlite3'
        email = 'restore-contact@fixture.test'
        active_session, expired_session, active_invite, expired_invite = (self.app.token() for _ in range(4))
        self.assertEqual(self.import_demo(source_path).returncode, 0)
        now = int(time.time())
        with closing(sqlite3.connect(source_path)) as db, closing(sqlite3.connect(backup_path)) as backup:
            with db:
                dispatcher = db.execute("SELECT id FROM users WHERE role='admin'").fetchone()[0]
                for token, expires in ((active_session, now + 300), (expired_session, now - 1)):
                    db.execute('INSERT INTO sessions VALUES (?,?,?)', (self.app.token_verifier(token), dispatcher, expires))
                for token, address, expires in ((active_invite, email, now + 300),
                                                (expired_invite, 'expired-restore@fixture.test', now - 1)):
                    db.execute('INSERT INTO signup_invites VALUES (?,?,?)', (address, self.app.token_verifier(token), expires))
                db.execute('INSERT INTO subscriptions VALUES (?,?)', (email, now))
                db.execute('INSERT INTO subscriptions VALUES (?,?)', ('old-restore@fixture.test', 1))
            db.backup(backup)
        original = backup_path.read_bytes()

        def restore(target, *, source=backup_path, **settings):
            return self.restore_demo(source, target, **settings)

        result = restore(restored_path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_absent((result.stdout + result.stderr).encode(), (email, active_session, expired_session, active_invite, expired_invite))
        self.assertTrue(original == backup_path.read_bytes(), 'The source snapshot changed')
        self.assertIn('new destination', restore(restored_path).stderr)
        for suffix in ('-wal', '-shm', '-journal'):
            sidecar = rejected_path.with_name(rejected_path.name + suffix)
            sidecar.write_bytes(b'Synthetic leftover SQLite sidecar')
            try:
                self.assertIn('sidecar', restore(rejected_path).stderr)
                self.assertFalse(rejected_path.exists())
                self.assertEqual(sidecar.read_bytes(), b'Synthetic leftover SQLite sidecar')
            finally:
                sidecar.unlink()
        self.assertIn('only in demo mode', restore(rejected_path, DEMO_MODE='0').stderr)
        self.assertIn('outside the public directory', restore(ROOT / 'public' / rejected_path.name).stderr)
        with closing(sqlite3.connect(source_path)) as db, db:
            db.execute("UPDATE instance_mode SET mode='live' WHERE id=1")
        self.assertIn('marked as demo', restore(rejected_path, source=source_path).stderr)
        self.assertFalse(rejected_path.exists())

        self.assertEqual(self.import_demo(restored_path).returncode, 0)
        with closing(sqlite3.connect(restored_path)) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone(), ('ok',))
            self.assertEqual(db.execute('SELECT email FROM subscriptions').fetchall(), [(email,)])
            for table in ('sessions', 'signup_invites'):
                self.assertEqual(db.execute(f'SELECT count(*) FROM {table}').fetchone()[0], 0)
        with closing(self.app.connect()) as db:
            self.assertIsNone(db.execute('SELECT 1 FROM subscriptions WHERE email=?', (email,)).fetchone())
        with patch.object(self.app, 'DB_PATH', restored_path):
            for token in (active_session, expired_session):
                self.assertEqual(self.request('/api/admin-directory', cookie='ff_sess=' + token)[0], 403)
            for token, address in ((active_invite, email), (expired_invite, 'expired-restore@fixture.test')):
                status, headers, _ = self.request('/api/signup', {'email': address, 'invite': token, 'password': PASSWORD})
                self.assertEqual(status, 403)
                self.assertNotIn('set-cookie', headers)
            from checks.demo_reactivate import reactivate
            fresh = self.app.token()
            with patch.dict(os.environ, DEMO_MODE='1'):
                reactivate(restored_path, 'dispatch@foamfield.test', fresh)
            self.assertEqual(self.request('/api/admin-directory', cookie=self.sign_in(password=fresh))[0], 200)
            self.sign_in(email, PASSWORD, signup=True)


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
    unittest.main(verbosity=2)
