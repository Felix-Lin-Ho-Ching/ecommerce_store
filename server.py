import base64
import binascii
import hashlib
import hmac
import io
import json
import logging
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing, contextmanager
from email.message import Message
from html import escape as html_escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from pathlib import Path
from socket import SOMAXCONN
from threading import Event, Thread

from PIL import Image, ImageOps, UnidentifiedImageError

import cms
import store.authorize
import store.ops
from auth import password_hash, token, token_verifier
from cms.content import Invalid
from cms.render import storefront
from mcf import contracts
from mcf.config import Config
from mcf.service import Service
from mcf.spapi import Problem

ROOT = Path(__file__).resolve().parent
LOGGER = logging.getLogger()
PUBLIC = ROOT / 'public'
TEMPLATES = ROOT / 'templates'
STATIC_TYPES = {'.webp': 'image/webp', '.woff2': 'font/woff2'}
# Publish reviewed files explicitly. Files placed in public/ are private by default.
PUBLIC_FILES = frozenset({
    'index.html', 'shop.html', 'admin.html', 'style.css', 'shop.css', 'admin.css',
    'theme.css', 'sample.js', 'app.js', 'shop.js', 'admin.js', 'operations.js', 'workspace.js', 'cms.js', 'cms.css', 'dm-sans.woff2', 'barlow-900-italic.woff2',
    'barlow-800.woff2', 'hero.webp',
    'commander.webp', 'commander-packaging.webp', 'commander-hasbro.webp',
    'eaglepoint.webp', 'eaglepoint-packaging.webp', 'eaglepoint-hasbro.webp',
    'motoblitz.webp', 'motoblitz-packaging.webp', 'motoblitz-hasbro.webp',
    'refill.webp', 'refill-packaging.webp', 'refill-hasbro.webp',
})

def public_file(filename):
    if not DEMO and (filename.endswith('.webp') or filename=='sample.js'):
        return None
    if filename in PUBLIC_FILES:
        file = PUBLIC / filename
        if file.resolve() == file and file.is_file():
            return file

CATALOG = json.loads((ROOT / 'catalog.json').read_text())
MAX_PHOTO = 5 * 1024 * 1024
DAY = 24 * 60 * 60
SESSION_TTL = DAY
DEMO_INVITE_TTL = 30 * 60
TOKEN_PATTERN = re.compile(r'[A-Za-z0-9_-]{32}')
DEMO = os.getenv('DEMO_MODE', '1') == '1'
if __name__ == '__main__' and '--production' in sys.argv and DEMO:
    raise SystemExit('The production service requires DEMO_MODE=0.')
SAMPLE_CATALOG = DEMO and os.getenv('DEMO_SAMPLE_CATALOG') == '1'
if not DEMO:
    store.ops.vault.provision()
ANET = not DEMO and store.authorize.enabled()
if not DEMO and os.getenv('PAYMENT_GATEWAY','stripe') not in ('stripe','authorize'):
    raise SystemExit('Select stripe or authorize for PAYMENT_GATEWAY.')
STRIPE_KEY = os.getenv('STRIPE_SECRET_KEY')
WEBHOOK_SECRET = os.getenv('STRIPE_WEBHOOK_SECRET')
BASE = os.getenv('PUBLIC_URL', '').rstrip('/')
SITE_URL = BASE or 'http://127.0.0.1:' + os.getenv('PORT','3000')
POSTCODES = set(os.getenv('LOCAL_POSTCODES', '2000,2007,2008,2009,2010,2011').split(','))
DB_PATH = Path(os.getenv('DATABASE_PATH', str(ROOT / ('work/store.sqlite3' if DEMO else 'work/live.sqlite3')))).resolve()
if DB_PATH.is_relative_to(PUBLIC.resolve()):
    raise SystemExit('Keep the database and backups outside the public directory.')
DB_PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
EMAIL = re.compile(r'[^@\s]+@[^@\s]+\.[^@\s]+')
if not DEMO and not ((ANET or (STRIPE_KEY and WEBHOOK_SECRET)) and BASE.startswith('https://') and os.getenv('ADMIN_PASSWORD') and os.getenv('DRIVER_PASSWORD')):
    raise SystemExit('Live mode requires payment credentials, an HTTPS PUBLIC_URL and staff passwords.')

store.ops.configure(DEMO, BASE)
MONITOR = store.ops.Monitor()

def demo_setting(name, default, maximum):
    try:
        value = int(os.getenv(name, str(default)))
        if 1 <= value <= maximum:
            return value
    except ValueError:
        pass
    raise SystemExit(f'{name} must be an integer between 1 and {maximum}.')

if DEMO:
    CLEANUP_INTERVAL = demo_setting('FOAMFIELD_DEMO_CLEANUP_INTERVAL_SECONDS', 900, DAY)
    SUPPORT_RETENTION = demo_setting('FOAMFIELD_DEMO_SUPPORT_RETENTION_DAYS', 90, 3650) * DAY
    NEWSLETTER_RETENTION = demo_setting('FOAMFIELD_DEMO_NEWSLETTER_RETENTION_DAYS', 30, 3650) * DAY

def connect():
    db = sqlite3.connect(DB_PATH, timeout=15)
    db.row_factory = sqlite3.Row
    if DEMO:
        try:
            db.execute('PRAGMA secure_delete=ON')
        except sqlite3.Error:
            db.close()
            raise
    return db

def bind_database_mode(db):
    mode = 'demo' if DEMO else 'live'
    db.execute('BEGIN IMMEDIATE')
    if db.execute("SELECT 1 FROM sqlite_schema WHERE name='instance_mode' AND type='table'").fetchone():
        saved = db.execute('SELECT mode FROM instance_mode WHERE id=1').fetchone()
        if not saved or saved['mode'] != mode:
            raise SystemExit('Database mode does not match DEMO_MODE. Select a separate database.')
        return
    legacy = db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*'").fetchone()
    if legacy and os.getenv('FOAMFIELD_LEGACY_DATABASE_MODE') != mode:
        raise SystemExit('Legacy database has no mode marker. Verify its origin and set FOAMFIELD_LEGACY_DATABASE_MODE to demo or live.')
    db.execute("CREATE TABLE instance_mode(id INTEGER PRIMARY KEY CHECK(id=1), mode TEXT NOT NULL CHECK(mode IN ('demo','live')))")
    db.execute('INSERT INTO instance_mode VALUES (1,?)', (mode,))

def prune_expired_credentials(db, now):
    db.execute('DELETE FROM sessions WHERE expires<=?', (now,))
    db.execute('DELETE FROM signup_invites WHERE expires<=?', (now,))

def cleanup_demo_data(db, now):
    """Run under a write transaction so requests and their status rows are removed together."""
    mode = db.execute('SELECT mode FROM instance_mode WHERE id=1').fetchone()
    if not DEMO or not mode or mode['mode'] != 'demo':
        raise RuntimeError('Demo cleanup requires a demo database.')
    prune_expired_credentials(db, now)
    cutoff = now - SUPPORT_RETENTION
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='cases'").fetchone():
        for row in db.execute("""SELECT c.id FROM cases c JOIN requests r ON r.id=c.reference
            WHERE r.kind='support' AND r.created<=datetime(?, 'unixepoch')""",(cutoff,)).fetchall():
            db.execute("DELETE FROM messages WHERE ticket=?", (row[0],))
            db.execute("DELETE FROM approvals WHERE ticket=?", (row[0],))
            db.execute("DELETE FROM cases WHERE id=?", (row[0],))
    db.execute('''DELETE FROM request_updates WHERE id IN (
                    SELECT id FROM requests WHERE kind='support' AND created<=datetime(?, 'unixepoch'))''', (cutoff,))
    db.execute("DELETE FROM requests WHERE kind='support' AND created<=datetime(?, 'unixepoch')", (cutoff,))
    db.execute('DELETE FROM subscriptions WHERE created<=?', (now - NEWSLETTER_RETENTION,))
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='consent'").fetchone():
        db.execute("DELETE FROM consent WHERE email NOT IN (SELECT email FROM subscriptions)")
        db.execute("DELETE FROM outbox WHERE kind IN ('newsletter','campaign') AND recipient NOT IN (SELECT email FROM subscriptions)")

def add_user(db, email, password, role):
    salt = secrets.token_hex(16)
    db.execute('INSERT INTO users(email,salt,hash,role) VALUES (?,?,?,?)',
               (email, salt, password_hash(password, salt), role))

# SQLite otherwise creates the main file using the process's default permissions.
try:
    DB_PATH.touch(mode=0o600, exist_ok=False)
except FileExistsError:
    pass
