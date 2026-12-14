"""Small, fixed-origin SP-API transport. No order mutation is replayed on an ambiguous response."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from http.client import HTTPException
from threading import Lock

from .config import Config

OUTBOUND = "/fulfillment/outbound/2026-07-04"
INVENTORY = "/fba/inventory/v1/summaries"
PARTICIPATIONS = "/sellers/v1/marketplaceParticipations"
TOKEN_URL = "https://api.amazon.com/auth/o2/token"


class Problem(Exception):
    """Only fixed, non-sensitive error codes cross the transport boundary."""

    def __init__(self, code, retry=False, delay=0):
        super().__init__(code)
        self.code = code
        self.retry = retry
        self.delay = delay


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def exchange(request, timeout):
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=timeout) as response:
            raw = response.read(4_194_305)
            if len(raw) > 4_194_304:
                raise Problem("invalid_response")
            body = json.loads(raw) if raw else {}
            if not isinstance(body, dict):
                raise Problem("invalid_response")
            return response.status, body
    except urllib.error.HTTPError as exc:
        with exc:
            wait = exc.headers.get("Retry-After", "") if exc.headers else ""
            delay = int(wait) if wait.isascii() and wait.isdecimal() and len(wait) <= 6 else 0
            code = {
                401: "unauthorized",
                403: "permission",
                404: "not_found",
                409: "conflict",
                429: "rate_limit",
            }.get(exc.code, "provider_failure" if exc.code >= 500 else "rejected")
            raise Problem(code, exc.code >= 500 or exc.code in (408, 429), delay) from None
    except (OSError, HTTPException):
        raise Problem("network", True) from None
    except (ValueError, RecursionError):
        raise Problem("invalid_response") from None


class Amazon:
    def __init__(self, cfg: Config, send=exchange):
        if cfg.mode not in ("production", "sandbox"):
            raise ValueError("An online configuration is required.")
        self.cfg = cfg
        self.send = send
        self.lock = Lock()
        self.access = ""
        self.expires = 0.0
        self.limits: dict[str, float] = {}
        self.verified_until = 0.0
        self.verification_lock = Lock()

    def token(self, expired=""):
        with self.lock:
            if self.access and expired != self.access and time.monotonic() < self.expires:
                return self.access
            client, secret, refresh = self.cfg.credentials
            payload = urllib.parse.urlencode(
                {
                    "grant_type": "refresh_token",
                    "client_id": client,
                    "client_secret": secret,
                    "refresh_token": refresh,
                }
            ).encode()
            req = urllib.request.Request(
                TOKEN_URL, payload, {"Content-Type": "application/x-www-form-urlencoded"}
            )
            start = time.monotonic()
            status, body = self.send(req, self.cfg.timeout)
            access, ttl = body.get("access_token"), body.get("expires_in")
            if (
                status != 200
                or type(ttl) is not int
                or ttl <= 0
                or not isinstance(access, str)
                or not access
                or not access.isascii()
                or not access.isprintable()
            ):
                raise Problem("authentication")
            self.access = access
            self.verified_until = 0.0
            self.expires = start + min(3600, ttl) - min(60, ttl / 2)
            return access

    def verify_marketplace(self, access):
        # Sellers v1 supports the Amazon Fulfillment role. Limit participation
        # lookups, but never carry verification across a token refresh.
        with self.verification_lock:
            if access == self.access and time.monotonic() < self.verified_until:
                return
            result = self.call("participation", "GET", PARTICIPATIONS)
            try:
                matches = [r for r in result["payload"] if r["marketplace"]["id"] == self.cfg.market]
                valid = (
                    len(matches) == 1
                    and matches[0]["marketplace"]["countryCode"] == self.cfg.country
                    and matches[0]["marketplace"]["defaultCurrencyCode"] == self.cfg.currency
                    and matches[0]["participation"]["isParticipating"] is True
                    and matches[0]["participation"]["hasSuspendedListings"] is False
                )
            except (TypeError, KeyError):
                raise Problem("invalid_response") from None
            if not valid:
                raise Problem("merchant_inactive")
            with self.lock:
                if access != self.access:
                    raise Problem("token_changed", True)
                self.verified_until = min(self.expires, time.monotonic() + 300)

    def call(self, operation, method, path, body=None, statuses=(200,)):
        access = self.token()
        for attempt in range(2):
            if self.cfg.mode == "production" and operation != "participation":
                self.verify_marketplace(access)
            with self.lock:
                now = time.monotonic()
                wait = self.limits.get(operation, 0) - now
                if wait > 1:
                    raise Problem("rate_limit", True, int(wait) + 1)
                self.limits[operation] = max(now, now + wait) + 0.5
            if wait > 0:
                time.sleep(wait)
            headers = {
                "x-amz-access-token": access,
                "Content-Type": "application/json",
                "User-Agent": "Foamfield/1.0 (Language=Python/3.12)",
                "x-amz-date": datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
            }
            if self.cfg.service and path.startswith(OUTBOUND):
                headers["x-amzn-fulfillment-service-id"] = self.cfg.service
            request = urllib.request.Request(
                self.cfg.endpoint + path,
                None if body is None else json.dumps(body).encode(),
                headers,
                method=method,
            )
            try:
                status, response = self.send(request, self.cfg.timeout)
                if status not in statuses or response.get("errors"):
                    raise Problem("invalid_response")
                return response
            except Problem as error:
                if error.code == "unauthorized" and attempt == 0:
                    access = self.token(access)
                    continue
                if error.code == "rate_limit":
                    with self.lock:
                        self.limits[operation] = time.monotonic() + max(2, error.delay)
                raise
        raise Problem("authentication")

    def inventory(self, permits):
        rows = []
        for index in range(0, len(permits), 50):
            chunk = permits[index : index + 50]
            params = {
                "details": "true",
                "granularityType": "Marketplace",
                "granularityId": self.cfg.market,
                "marketplaceIds": self.cfg.market,
                "sellerSkus": ",".join(p.sellerSku for p in chunk),
            }
            for _ in range(20):
                response = self.call("inventory", "GET", INVENTORY + "?" + urllib.parse.urlencode(params))
                payload = response["payload"]
                granularity = payload["granularity"]
                if granularity["granularityType"] != "Marketplace" or granularity["granularityId"] != self.cfg.market:
                    raise Problem("identity")
                rows.extend(payload["inventorySummaries"])
                cursor = (response.get("pagination") or {}).get("nextToken")
                if not cursor:
                    break
                params["nextToken"] = cursor
            else:
                raise Problem("pagination")
        return rows

    def preview(self, body):
        return self.call("preview", "POST", OUTBOUND + "/previews", body)

    def create(self, body):
        return self.call("create", "POST", OUTBOUND + "/orders", body, (200, 202))

    def get(self, ref):
        return self.call(
            "get", "GET", OUTBOUND + "/orders/" + urllib.parse.quote(ref, safe="") + "?shipments=INCLUDE"
        )

    def cancel(self, ref):
        return self.call(
            "cancel",
            "PUT",
            OUTBOUND + "/orders/" + urllib.parse.quote(ref, safe="") + "/cancel",
            statuses=(202,),
        )
