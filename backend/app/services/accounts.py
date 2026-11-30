"""Sign-in, sessions, passwords, and administrator account changes.

Routes stay thin. This module loads MongoDB documents, applies the auth
policy, and writes the audit document with the change.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from pymongo.errors import DuplicateKeyError

from app.core.config import Settings
from app.core.database import AppDatabase, unit_of_work
from app.core.ids import uuid7
from app.core.passwords import (
    PasswordPolicyError,
    generate_temporary_password,
    hash_password,
    password_needs_rehash,
    rehash_password,
    verify_password,
)
from app.core.security_tokens import hash_token, new_token, secret_matches
from app.models.identity import (
    User,
    UserSession,
    session_document,
    session_from_document,
    user_document,
    user_from_document,
)
from app.services.audit import record_audit
from app.services.auth_policy import (
    login_failure_entity_id,
    login_is_locked,
    normalise_email,
    removes_last_active_admin,
)
from app.services.errors import (
    AccountAlreadySetUp,
    AccountSetupRequired,
    CurrentPasswordRejected,
    EmailAlreadyUsed,
    InvalidEmail,
    InvalidPassword,
    LastAdminProtected,
    LoginRejected,
    PasswordMismatch,
    ProfileRejected,
    StaffDeleteRejected,
    StaffDeletionUnavailable,
    StaffPinRejected,
    UserNotFound,
)


@dataclass(frozen=True)
class SessionIssued:
    """A new server session and the account it belongs to.

    Attributes:
        user: Account that signed in. The password hash stays on the object
            and must not be copied into an API schema by name.
        session_token: Raw cookie value. Only its hash is stored.
    """

    user: User
    session_token: str


@dataclass(frozen=True)
class PasswordReset:
    """An administrator reset. The temporary password is returned once."""

    user: User
    temporary_password: str


@dataclass(frozen=True)
class AccountCreated:
    """A new account and the password the administrator may copy once."""

    user: User
    temporary_password: str


def login_user(
    database: AppDatabase,
    settings: Settings,
    *,
    email: str,
    password: str,
    source: str,
    now: datetime | None = None,
) -> SessionIssued:
    """Check a password and open a session, or record a generic failure.

    Unknown email, a wrong password, a deactivated account, and a lockout all
    raise the same error. A lockout does not insert another failure document,
    so the wait can end.

    Args:
        database: MongoDB database.
        settings: Lockout and session lifetime settings.
        email: Address supplied by the person.
        password: Plain password. It is not logged or audited.
        source: Hash of the client address.
        now: Clock reading. The current UTC time is used when omitted.

    Returns:
        The account and the raw session token.

    Raises:
        LoginRejected: Sign-in did not open a session. An unusable email uses
            the same error as a wrong password.
    """
    clock = now or datetime.now(UTC)
    try:
        normalised = normalise_email(email)
    except ValueError as exc:
        raise LoginRejected() from exc
    window = timedelta(minutes=settings.login_lockout_minutes)
    if _locked(database, normalised, source, clock, settings.login_failure_limit, window):
        with unit_of_work(database):
            _audit_login_failure(database, None, normalised)
        raise LoginRejected()

    user = _find_user_by_email(database, normalised)
    password_ok = _password_matches(user, password)
    if user is None or not password_ok or not user.is_active:
        with unit_of_work(database):
            _audit_login_failure(database, user, normalised)
            database.login_attempts.insert_one(
                {
                    "_id": str(uuid7()),
                    "email": normalised,
                    "source_hash": source,
                    "succeeded": False,
                    "attempted_at": clock,
                }
            )
        raise LoginRejected()

    if password_needs_rehash(user.password_hash):
        user.password_hash = rehash_password(password)
        _save_user(database, user)
    with unit_of_work(database):
        database.login_attempts.insert_one(
            {
                "_id": str(uuid7()),
                "email": normalised,
                "source_hash": source,
                "succeeded": True,
                "attempted_at": clock,
            }
        )
        issued = _open_session(database, settings, user, clock)
        record_audit(
            database,
            actor_user_id=user.id,
            actor_type="user",
            entity_type="user",
            entity_id=user.id,
            action="auth.login_succeeded",
        )
    return issued


def logout_user(database: AppDatabase, login_session: UserSession, actor: User) -> None:
    """Revoke one session.

    Args:
        database: MongoDB database.
        login_session: Document that matched the cookie.
        actor: Signed-in account.
    """
    with unit_of_work(database):
        database.sessions.update_one(
            {"_id": str(login_session.id)},
            {"$set": {"revoked_at": datetime.now(UTC)}},
        )
        record_audit(
            database,
            actor_user_id=actor.id,
            actor_type="user",
            entity_type="session",
            entity_id=login_session.id,
            action="auth.logout",
        )


def change_password(
    database: AppDatabase,
    user: User,
    *,
    current_password: str,
    new_password: str,
) -> None:
    """Replace the signed-in person's password.

    A role sent with this request is not read. The new password is not audited.

    Args:
        database: MongoDB database.
        user: Signed-in account.
        current_password: Password that must match the stored hash.
        new_password: Replacement password.

    Raises:
        AccountSetupRequired: The one-time setup form is still waiting.
        CurrentPasswordRejected: The current password did not match.
        InvalidPassword: The new password failed the policy.
    """
    if user.account_setup_required:
        raise AccountSetupRequired()
    if not verify_password(current_password, user.password_hash):
        raise CurrentPasswordRejected()
    try:
        user.password_hash = hash_password(new_password)
    except PasswordPolicyError as exc:
        raise InvalidPassword(exc.public_message) from exc
    user.must_change_password = False
    user.updated_at = datetime.now(UTC)
    with unit_of_work(database):
        _save_user(database, user)
        record_audit(
            database,
            actor_user_id=user.id,
            actor_type="user",
            entity_type="user",
            entity_id=user.id,
            action="user.password_changed",
        )


def create_user(
    database: AppDatabase,
    actor: User,
    *,
    email: str,
    role: str,
) -> AccountCreated:
    """Create an employee with a generated password.

    The person fills in their name, phone, date of birth, and a password the
    first time they sign in. The generated password is returned once and is
    not written to the audit log.

    Args:
        database: MongoDB database.
        actor: Administrator performing the action.
        email: Sign-in address.
        role: `clerk` or `admin`.

    Returns:
        The new account and the password the administrator can copy.

    Raises:
        InvalidEmail: The email cannot be stored.
        EmailAlreadyUsed: The email is already stored.
    """
    temporary = generate_temporary_password()
    password_hash = hash_password(temporary)
    try:
        stored_email = normalise_email(email)
    except ValueError as exc:
        raise InvalidEmail() from exc
    now = datetime.now(UTC)
    account = User(
        id=uuid7(),
        full_name="",
        email=stored_email,
        password_hash=password_hash,
        role=role,
        is_active=True,
        must_change_password=True,
        account_setup_required=True,
        created_by=actor.id,
        created_at=now,
        updated_at=now,
    )
    try:
        with unit_of_work(database):
            database.users.insert_one(user_document(account))
            record_audit(
                database,
                actor_user_id=actor.id,
                actor_type="user",
                entity_type="user",
                entity_id=account.id,
                action="user.created",
                field_name="role",
                new_value=role,
            )
    except DuplicateKeyError as exc:
        raise EmailAlreadyUsed() from exc
    return AccountCreated(user=account, temporary_password=temporary)


def setup_account(
    database: AppDatabase,
    user: User,
    *,
    full_name: str,
    phone: str,
    date_of_birth: str,
    password: str,
    confirm_password: str,
) -> User:
    """Store the details a new account enters once, then close that form.

    Args:
        database: MongoDB database.
        user: Signed-in account that still needs setup.
        full_name: Name the person wants on the account.
        phone: Phone number as typed. It must contain 8 to 15 digits.
        date_of_birth: Calendar date in YYYY-MM-DD form.
        password: Password that replaces the generated one.
        confirm_password: The same password typed again.

    Returns:
        The account after setup. The password is not audited.

    Raises:
        AccountAlreadySetUp: Setup was already completed.
        PasswordMismatch: The two passwords differ.
        ProfileRejected: The name, phone, or date cannot be stored.
        InvalidPassword: The password failed the policy.
    """
    if not user.account_setup_required:
        raise AccountAlreadySetUp()
    if password != confirm_password:
        raise PasswordMismatch()
    name, phone_text, born = _checked_profile(full_name, phone, date_of_birth)
    try:
        user.password_hash = hash_password(password)
    except PasswordPolicyError as exc:
        raise InvalidPassword(exc.public_message) from exc
    user.full_name = name
    user.phone = phone_text
    user.date_of_birth = born
    user.must_change_password = False
    user.account_setup_required = False
    user.updated_at = datetime.now(UTC)
    with unit_of_work(database):
        _save_user(database, user)
        record_audit(
            database,
            actor_user_id=user.id,
            actor_type="user",
            entity_type="user",
            entity_id=user.id,
            action="user.account_setup",
            field_name="full_name",
            new_value=name,
        )
    return user


def update_profile(
    database: AppDatabase,
    user: User,
    *,
    full_name: str,
    phone: str,
    date_of_birth: str,
) -> User:
    """Change the signed-in person's name, phone number, or date of birth.

    The email is the sign-in address and is not edited here. A role in the
    request is not read. Each changed field is audited with the old and new
    text.

    Args:
        database: MongoDB database.
        user: Signed-in account that has finished the one-time setup.
        full_name: Replacement name.
        phone: Replacement phone number.
        date_of_birth: Replacement date, as `YYYY-MM-DD`.

    Returns:
        The same account after the stored fields are updated.

    Raises:
        AccountSetupRequired: The one-time setup form is still waiting.
        ProfileRejected: A name, phone number, or date cannot be stored.
    """
    if user.account_setup_required:
        raise AccountSetupRequired()
    name, phone_text, born = _checked_profile(full_name, phone, date_of_birth)
    changes = [
        ("full_name", user.full_name, name),
        ("phone", user.phone or "", phone_text),
        ("date_of_birth", user.date_of_birth or "", born),
    ]
    changed = [(field, old, new) for field, old, new in changes if old != new]
    if not changed:
        return user
    user.full_name = name
    user.phone = phone_text
    user.date_of_birth = born
    user.updated_at = datetime.now(UTC)
    with unit_of_work(database):
        _save_user(database, user)
        for field_name, old_value, new_value in changed:
            record_audit(
                database,
                actor_user_id=user.id,
                actor_type="user",
                entity_type="user",
                entity_id=user.id,
                action="user.profile_updated",
                field_name=field_name,
                old_value=old_value,
                new_value=new_value,
            )
    return user


def list_users(database: AppDatabase) -> list[User]:
    """Return every staff account, without using the password hash.

    Args:
        database: MongoDB database.

    Returns:
        Accounts ordered by name, then email. The caller must already be an
        administrator. The hash remains on the object and must not be copied
        into an API schema by name.
    """
    rows = database.users.find().sort([("full_name", 1), ("email", 1)])
    return [user_from_document(row) for row in rows]


def delete_user(
    database: AppDatabase,
    settings: Settings,
    actor: User,
    user_id: UUID,
    *,
    pin: str,
) -> None:
    """Delete a staff account when the environment pin matches.

    Invoices keep the uploader id, so an account that has uploaded an invoice
    is refused and should be disabled instead. The last active administrator
    cannot be deleted. The pin is not audited.

    Args:
        database: MongoDB database.
        settings: Environment pin. An empty pin leaves deletion closed.
        actor: Administrator performing the deletion.
        user_id: Account to delete.
        pin: Pin typed by the administrator.

    Raises:
        StaffDeletionUnavailable: No pin is configured.
        StaffPinRejected: The pin did not match.
        UserNotFound: No account has that id.
        LastAdminProtected: The change would remove the last active admin.
        StaffDeleteRejected: The account is the caller, or it has uploads.
    """
    if not settings.staff_delete_pin:
        raise StaffDeletionUnavailable()
    if not secret_matches(pin, settings.staff_delete_pin):
        raise StaffPinRejected()
    account = _find_user(database, user_id)
    if account is None:
        raise UserNotFound()
    if removes_last_active_admin(
        target_is_active_admin=account.role == "admin" and account.is_active,
        active_admin_count=_active_admin_count(database),
        will_be_active_admin=False,
    ):
        raise LastAdminProtected()
    if account.id == actor.id:
        raise StaffDeleteRejected("Ask another administrator to delete this account.")
    if database.invoices.count_documents({"uploaded_by": str(account.id)}) > 0:
        raise StaffDeleteRejected(
            "This person has uploaded invoices. Disable the account so that history stays attached."
        )
    with unit_of_work(database):
        _revoke_all_sessions(database, account.id)
        database.users.delete_one({"_id": str(account.id)})
        record_audit(
            database,
            actor_user_id=actor.id,
            actor_type="user",
            entity_type="user",
            entity_id=account.id,
            action="user.deleted",
            field_name="email",
            old_value=account.email,
        )


def update_user(
    database: AppDatabase,
    actor: User,
    user_id: UUID,
    *,
    role: str | None,
    is_active: bool | None,
) -> User:
    """Change role or activation, and revoke sessions when access is removed.

    Args:
        database: MongoDB database.
        actor: Administrator performing the action.
        user_id: Account to change.
        role: New role, or None to leave it.
        is_active: New activation, or None to leave it.

    Returns:
        The updated account.

    Raises:
        UserNotFound: No account has that id.
        LastAdminProtected: The change would remove the last active admin.
    """
    account = _find_user(database, user_id)
    if account is None:
        raise UserNotFound()
    next_role = role if role is not None else account.role
    next_active = account.is_active if is_active is None else is_active
    if removes_last_active_admin(
        target_is_active_admin=account.role == "admin" and account.is_active,
        active_admin_count=_active_admin_count(database),
        will_be_active_admin=next_role == "admin" and next_active,
    ):
        raise LastAdminProtected()

    with unit_of_work(database):
        if role is not None and role != account.role:
            record_audit(
                database,
                actor_user_id=actor.id,
                actor_type="user",
                entity_type="user",
                entity_id=account.id,
                action="user.role_changed",
                field_name="role",
                old_value=account.role,
                new_value=role,
            )
            account.role = role
        if is_active is not None and is_active != account.is_active:
            record_audit(
                database,
                actor_user_id=actor.id,
                actor_type="user",
                entity_type="user",
                entity_id=account.id,
                action="user.activated" if is_active else "user.deactivated",
                field_name="is_active",
                old_value=str(account.is_active).lower(),
                new_value=str(is_active).lower(),
            )
            account.is_active = is_active
            if not is_active:
                _revoke_all_sessions(database, account.id)
        account.updated_at = datetime.now(UTC)
        _save_user(database, account)
    return account


def reset_password(database: AppDatabase, actor: User, user_id: UUID) -> PasswordReset:
    """Set a temporary password and revoke that account's sessions.

    Args:
        database: MongoDB database.
        actor: Administrator performing the action.
        user_id: Account to reset.

    Returns:
        The account and the temporary password. The password is not audited.

    Raises:
        UserNotFound: No account has that id.
    """
    account = _find_user(database, user_id)
    if account is None:
        raise UserNotFound()
    temporary = generate_temporary_password()
    account.password_hash = hash_password(temporary)
    account.must_change_password = True
    account.updated_at = datetime.now(UTC)
    with unit_of_work(database):
        _save_user(database, account)
        _revoke_all_sessions(database, account.id)
        record_audit(
            database,
            actor_user_id=actor.id,
            actor_type="user",
            entity_type="user",
            entity_id=account.id,
            action="user.password_reset",
        )
    return PasswordReset(user=account, temporary_password=temporary)


def find_login_session(database: AppDatabase, token: str | None) -> UserSession | None:
    """Return the session document for a cookie token.

    Args:
        database: MongoDB database.
        token: Raw cookie value.

    Returns:
        The matching session, or None.
    """
    if not token:
        return None
    document = database.sessions.find_one({"token_hash": hash_token(token)})
    if document is None:
        return None
    return session_from_document(document)


def _checked_profile(full_name: str, phone: str, date_of_birth: str) -> tuple[str, str, str]:
    """Return a name, phone number, and date that are safe to store.

    Args:
        full_name: Name typed by the person.
        phone: Phone number typed by the person.
        date_of_birth: Date typed as `YYYY-MM-DD`.

    Returns:
        The stripped name, the stripped phone number, and the ISO date.

    Raises:
        ProfileRejected: One of the three values cannot be stored.
    """
    name = full_name.strip()
    if not name:
        raise ProfileRejected("Enter a name.")
    digits = "".join(character for character in phone if character.isdigit())
    if len(digits) < 8 or len(digits) > 15:
        raise ProfileRejected("Enter a phone number with 8 to 15 digits.")
    try:
        born = date.fromisoformat(date_of_birth)
    except ValueError as exc:
        raise ProfileRejected("Enter a real date of birth.") from exc
    if born > datetime.now(UTC).date() or born.year < 1900:
        raise ProfileRejected("Enter a date of birth that is not in the future.")
    return name, phone.strip(), born.isoformat()


def _password_matches(user: User | None, password: str) -> bool:
    """Check a password, or burn the same check when the account is missing."""
    if user is None:
        verify_password(password, _dummy_password_hash())
        return False
    return verify_password(password, user.password_hash)


def _dummy_password_hash() -> str:
    """Return one Argon2 hash used to level the timing of unknown emails."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("Correct-Horse-4")
    return _DUMMY_HASH


