"""The operator permit list is independent of everything editable through the website."""

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

CATEGORIES = ("Puzzles", "Building Sets", "Plush Toys", "Board Games")
TOY_NAMES = {
    "Puzzles": r"\b(puzzles?|jigsaws?)\b",
    "Building Sets": r"\b(building (sets?|blocks?)|construction sets?|bricks?)\b",
    "Plush Toys": r"\b(plush|teddy|stuffed)\b",
    "Board Games": r"\bboard games?\b",
}
MARKETS = {"A39IBJ37TRP1C6": "fe", "ATVPDKIKX0DER": "na", "A1F83G8C2ARO7P": "eu"}
# Secondary veto only. Approval requires a reviewed identity and an exact inventory match.
RESTRICTED = re.compile(
    r"weapon|blaster|nerf|dart|gun|rifle|ammo|ammunition|projectile|firearm|pistol|"
    r"crossbow|shooter|launcher|sword|knife|explosive|airsoft|paintball|archery|"
    r"firework|taser|grenade|restricted|hazmat|replica|alcohol|tobacco|vape",
    re.IGNORECASE,
)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Permit:
    variant: str
    category: str
    fingerprint: str
    sellerSku: str
    asin: str
    title: str


def permits(path):
    if not path:
        return {}
    try:
        file = Path(path).resolve()
        if file.is_relative_to(Path(__file__).resolve().parents[1] / "public"):
            raise ValueError
        entries = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(entries, list):
            raise TypeError
        result: dict[str, Permit] = {}
        seen: set[str] = set()
        for entry in entries:
            item = Permit(**entry)
            if (
                not all(isinstance(v, str) and v and v == v.strip() for v in entry.values())
                or item.category not in CATEGORIES
                or not re.search(TOY_NAMES[item.category], item.title, re.IGNORECASE)
                or not re.fullmatch(r"(?:toy|item|variant)-[0-9a-f]{20}", item.variant)
                or not re.fullmatch(r"[a-f0-9]{64}", item.fingerprint)
                or not re.fullmatch(r"[A-Za-z0-9._-]{1,40}", item.sellerSku)
                or not re.fullmatch(r"[A-Z0-9]{10}", item.asin)
                or not item.title.isprintable()
                or len(item.title) > 300
                or RESTRICTED.search(item.title + " " + item.sellerSku)
                or item.variant in result
                or item.sellerSku.casefold() in seen
            ):
                raise ValueError
            seen.add(item.sellerSku.casefold())
            result[item.variant] = item
        return result
    except (OSError, ValueError, TypeError, AttributeError, RuntimeError):
        raise ValueError("Invalid MCF_APPROVALS_FILE or duplicate approval.") from None


@dataclass(frozen=True)
class Config:
    mode: str
    market: str
    region: str
    scope: str
    approvals: dict[str, Permit]
    timeout: int
    service: str
    credentials: tuple = field(repr=False)
    smtp: tuple = field(repr=False)

    @property
    def country(self):
        return {"ATVPDKIKX0DER":"US","A39IBJ37TRP1C6":"AU"}[self.market]

    @property
    def currency(self):
        return "USD" if self.country=="US" else "AUD"

    @property
    def endpoint(self):
        if self.mode not in ("production", "sandbox"):
            raise RuntimeError("Offline modes have no network endpoint.")
        prefix = "sandbox." if self.mode == "sandbox" else ""
        return f"https://{prefix}sellingpartnerapi-{self.region}.amazon.com"

    @classmethod
    def load(cls, demo, country="AU"):
        env = os.environ
        mode = env.get("MCF_MODE", "disabled")
        expected = {"US":"ATVPDKIKX0DER", "AU":"A39IBJ37TRP1C6"}[country]
        market = env.get("MCF_MARKETPLACE_ID", expected)
        region = env.get("MCF_REGION", MARKETS[expected])
        service = env.get("MCF_SERVICE_ID", "")
        account = env.get("MCF_SELLER_ID", "")
        if (
            mode not in ("disabled", "mock", "sandbox", "production")
            or market != expected
            or MARKETS.get(market) != region
            or not re.fullmatch(r"[A-Za-z0-9_-]{0,40}", service)
        ):
            raise ValueError("Invalid MCF mode, marketplace, region or service.")
        timeout = env.get("MCF_TIMEOUT_SECONDS", "10")
        if not re.fullmatch(r"[1-9]|[12][0-9]|30", timeout):
            raise ValueError("MCF_TIMEOUT_SECONDS must be 1–30.")
        approved = {} if mode == "disabled" else permits(env.get("MCF_APPROVALS_FILE"))
        credentials: tuple[str, ...] = ()
        smtp: tuple[str, ...] = ()
        if mode in ("sandbox", "production"):
            credentials = tuple(
                env.get("MCF_LWA_" + key, "") for key in ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN")
            )
            if not re.fullmatch("[A-Z0-9]{4,32}", account) or not all(
                re.fullmatch(r"[!-~]{8,4096}", v) for v in credentials
            ):
                raise ValueError("MCF requires a seller ID and complete LWA credentials.")
        if mode in ("mock", "sandbox") and not demo:
            raise ValueError("Mock and sandbox require a separate fictional demo database.")
        if mode == "production":
            if (
                demo
                or env.get("DEMO_MODE") != "0"
                or env.get("MCF_PRODUCTION_ENABLED") != "1"
                # Pin the grant recorded by the operator at seller self-authorisation.
                # The Sellers API confirms participation but does not return seller IDs.
                or env.get("MCF_VERIFIED_GRANT_SHA256") != digest([account, market, credentials[0], credentials[2]])
                or not approved
                or env.get("MCF_FULFILLMENT_ROLE_APPROVED") != "1"
                or not env.get("STRIPE_SECRET_KEY", "").startswith(("sk_live_", "rk_live_"))
            ):
                raise ValueError(
                    "Production MCF requires live payments, explicit approval and approved mappings."
                )
        elif env.get("MCF_PRODUCTION_ENABLED", "0") != "0":
            raise ValueError("Production flag conflicts with MCF mode.")
        if env.get("MCF_EMAIL_ENABLED", "0") != "0":
            smtp = tuple(env.get("MCF_SMTP_" + k, "") for k in ("HOST", "USER", "PASSWORD", "FROM"))
            if (
                mode != "production"
                or env.get("MCF_EMAIL_ENABLED") != "1"
                or not all(smtp)
                or not re.fullmatch(r"[a-zA-Z0-9.-]+", smtp[0])
                or not re.fullmatch(r"[\w.+-]+@[\w.-]+\.[A-Za-z]+", smtp[3])
            ):
                raise ValueError("Shipment email requires production and complete SMTP settings.")
        scope = digest([mode, market, account, service])
        return cls(mode, market, region, scope, approved, int(timeout), service, credentials, smtp)
