"""Password-based login, revocable opaque sessions and company membership roles.

Development keeps legacy API calls open unless auth is explicitly required.
Set HOLDING_SMART_ENV=production to require bearer authentication for company
operations. Never expose the development server to an untrusted network.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import time
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from .database import connect, is_postgres
from .idempotency import _claim_idempotency, _complete_idempotency

router = APIRouter(prefix="/api/auth", tags=["authentication"])
bearer_scheme = HTTPBearer(auto_error=False)
PASSWORD_ITERATIONS = 310_000
SESSION_TTL_SECONDS = 12 * 60 * 60
LOGIN_FAILURE_WINDOW_SECONDS = 900
LOGIN_LOCKOUT_SECONDS = 900
MAX_EMAIL_LOGIN_FAILURES = 5
MAX_IP_LOGIN_FAILURES = 20
# A fixed PBKDF2 hash with a zero digest is used for unknown accounts so the
# password-verification cost does not disclose whether an email is registered.
_DUMMY_PASSWORD_HASH = (
    "pbkdf2_sha256$310000$AAAAAAAAAAAAAAAAAAAAAA==$"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
)

ROLE_LEVEL = {
    # Service-only role; normal company API authorization treats it as below user.
    "document_reconciler": -1,
    "document_ocr_worker": -1,
    "user": 0,
    "specialist": 1,
    "manager": 2,
    "senior_manager": 3,
}


def auth_required() -> bool:
    # PostgreSQL always requires authenticated, tenant-scoped requests.
    environment = os.getenv("HOLDING_SMART_ENV", "development").lower()
    explicitly_enabled = os.getenv("HOLDING_SMART_AUTH_REQUIRED", "false").lower() == "true"
    return is_postgres() or environment == "production" or explicitly_enabled


def initialize_auth() -> None:
    if is_postgres():
        return
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS auth_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS company_memberships (
            user_id INTEGER NOT NULL REFERENCES auth_users(id),
            company_id TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN (
                'user','specialist','manager','senior_manager',
                'document_reconciler','document_ocr_worker'
            )),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(user_id, company_id, role)
        );
        CREATE INDEX IF NOT EXISTS ix_company_memberships_company
            ON company_memberships(company_id, user_id);
        CREATE TABLE IF NOT EXISTS auth_sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES auth_users(id),
            expires_at INTEGER NOT NULL,
            revoked_at INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_auth_sessions_user
            ON auth_sessions(user_id, expires_at);
        CREATE TABLE IF NOT EXISTS auth_login_throttle (
            key_hash TEXT PRIMARY KEY,
            failed_attempts INTEGER NOT NULL CHECK(failed_attempts >= 0),
            window_started_at INTEGER NOT NULL,
            locked_until INTEGER NOT NULL DEFAULT 0,
            updated_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ix_auth_login_throttle_updated
            ON auth_login_throttle(updated_at);
        """)
        # Migrate existing local databases without dropping existing memberships.
        membership_schema = db.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='company_memberships'"
        ).fetchone()
        if membership_schema and "document_ocr_worker" not in membership_schema["sql"]:
            db.execute("PRAGMA foreign_keys=OFF")
            try:
                db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE company_memberships_upgrade (
                    user_id INTEGER NOT NULL REFERENCES auth_users(id),
                    company_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN (
                        'user','specialist','manager','senior_manager',
                        'document_reconciler','document_ocr_worker'
                    )),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(user_id, company_id, role)
                );
                INSERT INTO company_memberships_upgrade(user_id,company_id,role,created_at)
                    SELECT user_id,company_id,role,created_at FROM company_memberships;
                DROP TABLE company_memberships;
                ALTER TABLE company_memberships_upgrade RENAME TO company_memberships;
                CREATE INDEX ix_company_memberships_company
                    ON company_memberships(company_id, user_id);
                COMMIT;
                """)
            except Exception:
                db.rollback()
                raise
            finally:
                db.execute("PRAGMA foreign_keys=ON")


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return "pbkdf2_sha256$\u007b\u007d$\u007b\u007d$\u007b\u007d".format(
        PASSWORD_ITERATIONS,
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(derived).decode("ascii"),
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_text, digest_text = stored.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected = base64.urlsafe_b64decode(digest_text.encode("ascii"))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def set_authenticated_user_context(db, user_id: int) -> None:
    """Set a short-lived HMAC-signed user context for PostgreSQL identity RLS."""
    if not is_postgres():
        return
    signing_secret = os.getenv("HOLDING_RLS_SECRET", "")
    if len(signing_secret) < 64:
        raise HTTPException(503, "کلید امضای هویت در تنظیمات سرویس موجود نیست")
    issued_at = str(int(time.time()))
    message = f"user:{user_id}:{issued_at}".encode("utf-8")
    signature = hmac.new(
        signing_secret.encode("utf-8"), message, hashlib.sha256
    ).hexdigest()
    for setting, value in (
        ("holding.user_id", str(user_id)),
        ("holding.user_issued_at", issued_at),
        ("holding.user_signature", signature),
    ):
        db.execute("SELECT set_config(?, ?, true)", (setting, value))


def create_user_membership(
    email: str, full_name: str, password: str, company_id: str, role: str
) -> int:
    normalized_email = email.strip().lower()
    if role not in ROLE_LEVEL:
        raise ValueError("Unknown role.")
    password_hash = hash_password(password)
    provisioner_url = os.getenv("DATABASE_PROVISIONER_URL", "").strip()
    with connect(provisioner_url or None) as db:
        existing = db.execute(
            "SELECT id FROM auth_users WHERE email=?", (normalized_email,)
        ).fetchone()
        if existing:
            user_id = existing["id"]
        else:
            if is_postgres():
                inserted = db.execute(
                    """INSERT INTO auth_users(email,full_name,password_hash)
                       VALUES(?,?,?) RETURNING id""",
                    (normalized_email, full_name.strip(), password_hash),
                ).fetchone()
                user_id = inserted["id"]
            else:
                cur = db.execute(
                    "INSERT INTO auth_users(email,full_name,password_hash) VALUES(?,?,?)",
                    (normalized_email, full_name.strip(), password_hash),
                )
                user_id = cur.lastrowid
        db.execute(
            """INSERT INTO company_memberships(user_id,company_id,role)
               VALUES(?,?,?) ON CONFLICT(user_id,company_id,role) DO NOTHING""",
            (user_id, company_id.strip(), role),
        )
        return int(user_id)


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _login_throttle_entries(email: str, client_ip: str) -> list[tuple[str, int]]:
    source_secret = os.getenv("HOLDING_RLS_SECRET", "").strip()
    if not source_secret:
        environment = os.getenv("HOLDING_SMART_ENV", "development").lower()
        if is_postgres() or environment == "production":
            raise HTTPException(503, "کلید امنیتی سازمان برای محدودسازی ورود تنظیم نشده است")
        source_secret = "local-development-only-source-secret-change-before-deployment"
    source = source_secret.encode("utf-8")
    if len(source) < 32:
        raise HTTPException(503, "کلید امنیتی سازمان باید حداقل ۳۲ بایت باشد")
    # Domain separation derives a throttle-only key from the existing RLS secret.
    secret = hmac.new(source, b"holding-login-throttle-v1", hashlib.sha256).digest()
    email_hash = hmac.new(secret, ("email:" + email).encode(), hashlib.sha256).hexdigest()
    ip_hash = hmac.new(secret, ("ip:" + client_ip).encode(), hashlib.sha256).hexdigest()
    return [(email_hash, MAX_EMAIL_LOGIN_FAILURES), (ip_hash, MAX_IP_LOGIN_FAILURES)]


def _login_lockout_until(
    db, entries: list[tuple[str, int]], now: int
) -> tuple[int, int]:
    # The first bucket is account-scoped; the second is client-IP-scoped.
    lockouts: list[int] = []
    for key_hash, _ in entries:
        row = db.execute(
            "SELECT locked_until FROM auth_login_throttle WHERE key_hash=?",
            (key_hash,),
        ).fetchone()
        lockouts.append(int(row["locked_until"]) if row else 0)
    db.execute("DELETE FROM auth_login_throttle WHERE updated_at < ?", (now - 86400,))
    return lockouts[0], lockouts[1]


def _record_login_failure(
    db, entries: list[tuple[str, int]], now: int
) -> tuple[int, int]:
    lockouts: list[int] = []
    reset_before = now - LOGIN_FAILURE_WINDOW_SECONDS
    for key_hash, threshold in entries:
        db.execute(
            """INSERT INTO auth_login_throttle(key_hash,failed_attempts,window_started_at,locked_until,updated_at)
               VALUES(?,1,?,0,?)
               ON CONFLICT(key_hash) DO UPDATE SET
                 failed_attempts=CASE WHEN auth_login_throttle.window_started_at <= ? THEN 1 ELSE auth_login_throttle.failed_attempts+1 END,
                 window_started_at=CASE WHEN auth_login_throttle.window_started_at <= ? THEN excluded.window_started_at ELSE auth_login_throttle.window_started_at END,
                 locked_until=CASE
                   WHEN auth_login_throttle.locked_until > excluded.updated_at THEN auth_login_throttle.locked_until
                   WHEN (CASE WHEN auth_login_throttle.window_started_at <= ? THEN 1 ELSE auth_login_throttle.failed_attempts+1 END) >= ?
                     THEN excluded.updated_at + ?
                   ELSE 0 END,
                 updated_at=excluded.updated_at""",
            (
                key_hash, now, now, reset_before, reset_before, reset_before,
                threshold, LOGIN_LOCKOUT_SECONDS,
            ),
        )
        row = db.execute(
            "SELECT locked_until FROM auth_login_throttle WHERE key_hash=?",
            (key_hash,),
        ).fetchone()
        lockouts.append(int(row["locked_until"]) if row else 0)
    return lockouts[0], lockouts[1]


def _clear_login_failures(db, entries: list[tuple[str, int]]) -> None:
    # A successful login resets only that account's counter. Keep the shared
    # client-IP bucket intact so one valid account cannot erase other failures.
    if entries:
        db.execute(
            "DELETE FROM auth_login_throttle WHERE key_hash=?",
            (entries[0][0],),
        )


def authenticate_token(token: str) -> dict[str, Any] | None:
    digest = _token_digest(token)
    now = int(time.time())
    with connect() as db:
        if is_postgres():
            row = db.execute(
                "SELECT * FROM holding_private.resolve_active_session(?,?)",
                (digest, now),
            ).fetchone()
        else:
            row = db.execute(
                """SELECT u.id AS user_id,u.email,u.full_name,s.token_hash
                   FROM auth_sessions s JOIN auth_users u ON u.id=s.user_id
                   WHERE s.token_hash=? AND s.revoked_at IS NULL
                     AND s.expires_at>? AND u.is_active=1""",
                (digest, now),
            ).fetchone()
        return dict(row) if row else None


async def current_actor_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any] | None:
    if credentials is None:
        if auth_required():
            raise HTTPException(
                status_code=401,
                detail="احراز هویت لازم است",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return None
    actor = authenticate_token(credentials.credentials)
    if actor is None:
        raise HTTPException(
            status_code=401,
            detail="نشست نامعتبر یا منقضی است",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return actor


async def require_actor(
    actor: dict[str, Any] | None = Depends(current_actor_optional),
) -> dict[str, Any]:
    if actor is None:
        raise HTTPException(401, "برای این عملیات ورود لازم است")
    return actor


def _company_roles(db, actor: dict[str, Any], company_id: str) -> set[str]:
    if is_postgres():
        set_authenticated_user_context(db, int(actor["user_id"]))
    rows = db.execute(
        "SELECT role FROM company_memberships WHERE user_id=? AND company_id=?",
        (actor["user_id"], company_id),
    ).fetchall()
    roles = {str(row["role"]) for row in rows}
    if not roles:
        raise HTTPException(403, "کاربر به اطلاعات این شرکت دسترسی ندارد")
    return roles


def _bind_signed_company_context(db, actor: dict[str, Any], company_id: str) -> None:
    if not is_postgres():
        return
    signing_secret = os.getenv("HOLDING_RLS_SECRET", "")
    issued_at = str(int(time.time()))
    message = f"{company_id}:{actor['user_id']}:{issued_at}".encode("utf-8")
    signature = hmac.new(
        signing_secret.encode("utf-8"), message, hashlib.sha256
    ).hexdigest()
    for setting, value in (
        ("holding.company_id", company_id),
        ("holding.user_id", str(actor["user_id"])),
        ("holding.issued_at", issued_at),
        ("holding.signature", signature),
    ):
        db.execute("SELECT set_config(?, ?, true)", (setting, value))


def authorize_company(
    db, actor: dict[str, Any] | None, company_id: str, minimum_role: str = "user"
) -> None:
    if actor is None:
        if is_postgres() or auth_required():
            raise HTTPException(401, "احراز هویت برای دسترسی شرکت الزامی است")
        return
    if minimum_role not in ROLE_LEVEL:
        raise ValueError("Unknown minimum role.")
    roles = _company_roles(db, actor, company_id)
    highest = max((ROLE_LEVEL[role] for role in roles), default=-1)
    if highest < ROLE_LEVEL[minimum_role]:
        raise HTTPException(403, "نقش کاربر برای انجام این عملیات کافی نیست")
    _bind_signed_company_context(db, actor, company_id)


def authorize_document_reconciliation(
    db, actor: dict[str, Any] | None, company_id: str
) -> None:
    """Only a dedicated tenant service identity or senior manager may reconcile."""
    if actor is None:
        if is_postgres() or auth_required():
            raise HTTPException(401, "احراز هویت برای بازیابی اسناد الزامی است")
        return
    roles = _company_roles(db, actor, company_id)
    if "document_reconciler" not in roles and "senior_manager" not in roles:
        raise HTTPException(403, "این هویت مجوز بازیابی اسناد شرکت را ندارد")
    _bind_signed_company_context(db, actor, company_id)


def canonical_document_ocr_worker_actor(
    db, actor: dict[str, Any] | None, company_id: str
) -> dict[str, Any] | None:
    """Authorize the exclusive OCR service identity and resolve its canonical email.

    The worker is deliberately not a specialist. It can only claim/maintain OCR
    leases, read its pinned source document, and write derived OCR provenance.
    Enqueue/status and human-review routes retain their existing specialist or
    manager gates.
    """
    if actor is None:
        if is_postgres() or auth_required():
            raise HTTPException(401, "هویت سرویس OCR برای پردازش الزامی است")
        return None

    try:
        user_id = int(actor["user_id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(401, "شناسه هویت سرویس OCR معتبر نیست") from exc
    if user_id <= 0:
        raise HTTPException(401, "شناسه هویت سرویس OCR معتبر نیست")

    # A configured user ID is not a credential. Revalidate the bearer session
    # for every worker operation so revocation and expiry interrupt long jobs.
    token_hash = actor.get("token_hash")
    if not isinstance(token_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", token_hash):
        raise HTTPException(401, "نشست معتبر برای هویت سرویس OCR ارائه نشده است")
    now = int(time.time())
    if is_postgres():
        session = db.execute(
            "SELECT * FROM holding_private.resolve_active_session(?,?)",
            (token_hash, now),
        ).fetchone()
    else:
        session = db.execute(
            """SELECT u.id AS user_id,u.email,u.full_name,s.token_hash
               FROM auth_sessions s JOIN auth_users u ON u.id=s.user_id
               WHERE s.token_hash=? AND s.revoked_at IS NULL
                 AND s.expires_at>? AND u.is_active=1""",
            (token_hash, now),
        ).fetchone()
    if session is None or int(session["user_id"]) != user_id:
        raise HTTPException(401, "نشست سرویس OCR نامعتبر، منقضی یا لغوشده است")

    service_actor = {"user_id": user_id}
    roles = _company_roles(db, service_actor, company_id)
    if roles != {"document_ocr_worker"}:
        raise HTTPException(403, "هویت سرویس OCR باید فقط نقش اختصاصی پردازش OCR را داشته باشد")

    if is_postgres():
        row = db.execute(
            "SELECT holding_private.current_authenticated_user_email() AS email"
        ).fetchone()
    else:
        row = session
    email = str(row["email"] or "").strip().lower() if row else ""
    if not email:
        raise HTTPException(403, "حساب سرویس OCR فعال یا قابل شناسایی نیست")

    _bind_signed_company_context(db, service_actor, company_id)
    canonical_actor = dict(actor)
    canonical_actor["user_id"] = user_id
    canonical_actor["email"] = email
    canonical_actor["token_hash"] = token_hash
    return canonical_actor


def authorize_document_write_worker(
    db, actor: dict[str, Any] | None, company_id: str
) -> None:
    """Allow document internals to run for specialists and the dedicated worker."""
    if actor is None:
        if is_postgres() or auth_required():
            raise HTTPException(401, "احراز هویت برای عملیات سند الزامی است")
        return
    roles = _company_roles(db, actor, company_id)
    if not roles.intersection({"specialist", "manager", "senior_manager", "document_reconciler"}):
        raise HTTPException(403, "نقش کاربر برای عملیات سند کافی نیست")
    _bind_signed_company_context(db, actor, company_id)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=12, max_length=200)


class AdminSessionRevocationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_id: str = Field(min_length=1, max_length=80)
    target_user_id: int = Field(gt=0)


@router.post("/login")
def login(payload: LoginRequest, request: Request):
    email = str(payload.email).strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    entries = _login_throttle_entries(email, client_ip)
    now = int(time.time())
    failed_credentials = False
    account_locked_until = 0
    ip_locked_until = 0
    login_result: dict[str, Any] | None = None

    with connect() as db:
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")
        account_locked_until, ip_locked_until = _login_lockout_until(db, entries, now)
        if ip_locked_until <= now and account_locked_until <= now:
            if is_postgres():
                user = db.execute(
                    "SELECT * FROM holding_private.lookup_active_user_by_email(?)",
                    (email,),
                ).fetchone()
            else:
                user = db.execute(
                    "SELECT * FROM auth_users WHERE email=? AND is_active=1", (email,)
                ).fetchone()

            password_hash = (
                user["password_hash"] if user is not None else _DUMMY_PASSWORD_HASH
            )
            password_matches = verify_password(payload.password, password_hash)
            if user is None or not password_matches:
                failed_credentials = True
                account_locked_until, ip_locked_until = _record_login_failure(
                    db, entries, now
                )
            else:
                set_authenticated_user_context(db, int(user["id"]))
                if is_postgres():
                    locked = db.execute(
                        "SELECT holding_private.lock_user_for_session_issue(?,?) AS allowed",
                        (int(user["id"]), password_hash),
                    ).fetchone()
                    session_allowed = bool(locked and locked["allowed"])
                else:
                    locked = db.execute(
                        """UPDATE auth_users SET password_hash=password_hash
                           WHERE id=? AND password_hash=? AND is_active=1""",
                        (int(user["id"]), password_hash),
                    )
                    session_allowed = locked.rowcount == 1

                if not session_allowed:
                    failed_credentials = True
                    account_locked_until, ip_locked_until = _record_login_failure(
                        db, entries, now
                    )
                else:
                    _clear_login_failures(db, entries)
                    token = secrets.token_urlsafe(48)
                    expiry = now + SESSION_TTL_SECONDS
                    db.execute(
                        "INSERT INTO auth_sessions(token_hash,user_id,expires_at) VALUES(?,?,?)",
                        (_token_digest(token), user["id"], expiry),
                    )
                    memberships = db.execute(
                        "SELECT company_id,role FROM company_memberships WHERE user_id=? ORDER BY company_id,role",
                        (user["id"],),
                    ).fetchall()
                    login_result = {
                        "access_token": token,
                        "token_type": "bearer",
                        "expires_at": expiry,
                        "user": {
                            "id": user["id"],
                            "email": user["email"],
                            "full_name": user["full_name"],
                            "memberships": [dict(row) for row in memberships],
                        },
                    }
        elif account_locked_until > now:
            # Keep account lockout indistinguishable from invalid credentials;
            # only the shared IP bucket emits a rate-limit response.
            failed_credentials = True

    if ip_locked_until > now:
        retry_after = max(1, ip_locked_until - int(time.time()))
        raise HTTPException(
            429,
            "تعداد تلاش‌های ورود از این نشانی بیش از حد مجاز است؛ کمی بعد دوباره تلاش کنید",
            headers={"Retry-After": str(retry_after)},
        )
    if failed_credentials or account_locked_until > now:
        raise HTTPException(
            401,
            "ایمیل یا گذرواژه نادرست است",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if login_result is None:
        raise HTTPException(503, "ورود در حال حاضر امکان‌پذیر نیست")
    return login_result


@router.get("/me")
def me(actor: dict[str, Any] = Depends(require_actor)):
    with connect() as db:
        set_authenticated_user_context(db, int(actor["user_id"]))
        memberships = db.execute(
            "SELECT company_id,role FROM company_memberships WHERE user_id=? ORDER BY company_id,role",
            (actor["user_id"],),
        ).fetchall()
    return {
        "id": actor["user_id"],
        "email": actor["email"],
        "full_name": actor["full_name"],
        "memberships": [dict(row) for row in memberships],
    }


@router.post("/logout")
def logout(actor: dict[str, Any] = Depends(require_actor)):
    with connect() as db:
        set_authenticated_user_context(db, int(actor["user_id"]))
        revoked_at = int(time.time())
        if is_postgres():
            db.execute(
                "SELECT holding_private.revoke_current_session(?,?)",
                (actor["token_hash"], revoked_at),
            )
        else:
            db.execute(
                "UPDATE auth_sessions SET revoked_at=? WHERE token_hash=? AND revoked_at IS NULL",
                (revoked_at, actor["token_hash"]),
            )
    return {"status": "logged_out"}


@router.post("/logout-all")
def logout_all(actor: dict[str, Any] = Depends(require_actor)):
    """Revoke every active session owned by the authenticated account."""
    user_id = int(actor["user_id"])
    revoked_at = int(time.time())
    with connect() as db:
        set_authenticated_user_context(db, user_id)
        if is_postgres():
            row = db.execute(
                "SELECT holding_private.revoke_user_sessions(?,?) AS revoked_count",
                (user_id, revoked_at),
            ).fetchone()
            revoked_count = int(row["revoked_count"]) if row else 0
        else:
            cursor = db.execute(
                """UPDATE auth_sessions
                   SET revoked_at=?
                   WHERE user_id=? AND revoked_at IS NULL""",
                (revoked_at, user_id),
            )
            revoked_count = max(0, int(cursor.rowcount))
    return {
        "status": "logged_out_everywhere",
        "revoked_sessions": revoked_count,
    }


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    actor: dict[str, Any] = Depends(require_actor),
):
    """Change the current password, revoke every session, and audit all memberships."""
    user_id = int(actor["user_id"])
    now = int(time.time())
    correlation_id = secrets.token_hex(16)

    with connect() as db:
        if is_postgres():
            set_authenticated_user_context(db, user_id)
            user = db.execute(
                "SELECT id,password_hash "
                "FROM holding_private.lookup_active_user_by_email(?)",
                (actor["email"],),
            ).fetchone()
            if user is None or int(user["id"]) != user_id:
                raise HTTPException(401, "نشست معتبر نیست؛ دوباره وارد شوید")
        else:
            # Serialize password changes with session issuance on SQLite.
            db.execute("BEGIN IMMEDIATE")
            user = db.execute(
                """SELECT u.id,u.password_hash
                   FROM auth_users u
                   JOIN auth_sessions s ON s.user_id=u.id
                   WHERE u.id=? AND s.token_hash=? AND s.revoked_at IS NULL
                     AND s.expires_at>? AND u.is_active=1""",
                (user_id, actor["token_hash"], now),
            ).fetchone()
            if user is None:
                raise HTTPException(401, "نشست معتبر نیست؛ دوباره وارد شوید")

        expected_hash = str(user["password_hash"])
        if not verify_password(payload.current_password, expected_hash):
            raise HTTPException(401, "گذرواژه فعلی نادرست است")
        if verify_password(payload.new_password, expected_hash):
            raise HTTPException(422, "گذرواژه جدید باید با گذرواژه فعلی متفاوت باشد")

        new_password_hash = hash_password(payload.new_password)
        if is_postgres():
            row = db.execute(
                """SELECT holding_private.change_own_password_and_revoke_sessions(
                       ?,?,?,?,?,?
                   ) AS revoked_sessions""",
                (
                    user_id,
                    actor["token_hash"],
                    expected_hash,
                    new_password_hash,
                    now,
                    now,
                ),
            ).fetchone()
            revoked_sessions = int(row["revoked_sessions"]) if row else -2
            if revoked_sessions == -1:
                raise HTTPException(
                    409, "اطلاعات حساب هم‌زمان تغییر کرده است؛ دوباره تلاش کنید"
                )
            if revoked_sessions == -2:
                raise HTTPException(401, "نشست معتبر نیست؛ دوباره وارد شوید")
        else:
            updated = db.execute(
                """UPDATE auth_users
                   SET password_hash=?
                   WHERE id=? AND password_hash=? AND is_active=1""",
                (new_password_hash, user_id, expected_hash),
            )
            if updated.rowcount != 1:
                raise HTTPException(
                    409, "اطلاعات حساب هم‌زمان تغییر کرده است؛ دوباره تلاش کنید"
                )
            revoked = db.execute(
                """UPDATE auth_sessions SET revoked_at=?
                   WHERE user_id=? AND revoked_at IS NULL""",
                (now, user_id),
            )
            revoked_sessions = max(0, int(revoked.rowcount))

        # Keep credential material out of every audit record.
        from .audit import write_audit

        memberships = db.execute(
            "SELECT company_id FROM company_memberships WHERE user_id=? ORDER BY company_id",
            (user_id,),
        ).fetchall()
        for membership in memberships:
            company_id = str(membership["company_id"])
            authorize_company(db, actor, company_id, "user")
            write_audit(
                db,
                company_id=company_id,
                actor=actor,
                entity_type="user",
                entity_id=user_id,
                action="auth.password_changed",
                details={"revoked_sessions": revoked_sessions},
                correlation_id=correlation_id,
            )

    return {
        "status": "password_changed",
        "revoked_sessions": revoked_sessions,
        "relogin_required": True,
    }


def _admin_session_error(exc: Exception) -> None:
    """Translate the deliberately narrow SECURITY DEFINER error contract."""
    state = getattr(exc, "sqlstate", None)
    if state == "42501":
        raise HTTPException(403, "برای مدیریت نشست اعضا در این شرکت مجوز کافی ندارید") from exc
    if state == "P0002":
        raise HTTPException(404, "عضو در شرکت انتخاب‌شده یافت نشد") from exc
    if state == "22023":
        raise HTTPException(409, "این حساب به دلیل عضویت چندشرکتی یا انتخاب حساب جاری قابل ابطال نیست") from exc
    raise exc


@router.get("/company-members")
def list_company_members(
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] = Depends(require_actor),
):
    """List only members of one company for its senior manager's session panel."""
    if actor is None:
        raise HTTPException(401, "احراز هویت برای مدیریت نشست اعضا الزامی است")
    with connect() as db:
        authorize_company(db, actor, company_id, "senior_manager")
        if is_postgres():
            try:
                rows = db.execute(
                    "SELECT * FROM holding_private.list_company_member_sessions(?)",
                    (company_id,),
                ).fetchall()
            except Exception as exc:
                _admin_session_error(exc)
        else:
            now = int(time.time())
            rows = db.execute(
                """SELECT u.id AS user_id,u.email,u.full_name,u.is_active,
                          (SELECT GROUP_CONCAT(role, ',') FROM (
                               SELECT DISTINCT role FROM company_memberships
                               WHERE user_id=u.id AND company_id=?
                               ORDER BY role
                           )) AS roles,
                          (SELECT COUNT(*) FROM auth_sessions s
                           WHERE s.user_id=u.id AND s.revoked_at IS NULL
                             AND s.expires_at>?) AS active_session_count,
                          (SELECT COUNT(DISTINCT m2.company_id)
                           FROM company_memberships m2 WHERE m2.user_id=u.id)
                              AS membership_company_count
                   FROM company_memberships m
                   JOIN auth_users u ON u.id=m.user_id
                   WHERE m.company_id=?
                   GROUP BY u.id,u.email,u.full_name,u.is_active
                   ORDER BY LOWER(u.full_name),u.id""",
                (company_id, now, company_id),
            ).fetchall()

    result = []
    for row in rows:
        item = dict(row)
        roles = item.get("roles") or []
        if isinstance(roles, str):
            roles = sorted({value for value in roles.split(",") if value})
        else:
            roles = list(roles)
        raw_session_count = int(item.get("active_session_count") or 0)
        is_multi_company = bool(
            item.get("is_multi_company", int(item.get("membership_company_count") or 0) > 1)
        )
        user_id = int(item["user_id"])
        item["user_id"] = user_id
        item["roles"] = roles
        # Session activity and exact membership cardinality are account-wide.
        # Do not disclose cross-company activity/counts from a subsidiary panel.
        item["active_session_count"] = None if is_multi_company else raw_session_count
        item.pop("membership_company_count", None)
        item.pop("is_multi_company", None)
        item["is_active"] = bool(item["is_active"])
        item["can_revoke_sessions"] = (
            user_id != int(actor["user_id"])
            and not is_multi_company
            and raw_session_count > 0
        )
        result.append(item)
    return result


