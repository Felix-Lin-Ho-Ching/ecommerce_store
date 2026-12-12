"""Credential primitives shared by the storefront and offline demo recovery."""

import hashlib
import secrets


def token():
    return secrets.token_urlsafe(24)


def token_verifier(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
