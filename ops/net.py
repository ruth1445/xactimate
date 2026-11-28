import hashlib
import hmac
import ipaddress

from django.conf import settings


def _valid_ip(value):
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def client_ip(request):
    """Best-effort client address that a remote caller cannot trivially spoof.

    CF-Connecting-IP is trusted only while Cloudflare Access validation is enforced (a request carrying
    it must also carry a valid Access JWT). Otherwise X-Forwarded-For is read from the right, skipping
    only the configured number of trusted proxies, so a forged left-most entry is ignored.
    """
    meta = request.META
    if settings.CF_ACCESS_ENABLED:
        ip = _valid_ip(meta.get("HTTP_CF_CONNECTING_IP", ""))
        if ip:
            return ip
    count = settings.TRUSTED_PROXY_COUNT
    if count > 0:
        hops = [h for h in meta.get("HTTP_X_FORWARDED_FOR", "").split(",") if h.strip()]
        if len(hops) >= count:
            ip = _valid_ip(hops[-count])
            if ip:
                return ip
    return _valid_ip(meta.get("REMOTE_ADDR", "")) or "unknown"


def pseudonym(value, scope="id"):
    """Keyed, non-reversible identifier for logs and throttle keys (no raw usernames, emails or IPs)."""
    digest = hmac.new(settings.SECRET_KEY.encode(), f"{scope}:{value}".encode(), hashlib.sha256)
    return digest.hexdigest()
