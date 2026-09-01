from fastapi import APIRouter, Depends, HTTPException, Header, Request
from sqlalchemy.orm import Session
import hmac

from app.config import settings
from app.database import get_db
from app.models import AppCredential
from app.schemas import LoginRequest, ChangeCredentialsRequest
from app import auth as auth_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _extract_token(authorization: str | None) -> str | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return authorization[len("Bearer "):].strip()


def _client_ip(request: Request) -> str:
    """
    Audit-B1 fix (31 Aug 2026): Render (like most PaaS) puts the app behind
    a reverse proxy, so request.client.host would be the proxy's internal
    address for every request, not the real caller -- which would make the
    lockout key identical for everyone and either lock out all users
    together or (if the proxy address itself somehow varies) never
    accumulate correctly. X-Forwarded-For's first entry is the original
    client per the standard convention Render's proxy follows. Falls back
    to request.client.host (e.g. for local/direct testing where there's no
    proxy) if the header isn't present.
    """
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def require_auth(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> None:
    """FastAPI dependency -- import and add to any router that isn't already
    covered by the app-wide auth middleware in main.py (which covers
    everything under /api/ except /api/auth/login, /api/auth/register-check,
    and /api/health). Kept here too in case a specific endpoint needs it
    directly."""
    token = _extract_token(authorization)
    if not auth_service.validate_session(db, token):
        raise HTTPException(401, "Not authenticated.")


@router.post("/login")
def login(req: LoginRequest, request: Request, db: Session = Depends(get_db)):
    # Audit-B1 fix (31 Aug 2026, full-codebase audit finding B1): login
    # previously had zero application-level protection against repeated
    # guesses -- see app/auth.py's is_locked_out/record_failed_attempt for
    # the rolling-window lockout this enforces. Checked BEFORE calling
    # authenticate() so a locked-out caller doesn't even cost a PBKDF2
    # hash (260,000 iterations) per attempt.
    ip = _client_ip(request)
    locked, minutes_left = auth_service.is_locked_out(db, ip)
    if locked:
        raise HTTPException(
            429,
            f"Too many failed login attempts. Try again in about {minutes_left} minute"
            f"{'s' if minutes_left != 1 else ''}.",
        )
    if not auth_service.authenticate(db, req.username, req.password):
        auth_service.record_failed_attempt(db, ip)
        raise HTTPException(401, "Incorrect username or password.")
    auth_service.clear_failed_attempts(db, ip)
    token = auth_service.create_session(db)
    return {"token": token}


@router.post("/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = _extract_token(authorization)
    if token:
        auth_service.revoke_session(db, token)
    return {"ok": True}


@router.get("/me")
def me(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = _extract_token(authorization)
    if not auth_service.validate_session(db, token):
        raise HTTPException(401, "Not authenticated.")
    cred = db.query(AppCredential).first()
    return {"username": cred.username if cred else None}


@router.post("/logout-all")
def logout_all(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Kicks out every logged-in session on every device/browser -- e.g. if
    Raahi suspects someone else has the login. The CALLER stays logged in
    (gets a fresh token back) since the point is removing OTHER access, not
    also logging yourself out."""
    token = _extract_token(authorization)
    if not auth_service.validate_session(db, token):
        raise HTTPException(401, "Not authenticated.")
    auth_service.revoke_all_sessions(db)
    new_token = auth_service.create_session(db)
    return {"ok": True, "token": new_token}


@router.post("/change-credentials")
def change_credentials(
    req: ChangeCredentialsRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    token = _extract_token(authorization)
    if not auth_service.validate_session(db, token):
        raise HTTPException(401, "Not authenticated.")
    if not hmac.compare_digest(req.owner_pin.strip(), settings.owner_pin):
        raise HTTPException(403, "Owner PIN is incorrect. This PIN is set in Render's Environment tab (OWNER_PIN) -- only you should know it.")
    cred = db.query(AppCredential).first()
    if not cred or not auth_service.verify_password(req.current_password, cred.password_salt, cred.password_hash):
        raise HTTPException(400, "Current password is incorrect.")
    if not req.new_username.strip() or not req.new_password:
        raise HTTPException(400, "New username and password can't be empty.")
    if len(req.new_password) < 6:
        raise HTTPException(400, "New password must be at least 6 characters.")
    auth_service.change_credentials(db, req.new_username, req.new_password)
    # Every session (including this one) was just revoked by change_credentials
    # -- issue a fresh one so the user making the change isn't immediately
    # logged out themselves.
    new_token = auth_service.create_session(db)
    return {"ok": True, "token": new_token}