_DUMMY_HASH: str | None = None


def _locked(
    database: AppDatabase,
    email: str,
    source: str,
    now: datetime,
    limit: int,
    window: timedelta,
) -> bool:
    """Load recent failures and apply the lockout rule."""
    threshold = now - window
    times = [
        document["attempted_at"]
        for document in database.login_attempts.find(
            {
                "email": email,
                "source_hash": source,
                "succeeded": False,
                "attempted_at": {"$gte": threshold},
            }
        )
    ]
    return login_is_locked(times, now=now, limit=limit, window=window)


def _audit_login_failure(database: AppDatabase, user: User | None, email: str) -> None:
    """Record a failed sign-in without the password or the address."""
    if user is None:
        record_audit(
            database,
            actor_user_id=None,
            actor_type="system",
            entity_type="login",
            entity_id=login_failure_entity_id(email),
            action="auth.login_failed",
        )
        return
    record_audit(
        database,
        actor_user_id=user.id,
        actor_type="user",
        entity_type="user",
        entity_id=user.id,
        action="auth.login_failed",
    )


def _open_session(
    database: AppDatabase, settings: Settings, user: User, now: datetime
) -> SessionIssued:
    """Insert a session document and return the raw token."""
    token = new_token()
    absolute = now + timedelta(hours=settings.session_absolute_hours)
    idle = now + timedelta(minutes=settings.session_idle_minutes)
    row = UserSession(
        id=uuid7(),
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=absolute,
        idle_expires_at=min(absolute, idle),
        created_at=now,
    )
    database.sessions.insert_one(session_document(row))
    return SessionIssued(user=user, session_token=token)


def _active_admin_count(database: AppDatabase) -> int:
    """Return how many active administrators exist, including the target."""
    return int(database.users.count_documents({"role": "admin", "is_active": True}))


def _revoke_all_sessions(database: AppDatabase, user_id: UUID) -> None:
    """Mark every open session for an account as revoked."""
    database.sessions.update_many(
        {"user_id": str(user_id), "revoked_at": None},
        {"$set": {"revoked_at": datetime.now(UTC)}},
    )


def _find_user(database: AppDatabase, user_id: UUID) -> User | None:
    """Load one account by id."""
    document = database.users.find_one({"_id": str(user_id)})
    if document is None:
        return None
    return user_from_document(document)


def _find_user_by_email(database: AppDatabase, email: str) -> User | None:
    """Load one account by normalised email."""
    document = database.users.find_one({"email": email})
    if document is None:
        return None
    return user_from_document(document)


def _save_user(database: AppDatabase, user: User) -> None:
    """Replace the stored account document, including the password hash."""
    database.users.replace_one({"_id": str(user.id)}, user_document(user), upsert=True)
