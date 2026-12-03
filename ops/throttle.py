"""Persistent login rate limiting keyed by username and by client address."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import LoginThrottle
from .net import client_ip, pseudonym


def _keys(request, username):
    keys = [("ip", pseudonym(client_ip(request), "login-ip"), settings.LOGIN_FAILURE_LIMIT_IP)]
    username = (username or "").strip().lower()
    if username:
        keys.append(("user", pseudonym(username, "login-user"), settings.LOGIN_FAILURE_LIMIT_USER))
    return keys


def seconds_locked(request, username):
    """Seconds until sign-in is allowed again for this username/address (0 when not locked)."""
    now = timezone.now()
    hashes = [k for _, k, _ in _keys(request, username)]
    until = (LoginThrottle.objects.filter(key__in=hashes, locked_until__gt=now)
             .order_by("-locked_until").values_list("locked_until", flat=True).first())
    return max(1, int((until - now).total_seconds()) + 1) if until else 0


def record_failure(request, username):
    now = timezone.now()
    window = timedelta(seconds=settings.LOGIN_FAILURE_WINDOW_SECONDS)
    locked = False
    with transaction.atomic():
        for scope, key, limit in _keys(request, username):
            row, _ = LoginThrottle.objects.select_for_update().get_or_create(
                key=key, defaults={"scope": scope, "window_started": now})
            expired_lock = row.locked_until is not None and row.locked_until <= now
            if expired_lock or now - row.window_started > window:
                row.failures, row.window_started, row.locked_until = 0, now, None
            row.failures += 1
            if row.failures >= limit:
                row.locked_until = now + timedelta(seconds=settings.LOGIN_LOCKOUT_SECONDS)
                locked = True
            row.save()
        LoginThrottle.objects.filter(updated_at__lt=now - timedelta(days=1)).delete()
    return locked


def clear(request, username):
    LoginThrottle.objects.filter(key__in=[k for _, k, _ in _keys(request, username)]).delete()