with closing(connect()) as db, db:
    bind_database_mode(db)
    COUNTRY = store.market.bind(db)
    US = COUNTRY == 'US'
    if not US and not DEMO and not os.getenv('INVOICE_ISSUER'):
        raise SystemExit("Australian stores require INVOICE_ISSUER.")
    CURRENCY = store.market.currency(db).lower()
    try:
        MCF_CONFIG = Config.load(DEMO, COUNTRY)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    db.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, salt TEXT, hash TEXT, role TEXT);
    CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, user_id INTEGER, expires INTEGER);
    CREATE TABLE IF NOT EXISTS signup_invites(email TEXT PRIMARY KEY, verifier TEXT NOT NULL, expires INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS orders(
      id TEXT PRIMARY KEY, tracking TEXT UNIQUE, customer_id INTEGER, email TEXT, name TEXT, address TEXT,
      postcode TEXT, method TEXT, items TEXT, subtotal INTEGER, shipping INTEGER, total INTEGER,
      payment TEXT, state TEXT, assigned INTEGER, proof TEXT, carrier TEXT, session TEXT, intent TEXT,
      refund_id TEXT, return_reason TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY, order_id TEXT, event TEXT, detail TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS subscriptions(email TEXT PRIMARY KEY, created INTEGER);
    CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY, kind TEXT, email TEXT, detail TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS request_updates(id TEXT PRIMARY KEY, status TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS locations(
      id TEXT PRIMARY KEY, name TEXT NOT NULL, address TEXT NOT NULL, postcode TEXT NOT NULL, hours TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS variants(
      id TEXT PRIMARY KEY, product_id TEXT NOT NULL, label TEXT NOT NULL, sku TEXT UNIQUE NOT NULL,
      price INTEGER NOT NULL, stock INTEGER NOT NULL CHECK(stock>=0), active INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS gallery(id TEXT PRIMARY KEY, product_id TEXT NOT NULL, label TEXT NOT NULL, photo BLOB NOT NULL);
    CREATE TABLE IF NOT EXISTS admin_audit(id INTEGER PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS stock_history(
      id INTEGER PRIMARY KEY, variant_id TEXT NOT NULL, change INTEGER NOT NULL, reason TEXT NOT NULL,
      created TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS stock_reservations(order_id TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS refunds(
      id INTEGER PRIMARY KEY, order_id TEXT NOT NULL, amount INTEGER NOT NULL, items TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS coupons(code TEXT PRIMARY KEY, percent INTEGER NOT NULL, active INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS order_discounts(order_id TEXT PRIMARY KEY, code TEXT NOT NULL, amount INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS products(
      id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, series TEXT NOT NULL,
      price INTEGER NOT NULL, image TEXT NOT NULL, description TEXT NOT NULL, feature TEXT NOT NULL,
      active INTEGER NOT NULL DEFAULT 1, photo BLOB
    );
    """)
    db.executescript((ROOT / 'mcf' / 'schema.sql').read_text(encoding='utf-8'))
    cms.migrate(db, SAMPLE_CATALOG)
    store.migrate(db)
    store.market.initialize(db, DEMO)
    if ANET:
        store.authorize.bind(db, US)
    else:
        store.payments.bind(db, DEMO, STRIPE_KEY)
    now = int(time.time())
    if 'created' not in {column['name'] for column in db.execute('PRAGMA table_info(subscriptions)')}:
        db.execute('ALTER TABLE subscriptions ADD COLUMN created INTEGER')
    if DEMO:
        # An older subscription has no known signup time. Give it a full retention window from upgrade.
        db.execute('UPDATE subscriptions SET created=? WHERE created IS NULL', (now,))
        cleanup_demo_data(db, now)
    else:
        prune_expired_credentials(db, now)
    # Older sessions stored the 32-character cookie directly. Keep active cookies valid across the upgrade.
    legacy_sessions = db.execute('SELECT id FROM sessions WHERE length(id)=32').fetchall()
    db.executemany('UPDATE sessions SET id=? WHERE id=?',
                   ((token_verifier(row['id']), row['id']) for row in legacy_sessions))
    if SAMPLE_CATALOG:
        db.executemany("""INSERT OR IGNORE INTO products(id,name,category,series,price,image,description,feature)
                   VALUES (:id,:name,:category,:series,:price,:image,:description,:feature)""", CATALOG)
        # Update only references to the original bundled illustrations. Keep staff photos and edits.
        db.executemany('UPDATE products SET image=? WHERE id=? AND image=?',
                       ((item['image'], item['id'], f"/{item['id']}.webp") for item in CATALOG))
    db.execute("""INSERT OR IGNORE INTO variants(id,product_id,label,sku,price,stock)
                  SELECT id,id,'Standard','FF-' || upper(id),price,? FROM products""", (25 if DEMO else 0,))
    # Never seed public demo passwords into a recovered database, even for missing staff.
    instance = db.execute('SELECT * FROM instance_mode WHERE id=1').fetchone()
    RESTORED_DEMO = DEMO and bool(dict(instance).get('restored'))
    if RESTORED_DEMO:
        db.execute("DELETE FROM challenges")
        db.execute("DELETE FROM consent")
        db.execute("DELETE FROM outbox WHERE kind IN ('verify','reset','invite','newsletter','campaign')")
        db.execute("UPDATE demo_key SET secret=hex(randomblob(32))")
        staff = []
    elif DEMO:
        staff = [('admin', 'dispatch@foamfield.test', 'demo-dispatch'),
                 ('driver', 'driver@foamfield.test', 'demo-driver')]
    else:
        staff = [('admin', os.getenv('ADMIN_EMAIL', 'dispatch@foamfield.test'), os.environ['ADMIN_PASSWORD']),
                 ('driver', os.getenv('DRIVER_EMAIL', 'driver@foamfield.test'), os.environ['DRIVER_PASSWORD'])]
        staff.extend(('driver', email, password)
                     for email, password in json.loads(os.getenv('DRIVER_ACCOUNTS_JSON', '{}')).items())
    for role, email, password in staff:
        email = email.lower()
        existing = db.execute('SELECT id,salt,hash,role FROM users WHERE email=?', (email,)).fetchone()
        if not existing:
            add_user(db, email, password, role)
        elif not DEMO and existing["role"] != role:
            raise SystemExit("Staff bootstrap address already has a different role.")
        if DEMO:
            continue
        entry = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        managed = db.execute("SELECT * FROM bootstrap WHERE user_id=?", (entry["id"],)).fetchone()
        if not managed or (not DEMO and not hmac.compare_digest(managed["fingerprint"], password_hash(password, managed["salt"]))):
            salt = secrets.token_hex(16)
            digest = password_hash(password, salt)
            db.execute("INSERT OR REPLACE INTO bootstrap VALUES(?,?,?)", (entry["id"],salt,digest))
            if not DEMO and existing:
                db.execute("UPDATE users SET salt=?,hash=? WHERE id=?", (salt,digest,entry["id"]))
                db.execute("DELETE FROM sessions WHERE user_id=?", (entry["id"],))
                db.execute("DELETE FROM challenges WHERE email=?", (email,))

MCF = Service(MCF_CONFIG, connect)

class Failure(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status

def require(condition, message, status=400):
    if not condition:
        raise Failure(message, status)

def field(data, key, limit=160):
    value = data.get(key, '')
    require(isinstance(value, str) and 0 < len(value.strip()) <= limit, f'Enter a valid {key}.')
    return value.strip()

def email_field(data, *, demo_address=False):
    email = field(data, 'email', 254).lower()
    require(EMAIL.fullmatch(email), 'Enter a valid email address.')
    if DEMO and demo_address:
        require(email.endswith('.test'), 'Use a fictional email address ending in .test in the demo.')
    return email

def issue_demo_invite(address):
    require(DEMO, 'Invitations are available only in demo mode.', 403)
    email = email_field({'email': address})
    require(email.endswith('.test'), 'Use a fictional email address ending in .test.')
    invite = token()
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        require(not db.execute('SELECT 1 FROM users WHERE email=?', (email,)).fetchone(),
                'Use a new fictional email address.')
        now = int(time.time())
        prune_expired_credentials(db, now)
        db.execute('INSERT OR REPLACE INTO signup_invites VALUES (?,?,?)',
                   (email, token_verifier(invite), now + DEMO_INVITE_TTL))
    return invite

def enroll_demo_customer(db, data):
    message = 'A valid private demo invitation is required.'
    invite = data.get('invite')
    require(DEMO and isinstance(invite, str), message, 403)
    invite = invite.strip()
    require(TOKEN_PATTERN.fullmatch(invite), message, 403)
    email = email_field(data)
    verifier = token_verifier(invite)
    match = db.execute('''SELECT 1 FROM signup_invites WHERE email=? AND verifier=? AND expires>?''',
                       (email, verifier, int(time.time()))).fetchone()
    require(match, message, 403)
    password = field(data, 'password', 128)
    require(len(password) >= 10, 'Use at least 10 characters for the password.')
    used = db.execute('DELETE FROM signup_invites WHERE email=? AND verifier=? AND expires>?',
                      (email, verifier, int(time.time())))
    require(used.rowcount, message, 403)
    try:
        add_user(db, email, password, 'customer')
    except sqlite3.IntegrityError as exc:
        raise Failure(message, 403) from exc
    return db.execute('SELECT id,role FROM users WHERE email=?', (email,)).fetchone()

def catalog(db, include_archived=False):
    rows = db.execute("""SELECT id,name,category,series,price,image,description,feature,active
                         FROM products WHERE id IN (SELECT id FROM storefront_products) OR ? ORDER BY rowid""", (include_archived,))
    products = {row['id']: dict(row, variants=[]) for row in rows}
    for row in db.execute('SELECT * FROM variants WHERE active=1 OR ? ORDER BY rowid', (include_archived,)):
        if row['product_id'] in products:
            products[row['product_id']]['variants'].append(dict(row))
    store.gallery.populate(db, products, public_file)
    result = list(products.values())
    store.retail.decorate(db, result, include_archived)
    return result

def storefront_catalog(db):
    result = catalog(db)
    if not RESTORED_DEMO and MCF.cfg.approvals and (not US or any(z['method']=='mcf' for z in store.market.public(db)['zones'])):
        MCF.public_availability(db, result)
        store.retail.prices(result)
    rules = store.eligibility.reviews(db) if US else {}
    for p in result:
        for v in p['variants']:
            rule = rules.get(v['id'])
            if rule:
                v.update(minimumAge=store.eligibility.minimum_age(rule, ''), warning=rule.get('warning', ''),
                         stateAges=rule.get('stateAges', {}), prop65=rule.get('prop65', False),
                         groundOnly=rule.get('hazmat',False), adultSignature=rule.get('adult',False))
                if store.eligibility.flagged(rule):
                    v['parcelOnly'] = True
                if not store.eligibility.permitted(rule, DEMO, 'mcf'):
                    v.pop('mcf', None)
                    v['stock'] = v.get('localStock', v['stock'])
                if not store.eligibility.permitted(rule, DEMO, 'parcel'):
                    v['stock'] = v.get('mcf', 0)
                    v['localStock'] = 0
            if not store.parcels.approved([v], DEMO) or (US and not store.eligibility.permitted(rule, DEMO)):
                v.update(blocked=True, stock=0, localStock=0)
                v.pop('mcf', None)
    store.retail.prices(result)
    return result

def adjust_stock(db, variant_id, change, reason):
    store.supply.change_stock(db,variant_id,change,reason)

def manage_variant(db, data):
    product_id = field(data, 'product_id')
    requested_id = data.get('id')
    if requested_id not in (None, ''):
        requested_id = field(data, 'id')
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    require(db.execute('SELECT 1 FROM products WHERE id=?', (product_id,)).fetchone(), 'Product not found.', 404)
    variant_id = requested_id or 'variant-' + secrets.token_hex(10)
    label, sku = field(data,'label',80), field(data,'sku',80).upper()
    price = data.get('price')
    require(type(price) is int and 0 < price <= 999999, 'Enter a valid price in cents.')
    active = data.get('active') is True
    change = data.get('change', 0)
    require(type(change) is int and abs(change) <= 100000, 'Enter a valid stock adjustment.')
    try:
        if requested_id:
            used = db.execute("""SELECT 1 FROM orders, json_each(orders.items) AS line
                WHERE json_extract(line.value,'$.variant')=? LIMIT 1""", (variant_id,)).fetchone()
            if used:
                require(db.execute('SELECT 1 FROM variants WHERE id=? AND sku=?', (variant_id, sku)).fetchone(),
                        'This SKU has order history. Create a new variant instead.', 409)
            updated = db.execute('UPDATE variants SET label=?,sku=?,price=?,active=? WHERE id=? AND product_id=?',
                                 (label, sku, price, active, variant_id, product_id))
            require(updated.rowcount, 'Variant not found.', 404)
        else:
            db.execute('INSERT INTO variants VALUES (?,?,?,?,?,0,?)',
                       (variant_id, product_id, label, sku, price, active))
    except sqlite3.IntegrityError as exc:
        raise Failure('Each variant needs a unique SKU.', 409) from exc
    if change:
        adjust_stock(db, variant_id, change, field(data, 'reason', 200))
    return {'ok': True}

def product_photo(encoded, *, transparent=False):
    require(isinstance(encoded, str) and len(encoded) <= ((MAX_PHOTO + 2) // 3) * 4, 'Photo must be at most 5 MB.')
    try:
        raw = base64.b64decode(encoded, validate=True)
        require(len(raw) <= MAX_PHOTO, 'Photo must be at most 5 MB.')
        with Image.open(io.BytesIO(raw), formats=('JPEG', 'PNG', 'WEBP')) as photo:
            require(photo.width * photo.height <= 24_000_000, 'Photo must be at most 24 megapixels.')
            if transparent:
                require(not getattr(photo, 'is_animated', False), 'Upload a still image.')
            resized = ImageOps.exif_transpose(photo).convert('RGBA')
            resized.thumbnail((1200, 1200))
            if transparent:
                canvas = Image.new('RGBA', resized.size)
                canvas.paste(resized)
            else:
                canvas = Image.new('RGB', resized.size, 'white')
                canvas.paste(resized, mask=resized.getchannel('A'))
            output = io.BytesIO()
            canvas.save(output, format='WEBP', quality=88)
            return output.getvalue()
    except (binascii.Error, UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise Failure('Upload a valid JPG, PNG or WebP photo.') from exc

def manage_catalog(db, data):
    action = field(data, 'action')
    product_id = data.get('id') or ('toy-' if DEMO else 'item-') + secrets.token_hex(10)
    require(isinstance(product_id, str), 'Invalid product.')
    product = db.execute('SELECT image,active FROM products WHERE id=?', (product_id,)).fetchone()
    if data.get('id') or action != 'save':
        require(product, 'Product not found.', 404)
    if action in ('archive', 'restore'):
        require(action != 'restore' or product['image'], 'Upload a product photo before listing.')
        db.execute('DELETE FROM releases WHERE product=?',(product_id,))
        db.execute('UPDATE products SET active=? WHERE id=?', (action == 'restore', product_id))
        return {'ok': True}
    require(action == 'save', 'Unknown catalog action.')
    category = field(data, 'category', 60)
    require(category.casefold() != 'all' and category.isprintable() and not re.search(r'[<>]', category),
            'Use a category name other than All, without markup.')
    price = field(data, 'price', 9)
    require(re.fullmatch(r'[0-9]{1,6}(\.[0-9]{1,2})?', price), f'Enter a valid {CURRENCY.upper()} price.')
    dollars, _, cents = price.partition('.')
    price = int(dollars) * 100 + int(cents.ljust(2, '0'))
    require(0 < price <= 999999, 'Enter a price between $0.01 and $9,999.99.')
    details = (field(data, 'name'), category, field(data, 'series', 40), price,
               field(data, 'description', 2000), field(data, 'feature', 100))
    photo = product_photo(data['photo']) if data.get('photo') else None
    if product:
        db.execute('UPDATE products SET name=?,category=?,series=?,price=?,description=?,feature=? WHERE id=?',
                   (*details, product_id))
        db.execute('UPDATE variants SET price=? WHERE id=? AND product_id=?', (price, product_id, product_id))
    else:
        require(photo, 'Choose a product photo.')
        db.execute('INSERT INTO products(name,category,series,price,description,feature,id,image) VALUES (?,?,?,?,?,?,?,?)',
                   (*details, product_id, ''))
        db.execute("INSERT INTO variants VALUES (?,?,'Standard',?,?,0,1)",
                   (product_id, product_id, 'FF-' + product_id.upper(), price))
    if data.get('draft') == 'on':
        db.execute('UPDATE products SET active=0 WHERE id=?',(product_id,))
        db.execute('DELETE FROM releases WHERE product=?',(product_id,))
    if photo:
        revision = hashlib.sha256(photo).hexdigest()[:16]
        db.execute('UPDATE products SET image=?,photo=? WHERE id=?',
                   (f'/product-photos/{product_id}/{revision}.webp', photo, product_id))
    return {'ok': True, 'id': product_id}

def audit(db, user, action, target):
    db.execute('INSERT INTO admin_audit(actor,action,target) VALUES (?,?,?)', (user['email'],action,target))

def stripe(path, params=None, idempotency=None):
    headers = {'Authorization': f'Bearer {STRIPE_KEY}', 'Stripe-Version': '2025-04-30.basil'}
    if idempotency:
        headers['Idempotency-Key'] = idempotency
    body = None if params is None else urllib.parse.urlencode(params).encode()
    req = urllib.request.Request('https://api.stripe.com/v1/' + path, body, headers)
    try:
        with urllib.request.urlopen(req, timeout=12) as result:
            return json.load(result)
    except (urllib.error.URLError, TimeoutError) as exc:
        print('Payment provider request failed', type(exc).__name__, flush=True)
        raise Failure('Payment provider is temporarily unavailable. Please try again.', 502) from exc

def record(db, order_id, event, detail='', *, amount=None):
    store.mail.notify(db, order_id, event, detail, amount)
    db.execute('INSERT INTO records(order_id,event,detail) VALUES (?,?,?)', (order_id, event, detail))

def get_order(db, order_id):
    row = db.execute('SELECT * FROM orders WHERE id=?', (order_id,)).fetchone()
    require(row, 'Order does not exist.', 404)
    return row

def summarize(db, row, staff=False):
    fields = ['id', 'items', 'tracking', 'subtotal', 'shipping', 'total', 'payment', 'state', 'proof',
              'method', 'carrier', 'return_reason', 'created']
    if staff:
        fields.extend(['assigned', 'address', 'postcode', 'email', 'name', 'intent', 'refund_id'])
    order = {key: row[key] for key in fields}
    if store.payments.unresolved(db, row['id']):
        order['payment'] = 'refund requires attention'
    if staff:
        order['held'] = store.payments.held(db, row['intent'])
        if row['payment'] == 'paid' and row['state'] in ('processing','prepared','assigned','delivery failed'):
            order['stopSale'] = not store.parcels.releasable(db, json.loads(row['items']), DEMO, row['id'])
    order['items'] = json.loads(order['items'])
    if not staff:
        for line in order['items']:
            line.pop('ageConfirmed', None)
            line.pop('saleReview', None)
    store.desk.summary(db,order,True)
    tax = store.tax.breakdown(db, row['id'])
    if tax['mode'] != 'none':
        order['tax'] = tax
    order['documents'] = [dict(r) for r in db.execute("SELECT id,kind FROM documents WHERE order_id=?", (row['id'],))]
    discount = db.execute('SELECT code,amount FROM order_discounts WHERE order_id=?', (row['id'],)).fetchone()
    order['discount'] = dict(discount) if discount else None
    order['refunded'] = row['total'] if row['payment'] == 'refunded' else refunded_total(db, row['id'])
    order['restocked'] = bool(db.execute("SELECT 1 FROM records WHERE order_id=? AND event='Returned items restocked'", (row['id'],)).fetchone())
    order['history'] = [dict(event) for event in db.execute(
        'SELECT event,detail,created FROM records WHERE order_id=? ORDER BY id', (row['id'],))]
    if not staff:
        for event in order['history']:
            event.pop('detail')
    if row['method'] == 'mcf':
        mcf = db.execute('SELECT shipments FROM mcf_orders WHERE order_id=?', (row['id'],)).fetchone()
        order['shipments'] = json.loads(mcf[0]) if mcf else []
        if staff:
            order['shortfall'] = shipment_shortfall(db, row)
    return order

def shipment_shortfall(db, order):
    """Return unshipped quantities only after Amazon closes a partially delivered order."""
    if order['method'] != 'mcf' or order['state'] != 'partially shipped':
        return []
    row = db.execute("SELECT shipments FROM mcf_orders WHERE order_id=? AND phase='closed'",
                     (order['id'],)).fetchone()
    if not row:
        return []
    remaining = [line['qty'] for line in json.loads(order['items'])]
    for shipment in json.loads(row['shipments']):
        if shipment['state'] == 'SHIPPED':
            for item in shipment['items']:
                remaining[item['line'] - 1] -= item['qty']
    return remaining if any(remaining) else []

def refunded_total(db, order_id):
    return db.execute('SELECT COALESCE(sum(amount),0) FROM refunds WHERE order_id=?', (order_id,)).fetchone()[0]

def reserve_stock(db, order_id, lines):
    inserted = db.execute('INSERT OR IGNORE INTO stock_reservations VALUES (?)', (order_id,))
    if inserted.rowcount:
        for line in lines:
            if line.get('variant'):
                store.supply.reserve(db,order_id,line)

def release_stock(db, order):
    store.retail.release_credit(db,order["id"])
    if order['method'] == 'mcf':
        db.execute("UPDATE mcf_orders SET phase='closed',remote='NOT_SUBMITTED' WHERE order_id=? AND phase='awaiting'",
                   (order['id'],))
        return
    released = db.execute('DELETE FROM stock_reservations WHERE order_id=?', (order['id'],))
    if released.rowcount:
        for line in json.loads(order['items']):
            if line.get('variant'):
                store.supply.release(db,order['id'],line['variant'],line['qty'])

def mark_paid(db, row, intent, *, live=False):
    require(row['session'] is not None or DEMO, 'Checkout is still being linked.', 409)
    require(intent and not db.execute("SELECT 1 FROM orders WHERE intent=? AND id<>?",(intent,row['id'])).fetchone(), 'Duplicate intent.',409)
    updated = db.execute("UPDATE orders SET payment='paid',state='processing',intent=? WHERE id=? AND payment='pending'",
                         (intent, row['id']))
    if updated.rowcount:
        if DEMO:
            for line in json.loads(row['items']):
                if line.get('variant'):
                    available = db.execute("""SELECT 1 FROM variants JOIN products ON products.id=variants.product_id
                        WHERE variants.id=? AND variants.active=1 AND products.active=1""", (line['variant'],)).fetchone()
                    require(available, 'An item is no longer available. Cancel and update your cart.', 409)
        if row['method'] == 'mcf':
            require(not RESTORED_DEMO, 'Amazon delivery is disabled after demo recovery.', 409)
            require(intent and (DEMO or live), 'Payment verification required.', 409)
            MCF.paid(db, row['id'], live)
        else:
            reserve_stock(db, row['id'], json.loads(row['items']))
        store.tax.document(db, row['id'])
        if not DEMO and not store.parcels.releasable(db, json.loads(row['items']), False, row['id']):
            record(db, row['id'], 'Dispatch held for product review')
        if row['customer_id'] is None:
            db.execute('INSERT INTO guest_receipts VALUES(?,?)', (row['id'], int(time.time())))
        store.retail.paid(db, row['id'])
        record(db, row['id'], 'Payment confirmed', intent)

def live_payment():
    return store.authorize.live() if ANET else (STRIPE_KEY or '').startswith('sk_live_')


def checkout_quote(db, data, *, estimate=None, customer=None):
    offers = {variant['id']: (product, variant) for product in catalog(db) for variant in product['variants']}
    items = data.get('items')
    require(isinstance(items, dict) and 0 < len(items) <= 100, 'Add between 1 and 100 different products to your cart.')
    lines = []
    for product_id, qty in items.items():
        require(product_id in offers, 'A product in your cart is no longer available. Refresh your cart.', 409)
        require(type(qty) is int and 1 <= qty <= 20, 'Invalid cart item quantity.')
        product, variant = offers[product_id]
        if data.get('method') != 'mcf':
            require(variant['stock'] >= qty, f"Insufficient stock for {product['name']} ({variant['label']}).", 409)
        name = product['name'] + (' — ' + variant['label'] if variant['label'] != 'Standard' else '')
        lines.append({'name': name, 'price': variant['price'], 'qty': qty, 'variant': variant['id'], 'sku': variant['sku']})
        if data.get('method') != 'mcf' and qty > variant.get('onHand',variant['stock']):
            lines[-1]['incoming'] = variant['arrival']
    require(store.parcels.approved(lines, DEMO), 'These goods have not been approved for this payment provider.', 403)
    destination = store.market.location(data) if US else None
    postcode = destination['postcode'] if destination else field(data, 'postcode', 4)
    require(US or re.fullmatch(r'[0-9]{4}', postcode), 'Enter an Australian postcode.')
    method = field(data, 'method')
    require(method in ('local', 'parcel', 'mcf'), 'Choose a delivery method.')
    require(US or method != 'local' or postcode in POSTCODES, 'This postcode is outside the local delivery zone.')
    subtotal = sum(line['price'] * line['qty'] for line in lines)
    extra: dict = {}
    if destination:
        if not DEMO and live_payment():
            store.workspace.require_live_sales(db)
        extra["termsVersion"] = store.eligibility.check_cart(db, lines, destination, data, DEMO)
        revision = db.execute('SELECT revision FROM business').fetchone()[0]
        require('company' in store.market.profile(db), 'Store setup is incomplete.', 409)
        zone, shipping = store.market.shipping(db, destination, method, subtotal, lines)
        extra.update(zone=zone, revision=revision, currency='USD')
    else:
        shipping = 0 if subtotal >= 10000 else (595 if method == 'local' else 995)
    if method == 'mcf':
        require(not RESTORED_DEMO, 'Amazon delivery is disabled after demo recovery.', 409)
        if estimate is None:
            estimate = MCF.quote(db, lines, data)[0]
        shipping = estimate['fee']
        extra['estimate'] = estimate
    else:
        extra['window']=store.desk.delivery_window(db, lines)
    code = str(data.get('coupon', '')).strip().upper()
    discount = 0
    promotion = store.workspace.promotion(db,code,lines,subtotal,shipping) if code else None
    if promotion:
        require(method != 'mcf' or promotion[1]==shipping, 'This offer applies to store delivery only.')
        discount,shipping=promotion
    elif code:
        coupon = db.execute('SELECT percent FROM coupons WHERE code=? AND active=1', (code,)).fetchone()
        require(coupon, 'This discount code is unavailable.')
        discount = subtotal * coupon['percent'] // 100
    if data.get("credit") == "on":
        uid=store.retail.account(customer)
        require(not code and method!="mcf","Use account credit separately on a store shipment.")
        discount=min(store.retail.credit_balance(db,uid),max(0,subtotal-50))
        require(discount>0,"No credit available for this purchase.")
        code="ACCOUNT CREDIT"
        extra['credit']=discount
    tax = (store.market.tax(db, destination, subtotal-discount, shipping, DEMO)
           if destination else store.tax.quote(db, postcode, subtotal-discount, shipping))
    extra['tax'] = tax
    total = subtotal + shipping - discount
    if tax['mode'] == 'exclusive':
        total += tax['goods'] + tax['shipping']
    if not DEMO:
        require(50 <= total <= 99999999, 'Card payments require a total between $0.50 and $999,999.99.', 409)
    return {'items': lines, 'method': method, 'subtotal': subtotal, 'shipping': shipping,
            'code': code, 'discount': discount, 'total': total, **extra}

def checkout(db, data, customer, guest=None):
    email = email_field(data, demo_address=True)
    store.accounts.address(data, DEMO)
    customer_id = customer['id'] if customer and customer['role'] == 'customer' else None
    # Reprice remotely without holding a SQLite writer lock. Recheck the local cart
    # and the mapping in the transaction that persists the order.
    preview = None
    expected = data.get('expected')
    attempt = None
    if ANET:
        opaque = store.authorize.validate_token(data)
        data = {k:v for k,v in data.items() if k!='opaqueData'}
    if not DEMO:
        review = expected.get('checkoutKey') if isinstance(expected, dict) else None
        require(isinstance(review, str) and TOKEN_PATTERN.fullmatch(review), 'Review your order first.', 409)
        review_hash = token_verifier(review)
        request_hash = token_verifier(json.dumps([customer_id, data], sort_keys=True))
        basket = token_verifier(json.dumps([email, data.get('items')], sort_keys=True))
        prior = db.execute('SELECT * FROM checkout_recovery WHERE key_hash=?', (review_hash,)).fetchone()
        if prior:
            require(not ANET, 'Payment already submitted. Check your order or contact support.',409)
            order = get_order(db, prior['order_id'])
            require(prior['request_hash'] == request_hash and order['payment'] == 'pending'
                    and not order['session'] and time.time() - prior['started'] < 23 * 3600,
                    'Checkout already submitted. Check your orders or contact support.', 409)
            require(store.parcels.releasable(db, json.loads(order['items']), False, order['id']), 'Unapproved or inactive SKU.', 403)
            if US and live_payment():
                store.workspace.require_live_sales(db)
            return start_session(db, order, retry=True)
    if data.get('method') != 'mcf' and (US or not DEMO or isinstance(expected,dict)):
        require(isinstance(expected,dict),'Review your order first.',409)
        expected = dict(expected)
        attempt = expected.pop('checkoutKey', None)
        require(isinstance(attempt,str) and TOKEN_PATTERN.fullmatch(attempt),'Review your order again.',409)
    if data.get('method') == 'mcf':
        require(isinstance(expected, dict), 'Review the Amazon delivery quote first.', 409)
        expected = dict(expected)
        key = expected.pop('checkoutKey', None)
        require(isinstance(key, str) and TOKEN_PATTERN.fullmatch(key), 'Review delivery again.', 409)
        require(isinstance(expected.get('items'), list) and all(isinstance(item, dict) for item in expected['items']),
                'Review the Amazon delivery quote first.', 409)
        try:
            MCF.validate_quote(db, data, expected, key)
        except contracts.MALFORMED:
            raise Failure('Review the Amazon delivery quote first.', 409) from None
        preview = checkout_quote(db, data)
        bound = MCF.bind(db, preview['items'])
    db.execute('BEGIN IMMEDIATE')
    store.retail.validate_review(db, key if preview else attempt, store.retail.owner(customer, guest))
    quote = checkout_quote(db, data, estimate=preview['estimate'] if preview else None, customer=customer)
    lines, method, subtotal, shipping, code, discount, total = (
        quote[key] for key in ('items', 'method', 'subtotal', 'shipping', 'code', 'discount', 'total'))
    if expected is not None:
        require(expected == quote, 'Your cart or totals changed. Review the updated order summary.', 409)
    name = field(data, 'name')
    if method == 'mcf':
        require(quote == preview and MCF.bind(db, lines) == bound, 'Review the changed cart.', 409)
        MCF.validate_quote(db, data, quote, key, consume=True)
    if US:
        addr = store.market.location(data)
        address = ', '.join(addr[k] for k in ('street','suburb','state'))
    elif method == 'mcf':
        destination = contracts.address(data)
        address = ', '.join(destination[k] for k in ('addressLine1', 'city', 'stateOrRegion'))
    else:
        address = field(data, 'address', 300)
    postcode = field(data, 'postcode', 10 if US else 4)
    order_id, tracking = 'FF-' + secrets.token_hex(6).upper(), token()
    require(store.parcels.approved(lines, DEMO), 'These goods have not been approved for this payment provider.', 403)
    if attempt:
        unique = db.execute('INSERT OR IGNORE INTO checkout_attempts VALUES(?,?)',(token_verifier(attempt), order_id))
        require(unique.rowcount,'Checkout already submitted. Review your orders.',409)
    if not DEMO:
        require(not db.execute("""SELECT 1 FROM checkout_recovery c JOIN orders o ON o.id=c.order_id
                WHERE c.basket=? AND o.payment='pending' AND (o.session IS NULL OR o.session LIKE 'anet_%')""", (basket,)).fetchone(),
                'There is an unfinished checkout for these items. Use your original checkout or contact support.', 409)
        db.execute("INSERT INTO checkout_recovery VALUES(?,?,?,?,?)",
                   (order_id, review_hash, basket, request_hash, int(time.time())))
    db.execute("""INSERT INTO orders(id,tracking,customer_id,email,name,address,postcode,method,items,
       subtotal,shipping,total,payment,state) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
       (order_id, tracking, customer_id, email, name, address, postcode, method, json.dumps(lines),
        subtotal, shipping, total, 'pending', 'awaiting payment'))
    db.execute("INSERT INTO order_tax VALUES(:order_id,:name,:bps,:mode,:goods,:shipping)", quote['tax'] | {'order_id': order_id})
    if US:
        store.market.snapshot(db, order_id, quote, addr['state'])
        db.execute("INSERT INTO acceptance(oid,terms,age) VALUES(?,?,?)",
                   (order_id, quote["termsVersion"],lines[0].get("ageConfirmed")))
    store.finance.snapshot(db, order_id, lines)
    store.desk.snapshot(db,order_id,quote,addr if US else None)
    store.retail.link_cart(db, order_id, store.retail.owner(customer, guest), lines)
    store.retail.event(db, 'checkout')
    record(db, order_id, 'Order created')
    if quote.get('credit'):
        db.execute("INSERT INTO spend_credits(customer,amount,reason,oid) VALUES(?,?,'Used',?)",(customer_id,-discount,order_id))
    if discount:
        db.execute('INSERT INTO order_discounts VALUES (?,?,?)', (order_id, code, discount))
    if method == 'mcf':
        inserted = db.execute('INSERT OR IGNORE INTO mcf_checkouts VALUES (?,?)', (token_verifier(key), order_id))
        require(inserted.rowcount, 'This checkout was already started. Check your orders.', 409)
        MCF.register(db, order_id, bound, shipping)
    elif not DEMO:
        reserve_stock(db, order_id, lines)
    if ANET:
        store.authorize.reserve(db,order_id,total)
    db.commit()
    if ANET:
        return store.authorize.charge(db,get_order(db,order_id),opaque,mark_paid,release_stock)
    if DEMO:
        return {'url': '/?demo=' + tracking, 'tracking': tracking}
    return start_session(db, get_order(db, order_id))

def start_session(db, order, *, retry=False):
    order_id, tracking, email = order['id'], order['tracking'], order['email']
    lines = json.loads(order['items'])
    shipping, subtotal, total = order['shipping'], order['subtotal'], order['total']
    params = {'mode': 'payment', 'customer_email': email, 'payment_method_types[0]': 'card',
              'billing_address_collection': 'required',
              'payment_method_options[card][request_three_d_secure]': 'any',
              'metadata[order_id]': order_id, 'payment_intent_data[metadata][order_id]': order_id,
              'payment_intent_data[receipt_email]': email,
              'success_url': f'{BASE}/?track={tracking}', 'cancel_url': f'{BASE}/?cancel=1'}
    stripe_lines = lines + ([{'name': 'Delivery', 'price': shipping, 'qty': 1}] if shipping else [])
    if len(stripe_lines) > 100 or total != subtotal + shipping:
        stripe_lines = [{'name': 'Order ' + order_id, 'price': total, 'qty': 1}]
    for index, line in enumerate(stripe_lines):
        prefix = f'line_items[{index}]'
        params.update({f'{prefix}[quantity]': line['qty'], f'{prefix}[price_data][currency]': CURRENCY,
                       f'{prefix}[price_data][product_data][name]': line['name'],
                       f'{prefix}[price_data][unit_amount]': line['price']})
    try:
        session = stripe('checkout/sessions', params, 'checkout-' + order_id)
    except Failure as exc:
        db.execute('BEGIN IMMEDIATE')
        current = get_order(db, order_id)
        if (not retry and current['payment'] == 'pending' and not current['session']
                and isinstance(exc.__cause__, urllib.error.HTTPError) and exc.__cause__.code in (400,401,403,404)):
            release_stock(db, get_order(db, order_id))
            db.execute("UPDATE orders SET payment='cancelled',state='cancelled' WHERE id=?", (order_id,))
            record(db, order_id, 'Checkout setup failed')
        else:
            record(db, order_id, 'Checkout requires reconciliation')
        db.commit()
        raise
    db.execute('BEGIN IMMEDIATE')
    current = get_order(db, order_id)
    require(current['payment'] == 'pending' and current['session'] in (None, session['id']),
            'This payment has already been processed. Check order status.', 409)
    db.execute('UPDATE orders SET session=? WHERE id=?', (session['id'], order_id))
    return {'url': session['url'], 'tracking': tracking}

def reconcile_checkout(db, user, data):
    """Recover a lost response only from a matching provider session, never a local timeout."""
    require(user and user['role'] == 'admin' and not DEMO, 'Administrator required.', 403)
    order = get_order(db, field(data, 'id'))
    sid = field(data, 'session', 200)
    require(order['payment'] == 'pending' and order['session'] in (None, sid)
            and re.fullmatch(r'cs_[a-zA-Z0-9_]+', sid), 'Check the pending session ID.', 409)
    session = stripe('checkout/sessions/' + sid)
    live = (STRIPE_KEY or '').startswith('sk_live_')
    require(session.get('id') == sid and session.get('livemode') is live
            and (session.get('metadata') or {}).get('order_id') == order['id']
            and session.get('amount_total') == order['total'] and session.get('currency') == CURRENCY,
            'Session does not match this order.', 409)
    db.execute('UPDATE orders SET session=? WHERE id=?', (sid, order['id']))
    if session.get('status') == 'expired' and session.get('payment_status') == 'unpaid':
        release_stock(db, order)
        db.execute("UPDATE orders SET payment='expired',state='cancelled' WHERE id=?", (order['id'],))
        record(db, order['id'], 'Checkout expired')
    elif session.get('status') == 'complete' and session.get('payment_status') == 'paid':
        mark_paid(db, get_order(db, order['id']), session.get('payment_intent'), live=live)
    audit(db, user, 'Check pending checkout', order['id'])
    return {'ok': True}

def webhook(db, raw, signature):
    if DEMO or not WEBHOOK_SECRET:
        raise Failure('Webhook unavailable.', 404)
    pairs = [part.partition('=') for part in signature.split(',')]
    timestamp = next((value for key, _, value in pairs if key == 't'), '')
    require(len(timestamp)<=12 and signature.isascii() and timestamp.isdecimal() and abs(time.time() - int(timestamp)) <= 300, 'Invalid webhook signature.')
    expected = hmac.new(WEBHOOK_SECRET.encode(), timestamp.encode() + b'.' + raw, hashlib.sha256).hexdigest()
    require(any(hmac.compare_digest(value, expected) for key, _, value in pairs if key == 'v1'), 'Invalid webhook signature.')
    event = json.loads(raw)
    obj = event['data']['object']
    live = not (STRIPE_KEY or '').startswith('sk_test_')
    require(event.get('livemode') is live and obj.get('livemode', live) is live, 'Payment environment mismatch.', 409)
    db.execute('BEGIN IMMEDIATE')
    event_id = event.get('id') or hashlib.sha256(raw).hexdigest()
    if not db.execute("INSERT OR IGNORE INTO provider_events(id,kind) VALUES(?,?)", (event_id,event['type'])).rowcount:
        return {'ok': True}
    if event['type'] in ('review.opened', 'review.closed', 'charge.dispute.created', 'charge.dispute.closed'):
        if obj.get('payment_intent'):
            store.payments.review(db, event['type'], obj)
        return {'ok': True}
    if event['type'] in ('refund.updated', 'refund.created', 'refund.failed'):
        key = (obj.get('metadata') or {}).get('attempt')
        order = db.execute("""SELECT * FROM orders WHERE refund_id=? OR id IN
                   (SELECT order_id FROM refund_attempts WHERE id=? OR provider_id=?)""",(obj['id'],key,obj['id'])).fetchone()
        if order and (order['payment']=='refund pending' or db.execute(
                'SELECT 1 FROM refund_attempts WHERE order_id=? AND provider_id=?', (order['id'], obj['id'])).fetchone()):
            store.payments.apply(db, order, obj, adjust_stock, key)
        return {'ok': True}
    if event['type'] not in ('checkout.session.completed', 'checkout.session.async_payment_succeeded',
                             'checkout.session.async_payment_failed','checkout.session.expired'):
        return {'ok': True}
    order_id = obj.get('metadata', {}).get('order_id')
    if not order_id:
        return {'ok': True}
    order = get_order(db, order_id)
    if not order['session'] and order['payment']=='pending' and obj.get('amount_total')==order['total'] and obj.get('currency')==CURRENCY:
        db.execute("UPDATE orders SET session=? WHERE id=?", (obj['id'],order_id))
        order=get_order(db,order_id)
    require(order['session'] == obj['id'], 'Checkout session mismatch.', 409)
    if event['type'] in ('checkout.session.expired','checkout.session.async_payment_failed'):
        state = 'expired' if event['type'].endswith('expired') else 'failed'
        change = db.execute("UPDATE orders SET payment=?,state='cancelled' WHERE id=? AND payment='pending'", (state,order_id))
        if change.rowcount:
            release_stock(db, order)
            record(db, order_id, 'Checkout '+state)
    elif obj.get('payment_status') == 'paid':
        require(obj.get('amount_total') == order['total'] and obj.get('currency') == CURRENCY,
                'Checkout amount mismatch.', 409)
        mark_paid(db, order, obj['payment_intent'], live=event.get('livemode') is True and obj.get('livemode') is True)
    return {'ok': True}

def fulfill(db, user, data):
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    order = get_order(db, field(data, 'id'))
    action = field(data, 'action')
    order_id = order['id']
    shortfall = shipment_shortfall(db, order)
    if order['method'] == 'mcf':
        require(user['role'] == 'admin' and (
                (action == 'refund' and order['state'] in ('cancelled', 'unfulfillable', 'delivered'))
                or (shortfall and action in ('partial_refund', 'refund'))),
                'Use Amazon MCF to manage this shipment.', 409)
    if user['role'] == 'driver':
        require(order['assigned'] == user['id'], 'This delivery is assigned to another employee.', 403)
        require(action in ('out', 'deliver', 'failed'), 'Operation unavailable.', 403)
    if action == 'restock':
        require(order['payment'] == 'refunded', 'A full refund is required before restocking the entire order.', 409)
        require(db.execute('SELECT 1 FROM stock_reservations WHERE order_id=?', (order_id,)).fetchone(),
                'Stock was already restored or this order predates inventory tracking.', 409)
        returned: dict[int, int] = {}
        for refund in db.execute('SELECT items FROM refunds WHERE order_id=?', (order_id,)):
            item = json.loads(refund['items'])
            # Every partial return already has a disposition. Never put a rejected unit back on sale.
            returned[item['line']] = returned.get(item['line'], 0) + item['qty']
        db.execute('DELETE FROM stock_reservations WHERE order_id=?', (order_id,))
        for index, line in enumerate(json.loads(order['items'])):
            qty = line['qty'] - returned.get(index, 0)
            if qty and line.get('variant'):
                store.supply.release(db,order_id,line['variant'],qty)
        record(db, order_id, 'Returned items restocked')
        return {'ok': True}
    if action == 'partial_refund':
        require(order['payment'] == 'paid' and (shortfall or (order['state'] == 'delivered' and order['return_reason'])),
                'A delivered order with a return request is required.', 409)
        lines = json.loads(order['items'])
        index = data.get('line')
        qty = data.get('quantity')
        require(type(index) is int and 0 <= index < len(lines) and type(qty) is int and qty > 0, 'Choose a valid return quantity.')
        if not DEMO or 'balance' in data:
            require(str(refunded_total(db, order_id)) == data.get('balance'), 'Refund balance changed. Refresh the order.', 409)
        previous = [json.loads(row['items']) for row in db.execute('SELECT items FROM refunds WHERE order_id=?', (order_id,))]
        returned = sum(item['qty'] for item in previous if item['line'] == index)
        line = lines[index]
        if shortfall:
            require(not data.get('restock') and returned + qty <= shortfall[index],
                    'Refund only missing units. Amazon controls inventory.', 409)
        require(returned + qty <= line['qty'], 'This quantity exceeds the remaining returnable units.', 409)
        discount = db.execute('SELECT amount FROM order_discounts WHERE order_id=?', (order_id,)).fetchone()
        net = order['subtotal'] - (discount['amount'] if discount else 0)
        tax = store.tax.breakdown(db, order_id)
        if tax["mode"] == "exclusive":
            net += tax["goods"]
        prefix = sum(item['price'] * item['qty'] for item in lines[:index]) + returned * line['price']
        amount = ((prefix + line['price'] * qty) * net // order['subtotal']) - (prefix * net // order['subtotal'])
        restock = data.get('restock') is True and bool(line.get('variant'))
        store.payments.refund(db, order, amount, {'line':index,'qty':qty,'restock':restock}, DEMO, stripe, adjust_stock)
        return {'ok': True}
    if action == 'refund':
        require(order['payment'] in ('paid', 'refund pending', 'refund failed') and
                (shortfall or order['return_reason'] or order['state'] in ('processing', 'prepared', 'assigned', 'delivery failed')
                 or (order['method'] in ('parcel','local') and order['state']=='cancelled')
                 or (order['method'] == 'mcf' and order['state'] in ('cancelled', 'unfulfillable'))),
                'Refunds require a return request or an order that has not shipped.', 409)
        store.payments.refund(db,order,order['total']-refunded_total(db,order_id),{},DEMO,stripe,adjust_stock)
        return {'ok': True}
    require(order['payment'] == 'paid', 'The order must be paid before fulfillment.', 409)
    if action in ('prepare', 'assign', 'out', 'ship'):
        require(not db.execute("SELECT 1 FROM owed WHERE oid=?",(order_id,)).fetchone(), 'Receive outstanding items first.',409)
        require(store.parcels.releasable(db, json.loads(order['items']), DEMO, order['id']), 'Unapproved or inactive SKU.', 403)
        require(not store.payments.held(db, order['intent']), 'Payment under review.', 409)
    if action == 'prepare':
        require(order['state'] == 'processing', 'Only paid orders awaiting fulfillment can be prepared.', 409)
        db.execute("UPDATE orders SET state='prepared' WHERE id=?", (order_id,))
        record(db, order_id, 'Order prepared')
    elif action == 'assign':
        require(order['method'] == 'local' and order['state'] in ('processing', 'prepared', 'assigned', 'delivery failed'),
                'Only eligible local orders can be assigned.', 409)
        employee = db.execute("SELECT id FROM users WHERE id=? AND role='driver' AND " + store.team.ACTIVE, (field(data, 'employee'),)).fetchone()
        require(employee, 'Choose a valid driver.')
        db.execute("UPDATE orders SET assigned=?,state='assigned' WHERE id=?", (employee['id'], order_id))
        record(db, order_id, 'Assigned to local delivery team')
    elif action == 'out':
        require(order['state'] == 'assigned', 'Assign this order before dispatch.', 409)
        db.execute("UPDATE orders SET state='out for delivery' WHERE id=?", (order_id,))
        record(db, order_id, 'Out for delivery')
    elif action in ('deliver', 'failed'):
        require(order['state'] == 'out for delivery', 'Dispatch the order before reporting its result.', 409)
        proof = field(data, 'detail', 500)
        status = 'delivered' if action == 'deliver' else 'delivery failed'
        db.execute('UPDATE orders SET state=?,proof=? WHERE id=?', (status, proof, order_id))
        record(db, order_id, status.capitalize(), proof)
    elif action in ('ship','parcel_delivered'):
        store.parcels.change(db,user,DEMO,{'id':order_id,'carrier':data.get('detail'),
            'action':'dispatch' if action=='ship' else 'deliver'}, legacy=True)
    else:
        raise Failure('Unknown fulfillment action.')
    return {'ok': True}

class Handler(BaseHTTPRequestHandler):
    timeout = 30
    server_version = 'FoamField' if DEMO else 'Storefront'
    sys_version = ''

    def log_message(self, format, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        # The stdlib's request-derived error messages can reflect sensitive input.
        super().send_error(code)

    def do_GET(self):
        Application(self).handle_request()

    do_POST = do_GET


class Application:
    def __init__(self, request):
        self.path = request.path
        self.command = request.command
        self.headers = request.headers
        self.rfile = request.rfile
        self.wfile = request.wfile
        self.client_address = request.client_address
        self.send_response = request.send_response
        self.send_header = request.send_header
        self.end_headers = request.end_headers

    def send(self, status, payload, content_type='application/json', *, no_store=False, nonce=None, extra_headers=None):
        body = json.dumps(payload).encode() if content_type == 'application/json' else payload
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
        if not DEMO:
            self.send_header('Strict-Transport-Security','max-age=31536000')
        is_html = content_type.startswith('text/html')
        if is_html:
            payment = ANET and urllib.parse.urlsplit(self.path).path == '/checkout'
            card_origin = (' https://js.authorize.net' if store.authorize.live() else ' https://jstest.authorize.net') if payment else ''
            card_policy = f"script-src 'self'{card_origin}; connect-src 'self'{card_origin}; style-src-attr 'unsafe-inline'; " if payment else ''
            self.send_header('Content-Security-Policy', "default-src 'self'; base-uri 'none'; object-src 'none'; "
                             + card_policy + f"frame-src 'self' https://www.youtube-nocookie.com https://player.vimeo.com{card_origin}; "
                             f"frame-ancestors 'none'; form-action 'self'; style-src 'self' 'nonce-{nonce}'")
        if no_store or content_type == 'application/json' or is_html:
            self.send_header('Cache-Control', 'no-store')
        if cookie := getattr(self, 'cookie', None):
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        self.wfile.write(body)

    def basket_key(self, create=False):
        key = next((v.strip()[8:] for v in self.headers.get('Cookie','').split(';') if v.strip().startswith('ff_cart=')), '')
        if not TOKEN_PATTERN.fullmatch(key):
            if not create:
                return None
            key = token()
            self.cookie = self.session_cookie(key, DAY * 30).replace('ff_sess=', 'ff_cart=', 1)
        return 'guest:' + token_verifier(key)

    def session_id(self):
        value = next((part.strip().removeprefix('ff_sess=') for part in self.headers.get('Cookie', '').split(';')
                      if part.strip().startswith('ff_sess=')), '')
        return token_verifier(value) if TOKEN_PATTERN.fullmatch(value) else ''

    def session_cookie(self, value, max_age):
        secure = '; Secure' if not DEMO or BASE.startswith('https://') else ''
        return f'ff_sess={value}; HttpOnly; SameSite=Lax; Path=/; Max-Age={max_age}{secure}'

    def user(self, db):
        return db.execute('''SELECT users.id,email,role FROM users JOIN sessions ON users.id=sessions.user_id
                             WHERE sessions.id=? AND expires>? AND hash IS NOT NULL AND salt IS NOT NULL AND NOT EXISTS(SELECT 1 FROM employees WHERE user_id=users.id AND active=0)''',
                          (self.session_id(), int(time.time()))).fetchone()

    def handle_request(self):
        self.cookie = None
        try:
            url = urllib.parse.urlsplit(self.path)
            if self.command == 'GET' and url.path == '/internal/login-limit':
                require(self.headers.get('X-Store-Client-IP'), 'Page not found.',404)
                require(MONITOR.login_allowed(self.client_address[0]),'Too many requests. Try again later.',429)
                self.send(200,{'ok':True})
                return
            if self.command == 'GET' and url.path == '/healthz':
                self.send(200, {'ok': True})
                return
            if self.command == 'GET' and url.path == '/readyz':
                with closing(connect()) as db:
                    ready = db.execute('SELECT count(*) FROM store_migrations').fetchone()[0] == len(store.MIGRATIONS)
                    ready = ready and not db.execute('SELECT failed FROM maintenance').fetchone()[0] and (DEMO or store.jobs.health(db))
                self.send(200 if ready else 503, {'ok': ready})
                return
            if url.path.startswith('/api/') and url.path not in ('/api/stripe/webhook','/api/authorize/webhook'):
                require(MONITOR.admit(self.client_address[0]), 'Try again later.', 429)
            document = re.fullmatch(r'/api/invoices/([0-9]{1,16})\.pdf', url.path)
            if self.command == 'GET' and url.path == '/api/finance.csv':
                with closing(connect()) as db:
                    db.execute("BEGIN")
                    report = store.admin(db,self.user(db),DEMO,'/api/operations/finance',urllib.parse.parse_qs(url.query))
                self.send(200,store.finance.export(report),'text/csv; charset=utf-8',no_store=True)
                return
            if self.command == 'GET' and document:
                with closing(connect()) as db:
                    pdf = store.tax.download(db, self.user(db), int(document[1]))
                self.send(200, pdf, 'application/pdf', no_store=True)
                return
            if self.command == 'GET' and url.path == '/favicon.ico':
                with closing(connect()) as db:
                    icon = cms.applied(db, DEMO)['brand'].get('favicon')
                    photo = cms.photo(db, icon['id'], False, False, DEMO) if icon else None
                if photo:
                    self.send(200, photo, 'image/webp', no_store=True)
                else:
                    self.send(200, b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#164239"/><path d="M8 13h16l1 12H7zM12 13V9a4 4 0 0 1 8 0v4" fill="none" stroke="white" stroke-width="2"/></svg>', 'image/svg+xml', no_store=True)
                return
            if self.command == 'GET' and url.path.startswith('/cms-media/'):
                clip = re.fullmatch(r'/cms-media/([1-9][0-9]{0,15})\.mp4', url.path)
                if clip:
                    with closing(connect()) as db, db:
                        db.execute('BEGIN')
                        user = self.user(db)
                        ident = int(clip[1])
                        require((user and user['role']=='admin') or cms.in_use(db, ident, DEMO), 'Video not found.',404)
                        status, data, headers = cms.video.read_range(db, ident, self.headers.get('Range'))
                    self.send(status, data, 'video/mp4', no_store=True, extra_headers=headers)
                    return
                media = re.fullmatch(r'/cms-media/([1-9][0-9]{0,15})(-thumb)?\.webp', url.path)
                if not media:
                    raise Failure('Image not found.', 404)
                with closing(connect()) as db, db:
                    db.execute('BEGIN')
                    user = self.user(db)
                    photo = cms.photo(db, int(media[1]), bool(media[2]), user and user['role'] == 'admin', DEMO)
                require(photo, 'Image not found.', 404)
                self.send(200, photo, 'image/webp', no_store=True)
                return
            if self.command == 'GET' and url.path.startswith('/gallery-photos/'):
                media = re.fullmatch(r'/gallery-photos/([A-Za-z0-9_-]{32})\.(webp|mp4)', url.path)
                if not media:
                    raise Failure('Media not found.', 404)
                with closing(connect()) as db, db:
                    db.execute('BEGIN')
                    row = db.execute('''SELECT product_id IN (SELECT id FROM storefront_products)
                                        FROM gallery WHERE id=?''', (media[1],)).fetchone()
                    user = self.user(db) if row and not row[0] else None
                    require(row and (row[0] or (user and user['role'] == 'admin')), 'Media not found.', 404)
                    if media[2] == 'mp4':
                        status, data, headers = cms.video.read_range(db, media[1], self.headers.get('Range'), gallery=True)
                    else:
                        data = db.execute('SELECT photo FROM gallery WHERE id=?', (media[1],)).fetchone()[0]
                        status, headers = 200, {}
                self.send(status, data, 'video/mp4' if media[2]=='mp4' else 'image/webp', no_store=True, extra_headers=headers)
                return
            if self.command == 'GET' and url.path.startswith('/product-photos/'):
                with closing(connect()) as db:
                    row = db.execute('SELECT active,photo FROM products WHERE image=?', (url.path,)).fetchone()
                    user = self.user(db) if row and not row['active'] else None
                require(row and row['photo'], 'Photo not found.', 404)
                require(row['active'] or (user and user['role'] == 'admin'), 'Photo not found.', 404)
                self.send(200, row['photo'], 'image/webp', no_store=True)
                return
            if self.command == 'GET' and url.path == '/robots.txt':
                rules = "User-agent: *\nDisallow: /admin\nDisallow: /api/\nDisallow: /checkout\nDisallow: /tracking\nSitemap: "+SITE_URL+"/sitemap.xml\n"
                self.send(200,rules.encode(),'text/plain; charset=utf-8')
                return
            if self.command == 'GET' and url.path == '/sitemap.xml':
                with closing(connect()) as db:
                    db.execute('BEGIN')
                    self.send(200,store.marketing.sitemap(db,SITE_URL,cms.pages(cms.applied(db,DEMO)).values()),'application/xml',no_store=True)
                return
            if self.command == 'GET' and not url.path.startswith('/api/'):
                filename = {'/': 'index.html', '/admin': 'admin.html'}.get(url.path, url.path.removeprefix('/'))
                if url.path in ('/collections', '/cart', '/checkout', '/account', '/confirmation', '/tracking') or re.fullmatch(r'/products/[a-z0-9-]+', url.path):
                    filename = 'shop.html'
                if re.fullmatch(r'/pages/[a-z0-9-]{1,80}',url.path):
                    nonce=secrets.token_urlsafe(24)
                    with closing(connect()) as db:
                        db.execute('BEGIN')
                        doc=cms.applied(db,DEMO)
                        page=cms.resolve(db,doc,url.path[7:])
                        canonical='/pages/'+page['slug']
                        if url.path!=canonical:
                            self.send_response(302)
                            self.send_header('Location',canonical)
                            self.send_header('Cache-Control','no-store')
                            self.send_header('Content-Length','0')
                            self.end_headers()
                            return
                        payload=render_public_html(PUBLIC/'index.html',nonce,path=canonical,snapshot=doc,view='page:'+page['id'],page=page)
                        self.send(200,payload,'text/html; charset=utf-8',nonce=nonce)
                        return
                file = public_file(filename)
                require(file, 'Page not found.', 404)
                if file.suffix == '.html':
                    nonce = secrets.token_urlsafe(24)
                    status = 200
                    if url.path.startswith('/products/'):
                        with closing(connect()) as db:
                            if not db.execute('SELECT 1 FROM storefront_products WHERE id=?',(url.path[10:],)).fetchone():
                                status = 404
                            else:
                                store.jobs.viewed()
                    self.send(status, render_public_html(file, nonce, path=url.path), 'text/html; charset=utf-8', nonce=nonce)
                else:
                    content_type = STATIC_TYPES.get(file.suffix) or mimetypes.guess_type(file)[0]
                    self.send(200, file.read_bytes(), content_type or 'application/octet-stream')
                return
            with closing(connect()) as db, db:
                result = self.api(db, url)
            self.send(200, result)
        except (Failure, Invalid, store.Invalid) as exc:
            self.send(exc.status, {'error': str(exc)})
        except Problem as exc:
            errors = {'address': 'Check US street address, city, state and ZIP code.' if US else 'Enter a valid Australian street address, suburb, state and postcode.',
                      'disabled': 'Amazon delivery is disabled.',
                      'quote_expired': 'This estimate changed, expired or was already used. Check your orders before reviewing again.',
                      'stock': 'Insufficient Amazon inventory.',
                      'ineligible': 'An item is not approved for Amazon delivery.',
                      'rate_limit': 'Amazon is busy. Please try again later.'}
            self.send(503 if exc.retry else 409, {'error': errors.get(exc.code, 'Amazon delivery unavailable. Review the order or try later.')})
        except (ValueError, UnicodeError, RecursionError):
            self.send(400, {'error': 'Invalid request.'})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # A browser that navigated away cannot receive a second response.
            return
        except Exception:  # noqa: BLE001 - keep arbitrary request data out of tracebacks
            self.cookie = None
            MONITOR.errors += 1
            LOGGER.error('Storefront request failed.')
            self.send(500, {'error': 'Something went wrong. Please try again.'})

    def api(self, db, url):
        route = url.path
        user = self.user(db)
        if route == '/api/cms':
            require(user and user['role'] == 'admin', 'Administrator sign-in required.', 403)
            db.execute('PRAGMA foreign_keys=ON')
            if self.command == 'GET':
                db.execute('BEGIN')
                return cms.dashboard(db, DEMO, self.session_id())
            origin = self.headers.get('Origin')
            expected = BASE or 'http://' + self.headers.get('Host', '')
            require(self.headers.get('Sec-Fetch-Site', 'same-origin') == 'same-origin'
                    and (not origin or origin == expected), 'Invalid request origin.', 403)
        if route == '/api/mcf':
            require(user and user['role'] == 'admin', 'Dispatcher sign-in required.', 403)
            require(not RESTORED_DEMO, 'Amazon delivery is disabled after demo recovery.', 409)
            if self.command == 'GET':
                return MCF.dashboard(db)
        query = urllib.parse.parse_qs(url.query)
        if self.command == 'GET':
            if route.startswith('/api/operations/'):
                db.execute('BEGIN')
                return store.admin(db, self.user(db), DEMO, route, query)
            if route == '/api/metrics':
                key=os.getenv('METRICS_TOKEN','')
                header=self.headers.get('Authorization','')
                monitor_access=len(key)>=32 and header.isascii() and hmac.compare_digest(header,'Bearer '+key)
                require(monitor_access or (user and user['role'] == 'admin'), 'Administrator required.',403)
                return MONITOR.stats(db)
            if route == '/api/cases':
                return store.desk.portal(db,user)
            if route == '/api/basket':
                return store.retail.change_cart(db, user, self.basket_key(True), storefront_catalog(db))
            if route == '/api/catalog':
                result = {'products': storefront_catalog(db), 'demo': DEMO, 'postcodes': [] if US else sorted(POSTCODES), **store.market.public(db)}
                if US and (RESTORED_DEMO or not MCF.cfg.approvals):
                    result['zones'] = [z for z in result['zones'] if z['method'] != 'mcf']
                if US:
                    result['terms'] = store.eligibility.terms(db,DEMO)
                if ANET:
                    result['authorize'] = store.authorize.public()
                if not DEMO:
                    result['descriptor'] = os.getenv('BILLING_DESCRIPTOR','')
                result['dispatchDays']=store.desk.days(db)
                if DEMO:
                    result['restored_demo'] = RESTORED_DEMO
                    result['retention_days'] = {'support': SUPPORT_RETENTION // DAY, 'newsletter': NEWSLETTER_RETENTION // DAY}
                return result
            if route == '/api/manage-catalog':
                require(user and user['role'] == 'admin', 'Dispatcher sign-in required.', 403)
                history = [dict(row) for row in db.execute('SELECT * FROM stock_history ORDER BY id DESC LIMIT 100')]
                return {'products': catalog(db, include_archived=True), 'stock_history': history}
            if route == '/api/coupons':
                require(user and user['role'] == 'admin', 'Dispatcher sign-in required.', 403)
                return {'coupons': [dict(row) for row in db.execute('SELECT * FROM coupons ORDER BY code')]}
            if route == '/api/admin-directory':
                require(user and user['role'] == 'admin', 'Dispatcher sign-in required.', 403)
                accounts = [row['email'] for row in db.execute("SELECT email FROM users WHERE role='customer' ORDER BY email")]
                history = [dict(row) for row in db.execute('SELECT actor,action,target,created FROM admin_audit ORDER BY id DESC LIMIT 100')]
                return {'accounts': accounts, 'audit': history}
            if route == '/api/tasks':
                return store.team.tasks(db,user)
            if route == '/api/profile':
                return store.accounts.profile(db,user)
            if route == '/api/me':
                identity=dict(user) if user else None
                if identity and identity['role']=='staff':
                    identity['permissions']=store.workspace.permissions(db,user)
                return {'user': identity}
            if route == '/api/locations':
                return {'locations': [dict(row) for row in db.execute('SELECT id,name,address,postcode,hours FROM locations ORDER BY name')]}
            if route == '/api/orders':
                require(user, 'Sign in to view your orders.', 401)
                if user['role'] == 'customer':
                    rows = db.execute('SELECT * FROM orders WHERE customer_id=? ORDER BY rowid DESC', (user['id'],))
                elif user['role'] == 'driver':
                    rows = db.execute("""SELECT id,items,method,state,payment,name,address,postcode
                                         FROM orders WHERE assigned=? AND method='local' AND payment='paid'
                                         AND state IN ('assigned','out for delivery') ORDER BY rowid DESC""", (user['id'],))
                    orders = []
                    for row in rows:
                        items = [{'name': line['name'], 'qty': line['qty']} for line in json.loads(row['items'])]
                        orders.append(dict(row) | {'items': items})
                    return {'orders': orders, 'drivers': [], 'requests': []}
                elif user['role'] == 'admin':
                    rows = db.execute('SELECT * FROM orders ORDER BY rowid DESC')
                else:
                    raise Failure('Order access denied.', 403)
                orders = [summarize(db, row, user['role'] == 'admin') for row in rows]
                drivers = [dict(row) for row in db.execute("SELECT id,email FROM users WHERE role='driver' AND " + store.team.ACTIVE)] if user['role'] == 'admin' else []
                requests = [dict(row) for row in db.execute("""SELECT requests.*, COALESCE(request_updates.status,'New') AS status
                    FROM requests LEFT JOIN request_updates USING(id) ORDER BY requests.rowid DESC""")] if user['role'] == 'admin' else []
                return {'orders': orders, 'drivers': drivers, 'requests': requests}
            if route == '/api/track':
                tracking = query.get('token', [''])[0]
                order = db.execute('SELECT * FROM orders WHERE tracking=?', (tracking,)).fetchone()
                require(order, 'Order tracking link not found.', 404)
                summary = summarize(db, order)
                summary['return_requested'] = order['return_reason'] is not None
                del summary['tracking']
                if not user or user['role'] != 'customer' or user['id'] != order['customer_id']:
                    for private in ('cases','packages'):
                        summary.pop(private,None)
                    if summary.get('promise'):
                        summary['promise'].pop('delay',None)
                    summary.pop('shipments', None)
                    summary.pop('documents', None)
                    for key in ('proof', 'carrier', 'return_reason'):
                        del summary[key]
                    if summary['discount']:
                        del summary['discount']['code']
                return summary
            raise Failure('Page not found.', 404)
        length = int(self.headers.get('Content-Length', '0'))
        if route in ('/api/manage-catalog', '/api/manage-gallery'):
            require(user and user['role'] == 'admin', 'Dispatcher sign-in required.', 403)
        max_length = ((MAX_PHOTO + 2) // 3) * 4 + 16384 if route in ('/api/manage-catalog', '/api/manage-gallery', '/api/cms') else 262144
        if route in ('/api/cms', '/api/manage-gallery') and self.headers.get('X-CMS-Video') == '1':
            max_length = ((cms.video.MAX_CLIP + 2) // 3) * 4 + 16384
        require(0 < length <= max_length, 'Invalid request size.', 413)
        raw = self.rfile.read(length)
        if route == '/api/mail-events':
            db.execute("BEGIN IMMEDIATE")
            return store.jobs.feedback(db,json.loads(raw),self.headers.get('Authorization',''),DEMO)
        if route == '/api/authorize/webhook':
            require(ANET, 'Page not found.',404)
            return store.authorize.webhook(db,raw,self.headers.get('X-ANET-Signature',''),mark_paid,release_stock,adjust_stock)
        if route == '/api/stripe/webhook':
            require(not ANET and not DEMO, 'Page not found.',404)
            return webhook(db, raw, self.headers.get('Stripe-Signature', ''))
        require(self.headers.get_content_type() == 'application/json' and
                self.headers.get('Sec-Fetch-Site') != 'cross-site', 'Invalid request origin.', 403)
        origin = self.headers.get('Origin')
        expected_origin = BASE or 'http://' + self.headers.get('Host', '')
        require(not origin or origin == expected_origin, 'Invalid request origin.',403)
        data = json.loads(raw)
        require(isinstance(data, dict), 'Invalid request.')
        if route == '/api/manage-gallery':
            # Decode before acquiring the write lock. Recheck the session inside it.
            upload = None
            if data.get('action') == 'add':
                if data.get('video') is True:
                    upload = cms.video.ingest(data.get('photo'))
                else:
                    upload = (product_photo(data.get('photo')), None)
        if route == '/api/cases':
            db.execute('BEGIN IMMEDIATE')
            return store.desk.requests(db,self.user(db),data)
        if route in ('/api/basket','/api/shopping'):
            db.execute('BEGIN IMMEDIATE')
            user = self.user(db)
            if route == '/api/basket':
                return store.retail.change_cart(db,user,self.basket_key(),storefront_catalog(db),data)
            return store.retail.customer(db,user,data)
        if route in ('/api/manage-catalog','/api/manage-gallery','/api/manage-variant','/api/manage-locations',
                     '/api/request-status','/api/coupons','/api/fulfillment'):
            db.execute('BEGIN IMMEDIATE')
            user = self.user(db)
            allowed = ('admin','driver') if route == '/api/fulfillment' else ('admin',)
            require(user and user['role'] in allowed,'Staff sign-in required.',403)
        if route in ('/api/login', '/api/signup', '/api/access', '/api/password', '/api/profile'):
            store.accounts.limit(db, route + self.client_address[0], 100)
            if route in ('/api/access', '/api/login'):
                store.accounts.limit(db, route + email_field(data), 6 if route == '/api/access' else 15)
        if route == '/api/tasks':
            db.execute('BEGIN IMMEDIATE')
            return store.team.tasks(db,self.user(db),data)
        if route in ('/api/access', '/api/password', '/api/profile'):
            db.execute('BEGIN IMMEDIATE')
            if route == '/api/profile':
                if data.get('action') == 'claim':
                    return store.accounts.claim_receipt(db, self.user(db), data, DEMO)
                result = store.accounts.profile(db, self.user(db), data)
                if data['action'] == 'delete':
                    self.cookie = self.session_cookie('', 0)
                return result
            require(not RESTORED_DEMO, 'Links disabled after recovery.', 403)
            if route == '/api/access':
                return store.accounts.request(db, DEMO, data)
            return store.accounts.consume(db, DEMO, data)
        if route.startswith('/api/operations/'):
            db.execute('BEGIN IMMEDIATE')
            if route == '/api/operations/payments' and ANET and data.get('action') in ('session','check'):
                user = self.user(db)
                require(user and user['role']=='admin','Administrator required.',403)
                order=get_order(db,field(data,'id'))
                if data['action']=='session':
                    tx=store.authorize.details(field(data,'session',25))
                    store.authorize.synchronize(db,tx,mark_paid,release_stock,adjust_stock,expected=order['id'])
                else:
                    require(order['intent'],'Missing capture.',409)
                    store.authorize.reconcile(db,order,adjust_stock)
                audit(db,user,'Gateway verification',order['id'])
                return {'ok':True}
            if route == '/api/operations/payments' and data.get('action') == 'session':
                return reconcile_checkout(db, self.user(db), data)
            return store.admin(db, self.user(db), DEMO, route, query, data, stripe)
        if route == '/api/cms':
            action = data.get('action')
            if action == 'preview':
                document = cms.preview(db, data)
                return {'html': render_public_html(PUBLIC / 'index.html', 'preview', document,view=data.get('view','home')).decode()}
            upload = None
            if action in ('upload', 'replace'):
                if data.get('video') is True:
                    poster, video = cms.video.ingest(data.get('photo'))
                    upload = (*cms.thumbnail(poster), video)
                else:
                    upload = cms.thumbnail(product_photo(data.get('photo'), transparent=True))
            db.execute('BEGIN IMMEDIATE')
            current = self.user(db)
            require(current and current['role'] == 'admin', 'Administrator sign-in required.', 403)
            if action == 'autosave':
                return cms.recovery(db, self.session_id(), data)
            if action in ('prepare','prepareSchedule','compare'):
                document,result=cms.inspect_version(db,data,DEMO,self.session_id())
                if action!='compare':
                    view = 'page:' + result['page'] if result.get('page') else 'home'
                    result['html']=render_public_html(PUBLIC/'index.html','preview',document,view=view).decode()
                    audit(db,current,'CMS prepare',str(data['version']))
                return result
            target = cms.change(db, data, current['email'], DEMO, upload,self.session_id())
            reference = f"{data['id']} -> {target}" if action == 'replace' else target
            audit(db, current, 'CMS ' + action, reference)
            return cms.dashboard(db, DEMO, self.session_id()) | {'target': int(target)}
        if route == '/api/mcf':
            db.execute('BEGIN IMMEDIATE')
            current = self.user(db)
            require(current and current['role'] == 'admin', 'Dispatcher sign-in required.', 403)
            target = MCF.admin(db, data)
            audit(db, current, 'MCF ' + data['action'], target)
            return {'ok': True}
        if route in ('/api/login', '/api/signup'):
            if route == '/api/signup':
                row = enroll_demo_customer(db, data)
            else:
                email, password = email_field(data), field(data, 'password', 128)
                db.execute('BEGIN IMMEDIATE')
                row = db.execute('''SELECT id,salt,hash,role FROM users WHERE email=?
                                    AND salt IS NOT NULL AND hash IS NOT NULL AND NOT EXISTS(SELECT 1 FROM employees WHERE user_id=users.id AND active=0)''', (email,)).fetchone()
                salt = row['salt'] if row else '0' * 32
                digest = password_hash(password, salt)
                require(row and hmac.compare_digest(digest, row['hash']), 'Incorrect email or password.', 401)
                store.workspace.verify_staff(db,row,email,data)
                db.execute('DELETE FROM throttle WHERE bucket=?',(token_verifier(route + email),))
            if row['role'] in ('admin','driver','staff'):
                db.execute("INSERT INTO staff_signins(actor,user_id) VALUES(?,?)",(email,row["id"]))
            sid = token()
            now = int(time.time())
            prune_expired_credentials(db, now)
            db.execute('DELETE FROM sessions WHERE id=?', (self.session_id(),))
            db.execute('INSERT INTO sessions VALUES (?,?,?)', (token_verifier(sid), row['id'], now + SESSION_TTL))
            self.cookie = self.session_cookie(sid, SESSION_TTL)
            return {'role': row['role']}
        if route == '/api/logout':
            db.execute("DELETE FROM cms_recovery WHERE workspace=?", (cms.digest("editor recovery " + self.session_id()),))
            db.execute('DELETE FROM sessions WHERE id=?', (self.session_id(),))
            self.cookie = self.session_cookie('', 0)
            return {'ok': True}
        if route == '/api/checkout-quote':
            quote = checkout_quote(db, data, customer=user)
            store.retail.event(db, 'review')
            if quote['method'] == 'mcf':
                key = token()
                MCF.issue_quote(db, data, quote, key)
            else:
                key = token()
            store.retail.remember_review(db, key, store.retail.owner(user, self.basket_key()))
            quote['checkoutKey'] = key
            return quote
        if route == '/api/checkout':
            return checkout(db, data, user, self.basket_key())
        if route == '/api/manage-catalog':
            result = manage_catalog(db, data)
            audit(db,user,'Product '+data['action'],result.get('id') or data['id'])
            return result
        if route == '/api/manage-gallery':
            updated_media = store.gallery.change(db, data, upload, public_file)
            audit(db,user,'Gallery '+data['action'],data['id'])
            return {'ok': True, 'media': updated_media}
        if route in ('/api/manage-variant', '/api/coupons'):
            require(user and user['role'] == 'admin', 'Dispatcher sign-in required.', 403)
            if route == '/api/manage-variant':
                result = manage_variant(db, data)
                audit(db,user,'Variant saved',data['sku'].upper())
                return result
            code = field(data, 'code', 24).upper()
            require(not db.execute('SELECT 1 FROM promotions WHERE code=?',(code,)).fetchone(),'Promotion code already in use.')
            percent = data.get('percent')
            require(re.fullmatch(r'[A-Z0-9-]+', code) and type(percent) is int and 1 <= percent <= 90,
                    'Use a code with letters, numbers or hyphens and a percentage from 1 to 90.')
            db.execute('INSERT OR REPLACE INTO coupons VALUES (?,?,?)', (code, percent, data.get('active') is True))
            audit(db,user,'Discount saved',code)
            return {'ok': True}
        if route in ('/api/manage-locations', '/api/request-status'):
            require(user and user['role'] == 'admin', 'Dispatcher sign-in required.', 403)
            if route == '/api/request-status':
                ticket = field(data, 'id')
                status = field(data, 'status')
                require(status in ('New', 'In review', 'Closed'), 'Choose a valid status.')
                updated = db.execute('INSERT OR REPLACE INTO request_updates SELECT id,? FROM requests WHERE id=?',
                                     (status, ticket))
                require(updated.rowcount, 'Request not found.', 404)
                db.execute("UPDATE cases SET state=?,updated=CURRENT_TIMESTAMP WHERE reference=?",
                           ('Open' if status=='New' else status, ticket))
            elif data.get('action') == 'remove':
                db.execute('DELETE FROM locations WHERE id=?', (field(data, 'id'),))
            else:
                postcode = field(data, 'postcode', 10 if US else 4)
                if US:
                    store.market.zip_code(postcode)
                else:
                    require(re.fullmatch(r'[0-9]{4}', postcode), 'Enter an Australian postcode.')
                values = (field(data, 'name'), field(data, 'address'), postcode, field(data, 'hours'))
                if data.get('id'):
                    updated = db.execute('UPDATE locations SET name=?,address=?,postcode=?,hours=? WHERE id=?',
                                         (*values, field(data, 'id')))
                    require(updated.rowcount, 'Location not found.', 404)
                else:
                    db.execute('INSERT INTO locations VALUES (?,?,?,?,?)', (token(), *values))
            return {'ok': True}
        if route == '/api/demo-pay':
            require(DEMO, 'Demo payments are disabled.', 404)
            outcome = data.get('outcome', 'approve')
            require(outcome in ('approve', 'decline', 'cancel'), 'Choose a valid outcome.')
            tracking = field(data, 'token')
            db.execute('BEGIN IMMEDIATE')
            order = db.execute('SELECT * FROM orders WHERE tracking=?', (tracking,)).fetchone()
            require(order, 'Order tracking link not found.', 404)
            if outcome == 'approve':
                require(order['payment'] in ('pending', 'paid'), 'This checkout is closed.', 409)
                mark_paid(db, order, 'demo_' + order['id'])
            else:
                require(order['payment'] == 'pending', 'This checkout is closed.', 409)
                if outcome == 'cancel':
                    release_stock(db, order)
                    db.execute("UPDATE orders SET payment='cancelled',state='cancelled' WHERE id=?", (order['id'],))
                record(db, order['id'], 'Test payment declined' if outcome == 'decline' else 'Test checkout cancelled')
            return {'ok': True}
        if route == '/api/fulfillment':
            require(user and user['role'] in ('admin', 'driver'), 'Staff sign-in required.', 403)
            result = fulfill(db, user, data)
            audit(db,user,'Order '+data['action'],data['id'])
            return result
        if route == '/api/return':
            order = db.execute('SELECT * FROM orders WHERE tracking=?', (field(data, 'token'),)).fetchone()
            require(order and order['payment'] == 'paid' and order['state'] == 'delivered',
                    'A paid, delivered order is required to request a return.', 409)
            reason = field(data, 'reason', 500)
            update = db.execute('UPDATE orders SET return_reason=? WHERE id=? AND return_reason IS NULL', (reason, order['id']))
            require(update.rowcount, 'A return has already been requested for this order.', 409)
            store.desk.ticket(db,'Return',order['email'],reason,order['id'])
            record(db, order['id'], 'Return requested')
            return {'ok': True}
        if route == '/api/newsletter':
            db.execute('BEGIN IMMEDIATE')
            return store.marketing.respond(db,self.user(db),DEMO,data)
        if route == '/api/subscribe':
            email = email_field(data,demo_address=True)
            store.accounts.limit(db, 'subscribe'+email, 5)
            db.execute('BEGIN IMMEDIATE')
            store.marketing.subscribe(db,store.accounts.address(data,DEMO),int(time.time()))
            return {'ok': True}
        if route in ('/api/support', '/api/register', '/api/workshop', '/api/host', '/api/dealer', '/api/affiliate', '/api/warranty'):
            ticket = 'REQ-' + secrets.token_hex(5).upper()
            email = email_field(data, demo_address=True)
            if route=='/api/support' and not DEMO:
                store.accounts.limit(db,'support'+email,5)
            db.execute('INSERT INTO requests(id,kind,email,detail) VALUES (?,?,?,?)',
                       (ticket, route.removeprefix('/api/'), email, field(data, 'detail', 1000)))
            author = self.user(db)
            owner = author['id'] if author and author['role'] == 'customer' and author['email'] == email else None
            store.desk.ticket(db,route.removeprefix('/api/'),email,field(data,'detail',1000),
                              reference=ticket,customer_id=owner)
            if route=='/api/support':
                store.mail.enqueue(db,'support',email,detail=ticket)
            return {'id': ticket}
        raise Failure('Page not found.', 404)

def render_public_html(file, nonce='', preview=None, path='/', *, snapshot=None,view=None,page=None):
    html = file.read_text(encoding='utf-8')
    if US:
        html = html.replace('lang="en-AU"', 'lang="en-US"')
    for name in ('store-header', 'store-footer', 'panel'):
        marker = f'<!-- {name} -->'
        if name == 'panel' and preview is not None:
            html = html.replace(marker, '')
            continue
        if path == '/checkout' and name != 'panel':
            fragment = ('<a class="skip-link" href="#main-content">Skip to content</a>'
                        '<div class="checkout-brand wrap"><a href="/"><!-- wordmark --></a><a href="/cart">Return to cart</a></div>'
                        if name == 'store-header' else '')
            html = html.replace(marker, fragment) if fragment else html.replace('    ' + marker + '\n', '')
            continue
        if marker in html:
            fragment = (TEMPLATES / f'{name}.html').read_text(encoding='utf-8')
            html = html.replace(marker, fragment.rstrip())
    with closing(connect()) as db:
        db.execute('BEGIN')
        doc=preview or snapshot or cms.applied(db,DEMO)
        if file.name=='admin.html':
            html=html.replace('src="/cms.js"', f'src="/cms.js" nonce="{nonce}"')
        if view is None:
            view = 'home'
            if file.name == 'shop.html':
                if path.startswith('/products/'):
                    key = 'product:' + path[10:]
                    view = key if key in doc['templates'] else 'product'
                else:
                    view = {'/collections':'collection','/cart':'cart','/account':'account','/checkout':'checkout'}.get(path,'status')
        html=storefront(html,doc,nonce,preview is not None,view,DEMO)
        if US and path != '/checkout' and file.name != 'admin.html':
            info = store.market.profile(db)
            if info.get("showContact"):
                address = "{company} · {street}, {suburb}, {state} {postcode} · {email} · {phone}".format(**info)
                html = html.replace('</footer>', '<address class="public-contact">' + html_escape(address) + '</address></footer>')
        if path == '/checkout':
            links = ''.join('<a href="/pages/' + html_escape(p['slug']) + '" target="_blank" rel="noopener">' +
                            html_escape(p['title']) + '</a>' for p in cms.pages(doc).values() if p['type'] in cms.content.POLICY)
            if links:
                html = html.replace('</main>', '<div class="checkout-links">' + links + '</div></main>')
        if preview is None and file.name!='admin.html':
            html=store.marketing.metadata(db,html,path,SITE_URL,page,doc,public_file)
    return html.encode('utf-8')


class Gateway:
    """WSGI transport. Caddy overwrites the private client header on every request."""

    def __init__(self, env):
        self.path = urllib.parse.quote_from_bytes(env['PATH_INFO'].encode('latin-1'), safe='/')
        if env.get('QUERY_STRING'):
            self.path += '?' + env['QUERY_STRING']
        self.command = env['REQUEST_METHOD']
        self.headers = Message()
        for key, value in env.items():
            if key.startswith('HTTP_') or key in ('CONTENT_LENGTH', 'CONTENT_TYPE'):
                self.headers[key.removeprefix('HTTP_').replace('_', '-')] = value
        peer = ip_address(env['REMOTE_ADDR'])
        if peer.is_loopback and env.get('HTTP_X_STORE_CLIENT_IP'):
            peer = ip_address(env['HTTP_X_STORE_CLIENT_IP'])
        self.client_address = (str(peer), 0)
        self.rfile = env['wsgi.input']
        self.wfile = io.BytesIO()
        self.response_headers: list[tuple[str,str]] = []
        self.status = '500 Internal Server Error'

    def send_response(self, status):
        self.status = f'{status} {HTTPStatus(status).phrase}'

    def send_header(self, key, value):
        self.response_headers.append((key, value))

    def end_headers(self):
        pass


def application(env, start_response):
    if env.get('REQUEST_METHOD') not in ('GET', 'POST', 'HEAD'):
        start_response('405 Method Not Allowed', [('Allow','GET, HEAD, POST')])
        return []
    try:
        gateway = Gateway(env)
    except ValueError:
        start_response('400 Bad Request', [])
        return []
    head = gateway.command == 'HEAD'
    if head:
        gateway.command = 'GET'
    Application(gateway).handle_request()
    start_response(gateway.status, gateway.response_headers)
    return [] if head else [gateway.wfile.getvalue()]


class StorefrontServer(ThreadingHTTPServer):
    # Browsers can open several connections at once for scripts, images and fonts.
    request_queue_size = SOMAXCONN

    def handle_error(self, request, client_address):
        LOGGER.error('Storefront request connection failed.')

    def serve_forever(self, poll_interval=0.5):
        with Workers().running():
            super().serve_forever(poll_interval)


class Workers:
    @contextmanager
    def running(self):
        stop = Event()
        workers = []
        if not RESTORED_DEMO:
            workers.append(Thread(target=self.run_publications, args=(stop,)))
            workers.append(Thread(target=store.jobs.run,args=(connect,DEMO,SITE_URL,stop)))
            workers.append(Thread(target=store.mail.run, args=(connect, DEMO, SITE_URL, stop)))
        if DEMO:
            workers.append(Thread(target=self.run_demo_cleanup, args=(stop,)))
        else:
            workers.append(Thread(target=store.ops.run,args=(connect,DB_PATH,stop)))
        if not RESTORED_DEMO and MCF.cfg.mode != 'disabled':
            workers.append(Thread(target=MCF.run, args=(stop,)))
        for worker in workers:
            worker.start()
        try:
            yield
        finally:
            stop.set()
            for worker in workers:
                worker.join()

    def run_publications(self, stop):
        while not stop.is_set():
            try:
                with closing(connect()) as db, db:
                    db.execute("PRAGMA foreign_keys=ON")
                    if db.execute('SELECT 1 FROM releases WHERE due<=unixepoch()').fetchone():
                        db.execute('BEGIN IMMEDIATE')
                        store.supply.publish(db, int(time.time()))
                        db.commit()
                    if cms.run_due(db, DEMO, int(time.time())):
                        continue
            except Exception:  # noqa: BLE001 - retry after transient database errors
                LOGGER.error("Scheduled CMS publication failed. Retrying.")
            stop.wait(5)

    def run_demo_cleanup(self, stop):
        while not stop.wait(CLEANUP_INTERVAL):
            try:
                with closing(connect()) as db, db:
                    db.execute('BEGIN IMMEDIATE')
                    cleanup_demo_data(db, int(time.time()))
            except Exception:  # noqa: BLE001 - log no private SQLite details and retry
                LOGGER.error('Demo privacy cleanup failed. It will retry on the next scheduled run.')


if __name__ == '__main__':
    handler = logging.StreamHandler()
    handler.setFormatter(store.ops.Log())
    logging.basicConfig(handlers=[handler], level=logging.INFO)
    LOGGER.info('Storefront listening')
    host = '127.0.0.1'
    port = int(os.getenv('PORT', '3000'))
    if DEMO:
        with StorefrontServer((host, port), Handler) as server:
            server.serve_forever()
    else:
        from waitress import serve

        with Workers().running():
            serve(application, host=host, port=port, threads=8, ident='Storefront',
                  url_scheme='https', expose_tracebacks=False,
                  max_request_body_size=46_000_000, max_request_header_size=32768)
