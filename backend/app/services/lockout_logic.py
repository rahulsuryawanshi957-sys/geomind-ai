"""
Audit-B1 fix (31 Aug 2026 full-codebase audit -- "No rate-limiting /
lockout on login"): the pure decision logic for the login rolling-window
lockout, deliberately kept free of any SQLAlchemy/DB import -- same
convention this project already uses in app/services/calculators.py and
app/services/pile_calculator.py (see their own module docstrings) for
exactly the same reason: the actual arithmetic (the part most likely to
have an off-by-one or boundary bug) needs to be unit-testable without a
database or fastapi/sqlalchemy installed, which this sandbox has neither
of. app/auth.py imports MAX_FAILED_ATTEMPTS, LOCKOUT_WINDOW_MINUTES, and
evaluate_lockout() from here and wraps them with the real DB query
(is_locked_out/record_failed_attempt/clear_failed_attempts) -- see that
module for the DB-touching half, which could not be executed by any test
in this sandbox and should be smoke-tested live instead (see
tests/test_login_lockout.py's own docstring for the exact live check).
"""
import datetime

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_WINDOW_MINUTES = 15


def evaluate_lockout(attempt_times: list, now: datetime.datetime) -> tuple[bool, int]:
    """
    `attempt_times` is every failed-attempt timestamp already known to be
    within the lockout window (caller's job to filter that, e.g. via a
    `WHERE attempted_at >= cutoff` query) -- any order, this sorts itself.
    Returns (locked, minutes_until_retry): locked once
    len(attempt_times) >= MAX_FAILED_ATTEMPTS; minutes_until_retry is how
    long until the OLDEST attempt in that list ages out of the window
    (rounded up to at least 1 while locked), i.e. how soon the count will
    drop back below the threshold on its own -- always 0 when not locked.
    """
    if len(attempt_times) < MAX_FAILED_ATTEMPTS:
        return False, 0
    oldest_in_window = min(attempt_times)
    retry_at = oldest_in_window + datetime.timedelta(minutes=LOCKOUT_WINDOW_MINUTES)
    minutes_left = max(1, int((retry_at - now).total_seconds() // 60) + 1)
    return True, minutes_left
