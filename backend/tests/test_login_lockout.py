"""
Regression test for Audit finding B1 (31 Aug 2026 full-codebase audit --
"No rate-limiting / lockout on login"), fixed the same day.

Tests app/services/lockout_logic.py's `evaluate_lockout()` -- the pure,
DB-free decision function that app/auth.py's `is_locked_out()` calls after
fetching a list of failed-attempt timestamps from the database.
`is_locked_out()` itself, and `record_failed_attempt()`/
`clear_failed_attempts()` in app/auth.py, all touch a real SQLAlchemy
`Session` and so cannot be exercised in this sandbox (no `sqlalchemy`
installed, no network to install it -- the same standing limitation
documented throughout this project's test suite, e.g.
test_foundation_design_suite.py's own docstring). `evaluate_lockout()`
lives in its own sqlalchemy-free module specifically so the actual lockout
ARITHMETIC -- the part most likely to have an off-by-one or boundary bug --
has real test coverage despite that limitation. The DB-touching wiring
around it (the two queries in is_locked_out, the insert in
record_failed_attempt, the delete in clear_failed_attempts, and the
request-level plumbing in app/routers/auth.py's login()) is simple enough
to review by reading, but was NOT executed by any test here -- Raahi
should smoke-test the real lockout live (5 wrong-password attempts in a
row on the live login page, then confirm a 6th is rejected with 429)
rather than trust this file alone for that part.

Run from backend/:
    pytest tests/test_login_lockout.py -v
"""
import sys
import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.lockout_logic import evaluate_lockout, MAX_FAILED_ATTEMPTS, LOCKOUT_WINDOW_MINUTES

NOW = datetime.datetime(2026, 8, 31, 12, 0, 0)


def _minutes_ago(m):
    return NOW - datetime.timedelta(minutes=m)


def test_zero_attempts_not_locked():
    locked, minutes = evaluate_lockout([], NOW)
    assert locked is False
    assert minutes == 0


def test_one_fewer_than_threshold_not_locked():
    attempts = [_minutes_ago(1) for _ in range(MAX_FAILED_ATTEMPTS - 1)]
    locked, minutes = evaluate_lockout(attempts, NOW)
    assert locked is False
    assert minutes == 0


def test_exactly_threshold_attempts_locks():
    attempts = [_minutes_ago(1) for _ in range(MAX_FAILED_ATTEMPTS)]
    locked, minutes = evaluate_lockout(attempts, NOW)
    assert locked is True
    assert minutes > 0


def test_more_than_threshold_still_locks():
    attempts = [_minutes_ago(1) for _ in range(MAX_FAILED_ATTEMPTS + 10)]
    locked, minutes = evaluate_lockout(attempts, NOW)
    assert locked is True


def test_retry_countdown_based_on_oldest_attempt_in_window():
    """The lockout should release based on the OLDEST attempt in the
    window aging out, not the newest -- this is what makes it a
    self-healing rolling window instead of a lockout that resets every
    time a locked-out caller tries again (which would let an attacker who
    keeps trying stay locked out forever, but would also let a caller who
    stops for a moment get an inconsistent countdown)."""
    # Oldest attempt was LOCKOUT_WINDOW_MINUTES - 2 minutes ago -> releases
    # in exactly 2 real minutes; the deliberately-conservative ceiling
    # rounding (`+1`, so a caller is never told "0 minutes left" while
    # still locked) reports that as 3.
    attempts = [_minutes_ago(LOCKOUT_WINDOW_MINUTES - 2)] + [
        _minutes_ago(1) for _ in range(MAX_FAILED_ATTEMPTS - 1)
    ]
    locked, minutes = evaluate_lockout(attempts, NOW)
    assert locked is True
    assert minutes == 3


def test_never_returns_zero_or_negative_minutes_while_locked():
    """Boundary case: oldest attempt is RIGHT at the edge of the window.
    Real callers only ever pass attempts already filtered to be within
    the window (is_locked_out's own DB query does that filtering), so
    this simulates the tightest legal case that filter would still
    allow through -- must still report a sane minutes_left, never 0 or
    negative (which would look like "not locked" to a caller checking
    truthiness of the second value, even though `locked` is True)."""
    attempts = [_minutes_ago(LOCKOUT_WINDOW_MINUTES - 0.001)] + [
        _minutes_ago(1) for _ in range(MAX_FAILED_ATTEMPTS - 1)
    ]
    locked, minutes = evaluate_lockout(attempts, NOW)
    assert locked is True
    assert minutes >= 1


def test_order_of_attempts_list_does_not_matter():
    """The function must find the OLDEST attempt regardless of the order
    the caller's list happens to be in -- a real DB query has no
    guaranteed order unless explicitly sorted, so this must not assume
    one."""
    attempts_shuffled = [
        _minutes_ago(1), _minutes_ago(LOCKOUT_WINDOW_MINUTES - 3), _minutes_ago(2), _minutes_ago(1.5), _minutes_ago(1),
    ]
    locked, minutes = evaluate_lockout(attempts_shuffled, NOW)
    assert locked is True
    assert 2 <= minutes <= 4


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
