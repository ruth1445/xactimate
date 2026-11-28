"""Cloudflare Access JWT validation at the origin.

Cloudflare Access adds a signed `Cf-Access-Jwt-Assertion` header to every request it lets through.
Validating it here means a request that reaches the origin some other way (e.g. the onrender.com
hostname, or a forged Cloudflare header) is rejected, closing the gateway-bypass path.
"""
import logging
import threading

import jwt

log = logging.getLogger("ops.cloudflare")
HEADER = "HTTP_CF_ACCESS_JWT_ASSERTION"
_clients = {}
_lock = threading.Lock()


class AccessDenied(Exception):
    """Raised with a short, non-sensitive reason code."""


def _client(team_domain):
    with _lock:
        if team_domain not in _clients:
            _clients[team_domain] = jwt.PyJWKClient(
                f"https://{team_domain}/cdn-cgi/access/certs", cache_keys=True, lifespan=3600, timeout=5)
        return _clients[team_domain]


def signing_key_for(token, team_domain):
    """Fetch (and cache) the team's public signing key matching the token's key id."""
    return _client(team_domain).get_signing_key_from_jwt(token).key


def validate_access_token(token, *, team_domain, audience, allowed_emails, leeway=30):
    """Return the authorized e-mail address, or raise AccessDenied. Fails closed on every error."""
    if not token:
        raise AccessDenied("missing-token")
    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError:
        raise AccessDenied("malformed-token") from None
    if header.get("alg") != "RS256":
        raise AccessDenied("unexpected-algorithm")
    try:
        key = signing_key_for(token, team_domain)
    except (jwt.PyJWKClientError, jwt.InvalidTokenError, OSError):
        raise AccessDenied("signing-key-unavailable") from None
    try:
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=audience,
                            issuer=f"https://{team_domain}", leeway=leeway,
                            options={"require": ["exp", "iat", "iss", "aud"]})
    except jwt.ExpiredSignatureError:
        raise AccessDenied("expired-token") from None
    except jwt.InvalidAudienceError:
        raise AccessDenied("wrong-audience") from None
    except jwt.InvalidIssuerError:
        raise AccessDenied("wrong-issuer") from None
    except jwt.InvalidTokenError:
        raise AccessDenied("invalid-token") from None
    email = str(claims.get("email", "")).strip().lower()
    if not email or email not in allowed_emails:
        raise AccessDenied("identity-not-allowed")
    return email
