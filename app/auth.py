"""Scrypt password verification and bounded ephemeral server-side sessions."""
import hashlib
import hmac
import secrets
import threading
import time

TTL = 8 * 60 * 60
THROTTLE_SECONDS = 15 * 60


def _derive(password, salt):
    return hashlib.scrypt(password.encode('utf-8'), salt=salt, n=16384, r=8, p=1, dklen=64, maxmem=64*1024*1024)


def hash_password(password):
    if not isinstance(password, str) or not 1 <= len(password) <= 1024:
        raise ValueError('Password must contain 1 to 1024 characters.')
    salt = secrets.token_bytes(16)
    return 'scrypt$16384$8$1$' + salt.hex() + '$' + _derive(password, salt).hex()


def parse_hash(encoded):
    try:
        algorithm, n, r, p, salt, digest = encoded.split('$')
        if (algorithm, n, r, p) != ('scrypt','16384','8','1'):
            raise ValueError()
        salt, digest = bytes.fromhex(salt), bytes.fromhex(digest)
        if len(salt) != 16 or len(digest) != 64:
            raise ValueError()
        return salt, digest
    except (ValueError, AttributeError):
        raise ValueError('A valid configured scrypt password hash is required.') from None


class Auth:
    def __init__(self, password_hash, secure=True):
        self.salt, self.digest = parse_hash(password_hash)
        self.secure = secure
        self.sessions = {}
        self.attempts = {}
        self.lock = threading.Lock()

    def _clean(self, now):
        self.sessions = {k:v for k,v in self.sessions.items() if v['expires'] > now}
        self.attempts = {k:v for k,v in self.attempts.items() if v[1] > now}

    def login(self, password, address):
        # Includes verification in the lock to bound concurrent scrypt memory/CPU.
        with self.lock:
            now = time.time()
            self._clean(now)
            count, deadline = self.attempts.get(address, (0, now + THROTTLE_SECONDS))
            if count >= 5 or len(self.attempts) >= 1024 or len(self.sessions) >= 1024:
                return None, 429
            self.attempts[address] = (count + 1, deadline)
            try:
                ok = hmac.compare_digest(_derive(password, self.salt), self.digest)
            except (UnicodeError, ValueError):
                ok = False
            if not ok:
                return None, 401
            self.attempts.pop(address, None)
            token = secrets.token_urlsafe(32)
            self.sessions[token] = dict(csrfToken=secrets.token_urlsafe(32), expires=now + TTL)
            return token, 200

    def session(self, token):
        with self.lock:
            self._clean(time.time())
            value = self.sessions.get(token)
            return dict(value) if value else None

    def logout(self, token):
        with self.lock:
            self.sessions.pop(token, None)

    def cookie(self, token='', clear=False):
        cookie = 'qv_session=' + token + '; Path=/; HttpOnly; SameSite=Strict; Max-Age=' + ('0' if clear else str(TTL))
        return cookie + ('; Secure' if self.secure else '')
