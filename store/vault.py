"""Read deployed secret files. Encrypt and authenticate off-host SQLite copies."""

import hashlib
import os
import re
import secrets
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGIC = b"STOREDB1"
CHUNK = 1024 * 1024
NAMES = (
    "ADMIN_PASSWORD",
    "DRIVER_PASSWORD",
    "ACCOUNT_SECRET",
    "ANET_LOGIN_ID",
    "ANET_TRANSACTION_KEY",
    "ANET_SIGNATURE_KEY",
    "STRIPE_SECRET_KEY",
    "STRIPE_WEBHOOK_SECRET",
    "MAIL_PASSWORD",
    "MAIL_EVENTS_KEY",
    "BACKUP_KEY",
    "SHIPPO_TOKEN",
    "METRICS_TOKEN",
    "STAFF_TOTP_KEYS_JSON",
)


def provision():
    directory = os.getenv("CREDENTIALS_DIRECTORY")
    if not directory:
        return
    for name in NAMES:
        path = Path(directory) / name
        if path.is_file():
            value = path.read_text(encoding="utf8").rstrip("\r\n")
            if not value or "\n" in value:
                raise SystemExit("Invalid secret file for " + name)
            os.environ[name] = value


def key():
    raw = os.getenv("BACKUP_KEY", "")
    if not re.fullmatch("[a-fA-F0-9]{64}", raw):
        raise ValueError("Set a private 32-byte hex BACKUP_KEY for the vault.")
    return bytes.fromhex(raw)


def unseal(source, destination):
    """Only expose a decrypted snapshot after authentication succeeds."""
    with source.open("rb") as raw:
        size = source.stat().st_size
        if raw.read(len(MAGIC)) != MAGIC or size < len(MAGIC) + 28:
            raise ValueError("Unreadable backup")
        nonce = raw.read(12)
        raw.seek(-16, 2)
        dec = Cipher(algorithms.AES(key()), modes.GCM(nonce, raw.read(16))).decryptor()
        dec.authenticate_additional_data(MAGIC)
        raw.seek(len(MAGIC) + 12)
        remaining = size - len(MAGIC) - 28
        with TemporaryDirectory(dir=destination.parent) as tmp:
            part = Path(tmp) / "verified.sqlite3"
            with part.open("xb") as out:
                while remaining:
                    buf = raw.read(min(CHUNK, remaining))
                    if not buf:
                        raise ValueError("Truncated backup")
                    remaining -= len(buf)
                    out.write(dec.update(buf))
                try:
                    out.write(dec.finalize())
                except InvalidTag:
                    raise ValueError("Backup authentication failed") from None
            os.link(part, destination)


def seal(source, folder):
    target = folder / (source.name + ".enc")
    nonce = secrets.token_bytes(12)
    enc = Cipher(algorithms.AES(key()), modes.GCM(nonce)).encryptor()
    enc.authenticate_additional_data(MAGIC)
    digest = hashlib.sha256()
    with NamedTemporaryFile(dir=folder, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(MAGIC + nonce)
            with source.open("rb") as src:
                while block := src.read(CHUNK):
                    digest.update(block)
                    out.write(enc.update(block))
            out.write(enc.finalize() + enc.tag)
            out.flush()
            os.fsync(out.fileno())
            out.close()
            with TemporaryDirectory(dir=source.parent) as local:
                restored = Path(local) / "test.sqlite3"
                unseal(temp, restored)
                with restored.open("rb") as copy:
                    if hashlib.file_digest(copy, "sha256").digest() != digest.digest():
                        raise ValueError("Restored bytes differ")
            if target.exists():
                raise FileExistsError("Backup already exists")
            temp.rename(target)
        finally:
            out.close()
            temp.unlink(missing_ok=True)
    return target