@router.post("/company-members/{target_user_id}/revoke-sessions")
def revoke_company_member_sessions(
    target_user_id: int,
    company_id: str = Query(min_length=1, max_length=80),
    actor: dict[str, Any] = Depends(require_actor),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=16, max_length=128
    ),
):
    """Revoke a single-company member's sessions with safe retry recovery."""
    if target_user_id <= 0:
        raise HTTPException(422, "شناسه عضو نامعتبر است")
    if actor is None:
        raise HTTPException(401, "احراز هویت برای مدیریت نشست اعضا الزامی است")

    with connect() as db:
        # Serialize SQLite writes. PostgreSQL's unique idempotency reservation
        # serializes requests with the same actor/company/operation/key.
        if not is_postgres():
            db.execute("BEGIN IMMEDIATE")

        authorize_company(db, actor, company_id, "senior_manager")
        if target_user_id == int(actor["user_id"]):
            raise HTTPException(
                409,
                "برای خروج از نشست‌های حساب خود از گزینه «خروج از همه دستگاه‌ها» استفاده کنید",
            )

        # Revalidate the target's company scope before replay. PostgreSQL deliberately
        # exposes this narrow SECURITY DEFINER listing instead of direct session-table
        # access; the revoke function repeats its membership checks under advisory locks.
        if is_postgres():
            try:
                members = db.execute(
                    "SELECT * FROM holding_private.list_company_member_sessions(?)",
                    (company_id,),
                ).fetchall()
            except Exception as exc:
                _admin_session_error(exc)
            target = next(
                (row for row in members if int(row["user_id"]) == target_user_id),
                None,
            )
            if target is None:
                raise HTTPException(404, "عضو در شرکت انتخاب‌شده یافت نشد")
            if bool(target["is_multi_company"]):
                raise HTTPException(
                    409, "نشست حساب‌های چندشرکتی از پنل یک شرکت قابل ابطال نیست"
                )
        else:
            member = db.execute(
                """SELECT COUNT(DISTINCT company_id) AS company_count
                   FROM company_memberships WHERE user_id=? AND company_id=?""",
                (target_user_id, company_id),
            ).fetchone()
            if int(member["company_count"] or 0) == 0:
                raise HTTPException(404, "عضو در شرکت انتخاب‌شده یافت نشد")
            all_memberships = db.execute(
                "SELECT COUNT(DISTINCT company_id) AS company_count FROM company_memberships WHERE user_id=?",
                (target_user_id,),
            ).fetchone()
            if int(all_memberships["company_count"] or 0) != 1:
                raise HTTPException(
                    409, "نشست حساب‌های چندشرکتی از پنل یک شرکت قابل ابطال نیست"
                )

        operation = "auth.admin_sessions.revoke"
        payload = AdminSessionRevocationRequest(
            company_id=company_id,
            target_user_id=target_user_id,
        )
        replay = _claim_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            payload=payload,
        )
        if replay is not None:
            return JSONResponse(
                status_code=replay.status_code,
                content=replay.body,
                headers={"Idempotency-Replayed": "true"},
            )

        revoked_at = int(time.time())
        if is_postgres():
            try:
                row = db.execute(
                    "SELECT holding_private.revoke_company_member_sessions(?,?,?) AS revoked_count",
                    (company_id, target_user_id, revoked_at),
                ).fetchone()
                revoked_count = int(row["revoked_count"]) if row else 0
            except Exception as exc:
                _admin_session_error(exc)
        else:
            cursor = db.execute(
                """UPDATE auth_sessions SET revoked_at=?
                   WHERE user_id=? AND revoked_at IS NULL AND expires_at>?""",
                (revoked_at, target_user_id, revoked_at),
            )
            revoked_count = max(0, int(cursor.rowcount))

        if revoked_count <= 0:
            raise HTTPException(409, "برای این حساب نشست فعالی جهت ابطال وجود ندارد")

        # Keep audit metadata minimal: no email, token hash, IP or other identity data.
        from .audit import write_audit
        write_audit(
            db,
            company_id=company_id,
            actor=actor,
            entity_type="auth_user_session",
            entity_id=target_user_id,
            action="auth.admin_sessions_revoked",
            details={"revoked_sessions": revoked_count},
        )

        result = {
            "status": "revoked",
            "revoked_sessions": revoked_count,
            "user_id": target_user_id,
        }
        _complete_idempotency(
            db,
            company_id=company_id,
            actor=actor,
            operation=operation,
            key=idempotency_key,
            status_code=200,
            body=result,
        )

    return result
