"""
Single shared login for the whole app -- one username/password Raahi uses to
keep the site private, changeable from Settings once logged in. Not a
multi-user system; see AppCredential/AuthSession in models.py.

Password hashing uses only the Python standard library (hashlib.pbkdf2_hmac)
-- no new dependency (bcrypt/passlib) needed for a single-credential app.
Sessions are opaque random tokens stored server-side (not JWTs) so they can
be trivially revoked (e.g. on password change, every existing session is
deleted, logging out any other open session immediately).
"""
import datetime
import hashlib
import hmac
import os
import secrets

from sqlalchemy.orm import Session

from app.models import AppCredential, AuthSession, LoginAttempt
from app.services.lockout_logic import MAX_FAILED_ATTEMPTS, LOCKOUT_WINDOW_MINUTES, evaluate_lockout

SESSION_LIFETIME_DAYS = 30
PBKDF2_ITERATIONS = 260_000

# Audit-B1 fix (31 Aug 2026): rolling-window login lockout. After
# MAX_FAILED_ATTEMPTS failed logins from the same client IP within
# LOCKOUT_WINDOW_MINUTES, further attempts from that IP are rejected (429)
# until the oldest failed attempt in the window ages out -- a natural,
# self-healing lockout rather than a fixed timer that needs its own reset
# logic. This does not defend against a distributed attack spread across
# many IPs (documented as a known residual limitation in the audit, same
# honest framing as everywhere else in this codebase) -- it stops the far
# more common single-source brute-force/credential-stuffing case, which
# previously had zero application-level barrier. The actual threshold/
# window constants and decision arithmetic live in
# app/services/lockout_logic.py (kept DB-free so it's unit-testable in a
# sandbox with no sqlalchemy installed -- see that module's own docstring
# and tests/test_login_lockout.py), re-exported here so every other caller
# in this file can keep using MAX_FAILED_ATTEMPTS/LOCKOUT_WINDOW_MINUTES
# from this module as before.

# First-run default -- only used to seed the AppCredential row if none exists
# yet (fresh database). Override via env vars so the real default isn't
# whatever happens to be committed in this file. CHANGE THIS IMMEDIATELY
# after first login, from Settings -- this default is not a secret.
DEFAULT_USERNAME = os.environ.get("INITIAL_ADMIN_USERNAME", "raahi")
DEFAULT_PASSWORD = os.environ.get("INITIAL_ADMIN_PASSWORD", "raahigeo2026")


def _hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PBKDF2_ITERATIONS)
    return digest.hex(), salt


def verify_password(password: str, salt: str, expected_hash: str) -> bool:
    computed, _ = _hash_password(password, salt)
    return hmac.compare_digest(computed, expected_hash)


def ensure_default_credential(db: Session) -> None:
    """Called once at startup. Seeds the single credential row if the table is empty --
    safe to call every startup, it's a no-op once a credential exists."""
    if db.query(AppCredential).first() is not None:
        return
    password_hash, salt = _hash_password(DEFAULT_PASSWORD)
    db.add(AppCredential(id=1, username=DEFAULT_USERNAME, password_hash=password_hash, password_salt=salt))
    db.commit()


def authenticate(db: Session, username: str, password: str) -> bool:
    cred = db.query(AppCredential).first()
    if cred is None:
        return False
    # Constant-time-ish: still verify password hash even on username mismatch,
    # so response timing doesn't reveal whether the username was right.
    username_ok = hmac.compare_digest(username.strip(), cred.username)
    password_ok = verify_password(password, cred.password_salt, cred.password_hash)
    return username_ok and password_ok


def _lockout_cutoff() -> datetime.datetime:
    return datetime.datetime.utcnow() - datetime.timedelta(minutes=LOCKOUT_WINDOW_MINUTES)


def is_locked_out(db: Session, ip_address: str) -> tuple[bool, int]:
    """
    Returns (locked, minutes_until_retry). Counts failed attempts from this
    IP within the last LOCKOUT_WINDOW_MINUTES; locked once that count
    reaches MAX_FAILED_ATTEMPTS. minutes_until_retry is how long until the
    OLDEST attempt in that count ages out of the window (rounded up), i.e.
    how soon the count will drop back below the threshold on its own --
    always 0 when not locked. See app/services/lockout_logic.py's
    evaluate_lockout() for the actual decision arithmetic (kept DB-free and
    separately unit-tested there).
    """
    cutoff = _lockout_cutoff()
    recent = (
        db.query(LoginAttempt)
        .filter(LoginAttempt.ip_address == ip_address, LoginAttempt.attempted_at >= cutoff)
        .all()
    )
    return evaluate_lockout([row.attempted_at for row in recent], datetime.datetime.utcnow())


def record_failed_attempt(db: Session, ip_address: str) -> None:
    # Opportunistic cleanup of old rows (any IP, not just this one) so this
    # table never grows unbounded for a low-traffic single-credential app --
    # cheap since it only ever deletes rows already outside anyone's
    # lockout window, and runs on the same request that's already writing.
    db.query(LoginAttempt).filter(LoginAttempt.attempted_at < _lockout_cutoff()).delete()
    db.add(LoginAttempt(ip_address=ip_address))
    db.commit()


def clear_failed_attempts(db: Session, ip_address: str) -> None:
    db.query(LoginAttempt).filter(LoginAttempt.ip_address == ip_address).delete()
    db.commit()


def create_session(db: Session) -> str:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.datetime.utcnow() + datetime.timedelta(days=SESSION_LIFETIME_DAYS)
    db.add(AuthSession(token=token, expires_at=expires_at))
    db.commit()
    return token


def validate_session(db: Session, token: str | None) -> bool:
    if not token:
        return False
    session = db.query(AuthSession).filter(AuthSession.token == token).first()
    if session is None:
        return False
    if session.expires_at < datetime.datetime.utcnow():
        db.delete(session)
        db.commit()
        return False
    return True


def revoke_session(db: Session, token: str) -> None:
    db.query(AuthSession).filter(AuthSession.token == token).delete()
    db.commit()


def revoke_all_sessions(db: Session) -> None:
    """Called on password change -- logs out every other open session immediately."""
    db.query(AuthSession).delete()
    db.commit()


def change_credentials(db: Session, new_username: str, new_password: str) -> None:
    cred = db.query(AppCredential).first()
    password_hash, salt = _hash_password(new_password)
    cred.username = new_username.strip()
    cred.password_hash = password_hash
    cred.password_salt = salt
    db.commit()
    revoke_all_sessions(db)
