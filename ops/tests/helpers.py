import os
import subprocess
import sys
from pathlib import Path

PASSWORD = "Correct-horse-battery-9"
GOOD_SECRET = "k" * 20 + "Zq9!xR2#mW7$pL4^vB8&nH3*tJ6(yF1)"
REPO = Path(__file__).resolve().parents[2]


def production_env(tmp_dir, **overrides):
    """A complete, valid production environment pointing at a temporary data directory."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("DJANGO_", "CF_ACCESS_", "RENDER", "BACKUP_", "PRIVATE_FILES", "DATABASE_"))}
    env.update({
        "DJANGO_SECRET_KEY": GOOD_SECRET,
        "DJANGO_ALLOWED_HOSTS": "estimates.example.com",
        "DJANGO_CSRF_TRUSTED_ORIGINS": "https://estimates.example.com",
        "DATABASE_PATH": str(Path(tmp_dir) / "db.sqlite3"),
    })
    env.update(overrides)
    return {k: v for k, v in env.items() if v is not None}


def run_django(env, code=None, args=None):
    """Run Django in a fresh interpreter (settings are evaluated at import time)."""
    command = [sys.executable, "-c", "import django; django.setup()\n" + code] if code else \
        [sys.executable, "manage.py", *args]
    env = {**env, "DJANGO_SETTINGS_MODULE": "config.settings"}
    return subprocess.run(command, cwd=REPO, env=env, capture_output=True, text=True, timeout=120)
