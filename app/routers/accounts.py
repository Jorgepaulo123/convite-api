import hashlib

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import case, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.account_auth import (
    PASSWORD_HASH_ITERATIONS,
    create_account_session,
    get_optional_account,
    hash_password,
    require_account,
    verify_password,
)
from app.database import get_db
from app.models import AccountSession, InvitationEvent, InvitationRsvp, UserAccount
from app.schemas import (
    AccountAuthOut,
    AccountEventOut,
    AccountLogin,
    AccountPublic,
    AccountRegister,
)

router = APIRouter(prefix="/auth", tags=["accounts"])
bearer_scheme = HTTPBearer(auto_error=False)
_dummy_salt = bytes.fromhex("d3c0a08a2a3f801b9a1534628266b18f")
_dummy_digest = hashlib.pbkdf2_hmac(
    "sha256", b"not-a-real-password", _dummy_salt, PASSWORD_HASH_ITERATIONS
)
_dummy_password_hash = (
    f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}${_dummy_salt.hex()}${_dummy_digest.hex()}"
)


def _auth_response(db: Session, account: UserAccount) -> AccountAuthOut:
    token, expires_in = create_account_session(db, account)
    db.commit()
    return AccountAuthOut(
        access_token=token,
        expires_in=expires_in,
        account=AccountPublic.model_validate(account),
    )


@router.post("/register", response_model=AccountAuthOut, status_code=status.HTTP_201_CREATED)
def register_account(body: AccountRegister, db: Session = Depends(get_db)) -> AccountAuthOut:
    if db.query(UserAccount.id).filter(UserAccount.email == body.email).first():
        raise HTTPException(status_code=409, detail="Já existe uma conta com este email.")

    account = UserAccount(
        display_name=body.display_name,
        email=body.email,
        password_hash=hash_password(body.password),
    )
    db.add(account)
    try:
        db.flush()
        response = _auth_response(db, account)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Já existe uma conta com este email.",
        ) from exc
    return response


@router.post("/login", response_model=AccountAuthOut)
def login_account(body: AccountLogin, db: Session = Depends(get_db)) -> AccountAuthOut:
    account = db.query(UserAccount).filter(UserAccount.email == body.email).first()
    password_hash = account.password_hash if account else _dummy_password_hash
    password_is_valid = verify_password(body.password, password_hash)
    if account is None or not password_is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email ou palavra-passe inválidos.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _auth_response(db, account)


@router.get("/me", response_model=AccountPublic)
def get_current_account(
    account: UserAccount = Depends(require_account),
) -> UserAccount:
    return account


@router.get("/events", response_model=list[AccountEventOut])
def list_account_events(
    account: UserAccount = Depends(require_account),
    db: Session = Depends(get_db),
) -> list[AccountEventOut]:
    rsvp_counts = (
        db.query(
            InvitationRsvp.event_id.label("event_id"),
            func.sum(
                case(
                    (InvitationRsvp.attending.is_(True), InvitationRsvp.party_size),
                    else_=0,
                )
            ).label("accepted_people"),
            func.sum(
                case(
                    (InvitationRsvp.attending.is_(False), InvitationRsvp.party_size),
                    else_=0,
                )
            ).label("declined_people"),
            func.count(InvitationRsvp.id).label("response_count"),
        )
        .group_by(InvitationRsvp.event_id)
        .subquery()
    )
    rows = (
        db.query(
            InvitationEvent,
            func.coalesce(rsvp_counts.c.accepted_people, 0),
            func.coalesce(rsvp_counts.c.declined_people, 0),
            func.coalesce(rsvp_counts.c.response_count, 0),
        )
        .outerjoin(rsvp_counts, rsvp_counts.c.event_id == InvitationEvent.id)
        .filter(InvitationEvent.owner_id == account.id)
        .order_by(InvitationEvent.created_at.desc())
        .all()
    )
    return [
        AccountEventOut(
            slug=event.slug,
            title=event.title,
            event_type=event.event_type,
            event_date=event.event_date,
            accepted_people=accepted_people,
            declined_people=declined_people,
            response_count=response_count,
            rsvp_enabled=event.rsvp_enabled,
        )
        for event, accepted_people, declined_people, response_count in rows
    ]


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout_account(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    account: UserAccount = Depends(get_optional_account),
    db: Session = Depends(get_db),
) -> Response:
    if credentials is not None and account is not None:
        token_hash = hashlib.sha256(credentials.credentials.encode("utf-8")).hexdigest()
        db.query(AccountSession).filter(
            AccountSession.account_id == account.id,
            AccountSession.token_hash == token_hash,
        ).delete(synchronize_session=False)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
