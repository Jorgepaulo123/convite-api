import hashlib
import secrets
import unicodedata

from fastapi import APIRouter, Depends, File, Header, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import InvitationEvent, InvitationRsvp
from app.schemas import (
    InvitationEventCreate,
    InvitationEventCreated,
    InvitationEventOut,
    InvitationEventUpdate,
    InvitationRsvpCreate,
    InvitationRsvpOut,
)
from app.utils import ALLOWED_IMAGE, save_upload

router = APIRouter(prefix="/events", tags=["invitations"])


def _event_by_slug(db: Session, slug: str) -> InvitationEvent:
    event = db.query(InvitationEvent).filter(InvitationEvent.slug == slug).first()
    if not event:
        raise HTTPException(status_code=404, detail="Convite não encontrado.")
    return event


def _require_edit_key(event: InvitationEvent, edit_key: str | None) -> None:
    edit_key_hash = hashlib.sha256(edit_key.encode()).hexdigest() if edit_key else ""
    if not edit_key or not secrets.compare_digest(event.edit_key_hash, edit_key_hash):
        raise HTTPException(status_code=403, detail="Chave de edição inválida.")


def _new_slug(title: str, db: Session) -> str:
    normalized = unicodedata.normalize("NFKD", title)
    ascii_title = normalized.encode("ascii", "ignore").decode("ascii").lower()
    base = "-".join(part for part in "".join(c if c.isalnum() else " " for c in ascii_title).split())
    base = (base or "convite")[:70]
    while True:
        slug = f"{base}-{secrets.token_hex(3)}"
        if not db.query(InvitationEvent).filter(InvitationEvent.slug == slug).first():
            return slug


@router.post("", response_model=InvitationEventCreated, status_code=201)
def create_invitation(
    body: InvitationEventCreate,
    db: Session = Depends(get_db),
) -> InvitationEventCreated:
    values = body.model_dump()
    values["program"] = [item.model_dump() for item in body.program]
    edit_key = secrets.token_urlsafe(32)
    event = InvitationEvent(
        slug=_new_slug(body.title, db),
        edit_key_hash=hashlib.sha256(edit_key.encode()).hexdigest(),
        **values,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return InvitationEventCreated(
        **InvitationEventOut.model_validate(event).model_dump(),
        edit_key=edit_key,
    )


@router.get("/{slug}", response_model=InvitationEventOut)
def get_invitation(slug: str, db: Session = Depends(get_db)) -> InvitationEvent:
    return _event_by_slug(db, slug)


@router.patch("/{slug}", response_model=InvitationEventOut)
def update_invitation(
    slug: str,
    body: InvitationEventUpdate,
    edit_key: str | None = Header(default=None, alias="X-Event-Edit-Key"),
    db: Session = Depends(get_db),
) -> InvitationEvent:
    event = _event_by_slug(db, slug)
    _require_edit_key(event, edit_key)
    nullable_fields = {"event_date", "event_time", "venue", "map_url", "description", "hero_image", "gift_info"}
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is None and field not in nullable_fields:
            continue
        if field == "program" and value is not None:
            value = [item.model_dump() for item in body.program or []]
        setattr(event, field, value)
    db.commit()
    db.refresh(event)
    return event


@router.post("/{slug}/image", response_model=InvitationEventOut)
async def upload_invitation_image(
    slug: str,
    file: UploadFile = File(...),
    edit_key: str | None = Header(default=None, alias="X-Event-Edit-Key"),
    db: Session = Depends(get_db),
) -> InvitationEvent:
    event = _event_by_slug(db, slug)
    _require_edit_key(event, edit_key)
    event.hero_image = save_upload(file, "invitations", ALLOWED_IMAGE)
    db.commit()
    db.refresh(event)
    return event


@router.post("/{slug}/rsvps", response_model=InvitationRsvpOut, status_code=201)
def create_rsvp(
    slug: str,
    body: InvitationRsvpCreate,
    db: Session = Depends(get_db),
) -> InvitationRsvp:
    event = _event_by_slug(db, slug)
    if not event.rsvp_enabled:
        raise HTTPException(status_code=409, detail="As confirmações para este evento estão encerradas.")
    response = InvitationRsvp(event_id=event.id, **body.model_dump())
    db.add(response)
    db.commit()
    db.refresh(response)
    return response


@router.get("/{slug}/rsvps", response_model=list[InvitationRsvpOut])
def list_rsvps(
    slug: str,
    edit_key: str | None = Header(default=None, alias="X-Event-Edit-Key"),
    db: Session = Depends(get_db),
) -> list[InvitationRsvp]:
    event = _event_by_slug(db, slug)
    _require_edit_key(event, edit_key)
    return (
        db.query(InvitationRsvp)
        .filter(InvitationRsvp.event_id == event.id)
        .order_by(InvitationRsvp.created_at.desc())
        .all()
    )
