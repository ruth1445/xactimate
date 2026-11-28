from django.db import models


class LoginThrottle(models.Model):
    """Failed sign-in counter. `key` is an HMAC of the scope and value; raw usernames/IPs are never stored."""

    key = models.CharField(max_length=64, unique=True)
    scope = models.CharField(max_length=8)
    failures = models.PositiveIntegerField(default=0)
    window_started = models.DateTimeField()
    locked_until = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.scope} throttle"
