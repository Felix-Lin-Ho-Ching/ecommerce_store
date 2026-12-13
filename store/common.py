"""Shared validation for storefront operations."""

import re


class Invalid(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def check(value, message="Invalid request.", status=400):
    if not value:
        raise Invalid(message, status)


def field(data, key, limit=160, optional=False):
    value = data.get(key, "")
    check(
        isinstance(value, str)
        and len(value) <= limit
        and (optional or value.strip())
        and not re.search(r"[\x00-\x08\x0b-\x1f<>]", value),
        f"Check {key}.",
    )
    return value.strip()


def number(data, key, minimum=1, maximum=2**53 - 1):
    value = str(data.get(key, ""))
    check(
        re.fullmatch(r"[0-9]{1,16}", value) and minimum <= int(value) <= maximum,
        f"Check {key}.",
    )
    return int(value)


def address(data, demo):
    email = field(data, "email", 254).lower()
    check(valid(email), "Check your email.")
    check(not demo or email.endswith(".test"), "Use a fictional .test address.")
    return email


def valid(email):
    return re.fullmatch(r"[a-zA-Z0-9_.+'-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", email or "")


def rows(db, sql, args=()):
    return [dict(r) for r in db.execute(sql, args)]
