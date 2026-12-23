import hashlib
import hmac

from core.exceptions import ConfigNotValid


def read_session_key(config):
    """
    Key for signing the session cookies.

    server.secret_key in config.py, or, if not set, a key derived from jwt.secret.
    The derived key is the same in all uwsgi workers and survives restarts.
    """
    key=config.get('server', {}).get('secret_key')
    if key:
        return key

    secret=config.get('jwt', {}).get('secret')
    if not secret:
        raise ConfigNotValid("config.py: server.secret_key or jwt.secret is required")

    return hmac.new(secret.encode('utf-8'), b"restapi session cookie", hashlib.sha256).hexdigest()
