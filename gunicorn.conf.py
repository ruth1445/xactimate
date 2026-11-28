"""Gunicorn settings for Render. Access logs record the path only (never query strings, which can
contain customer names or claim numbers from searches) and no request headers or cookies."""
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '10000')}"
workers = 1          # single SQLite writer process; threads give modest concurrency
threads = 4
timeout = 60
graceful_timeout = 30
keepalive = 5
limit_request_line = 4094
limit_request_fields = 100
limit_request_field_size = 8190
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOG_LEVEL", "info")
access_log_format = '"%(m)s %(U)s" %(s)s %(B)sB %(M)sms'
