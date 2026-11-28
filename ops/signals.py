import logging
import time

from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver

from . import throttle
from .net import pseudonym

log = logging.getLogger("ops.auth")


@receiver(user_login_failed)
def on_login_failed(sender, credentials, request=None, **kwargs):
    if request is None:
        return
    username = credentials.get("username", "")
    locked = throttle.record_failure(request, username)
    log.warning("Sign-in failed user=%s locked=%s", pseudonym(username.strip().lower(), "log-user")[:12], locked)


@receiver(user_logged_in)
def on_logged_in(sender, request, user, **kwargs):
    if request is None:
        return
    throttle.clear(request, user.get_username())
    if hasattr(request, "session"):
        now = int(time.time())
        request.session["_ops_auth_started"] = now
        request.session["_ops_last_activity"] = now
    log.info("Sign-in succeeded user=%s", pseudonym(user.get_username().lower(), "log-user")[:12])
