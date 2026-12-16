import hashlib
import secrets
import unicodedata
from pathlib import Path

from fastapi import APIRouter, Depends, File, Header, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.account_auth import get_optional_account, require_account
from app.config import UPLOAD_DIR
from app.database import get_db
from app.models import InvitationEvent, InvitationGalleryImage, InvitationRsvp, UserAccount
from app.schemas import (
    InvitationEventCreate,
    InvitationEventCreated,
    InvitationEventOut,
    InvitationGalleryImageOut,
    InvitationEventUpdate,
    InvitationRsvpCreate,
    InvitationRsvpOut,
)
from app.utils import ALLOWED_IMAGE, save_upload

router = APIRouter(prefix="/events", tags=["invitations"])
MAX_GALLERY_IMAGES = 30


def _event_by_slug(db: Session, slug: str) -> InvitationEvent:
    event = db.query(InvitationEvent).filter(InvitationEvent.slug == slug).first()
    if not event:
        raise HTTPException(status_code=404, detail="Convite não encontrado.")
    return event


def _authorize_event(
    event: InvitationEvent,
    edit_key: str | None,
    account: UserAccount | None,
) -> None:
    if event.owner_id is not None:
        if not isinstance(account, UserAccount) or account.id != event.owner_id:
            raise HTTPException(
                status_code=403,
                detail="Apenas o proprietário pode editar este convite.",
            )
        return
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


def _event_out(event: InvitationEvent) -> InvitationEventOut:
    return InvitationEventOut(
        **{
            field: getattr(event, field)
            for field in InvitationEventCreate.model_fields
        },
        slug=event.slug,
        gallery=[
            InvitationGalleryImageOut(
                id=image.id,
                url=image.file_path,
                sort_order=image.sort_order,
            )
            for image in event.gallery_images
        ],
    )


@router.post("", response_model=InvitationEventCreated, status_code=201)
def create_invitation(
    body: InvitationEventCreate,
    db: Session = Depends(get_db),
    account: UserAccount = Depends(require_account),
) -> InvitationEventCreated:
    values = body.model_dump()
    values["program"] = [item.model_dump() for item in body.program]
    edit_key = secrets.token_urlsafe(32)
    event = InvitationEvent(
        slug=_new_slug(body.title, db),
        edit_key_hash=hashlib.sha256(edit_key.encode()).hexdigest(),
        owner_id=account.id,
        **values,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return InvitationEventCreated(**_event_out(event).model_dump())


@router.get("/{slug}", response_model=InvitationEventOut)
def get_invitation(slug: str, db: Session = Depends(get_db)) -> InvitationEventOut:
    return _event_out(_event_by_slug(db, slug))


@router.patch("/{slug}", response_model=InvitationEventOut)
def update_invitation(
    slug: str,
    body: InvitationEventUpdate,
    edit_key: str | None = Header(default=None, alias="X-Event-Edit-Key"),
    db: Session = Depends(get_db),
    account: UserAccount | None = Depends(get_optional_account),
) -> InvitationEventOut:
    event = _event_by_slug(db, slug)
    _authorize_event(event, edit_key, account)
    nullable_fields = {"event_date", "event_time", "venue", "map_url", "description", "hero_image", "gift_info"}
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is None and field not in nullable_fields:
            continue
        if field == "program" and value is not None:
            value = [item.model_dump() for item in body.program or []]
        setattr(event, field, value)
    db.commit()
    db.refresh(event)
    return _event_out(event)


@router.post("/{slug}/image", response_model=InvitationEventOut)
async def upload_invitation_image(
    slug: str,
    file: UploadFile = File(...),
    edit_key: str | None = Header(default=None, alias="X-Event-Edit-Key"),
    db: Session = Depends(get_db),
    account: UserAccount | None = Depends(get_optional_account),
) -> InvitationEventOut:
    event = _event_by_slug(db, slug)
    _authorize_event(event, edit_key, account)
    event.hero_image = save_upload(file, "invitations", ALLOWED_IMAGE)
    db.commit()
    db.refresh(event)
    return _event_out(event)


@router.post("/{slug}/gallery", response_model=InvitationGalleryImageOut, status_code=201)
async def upload_invitation_gallery_image(
    slug: str,
    file: UploadFile = File(...),
    edit_key: str | None = Header(default=None, alias="X-Event-Edit-Key"),
    db: Session = Depends(get_db),
    account: UserAccount | None = Depends(get_optional_account),
) -> InvitationGalleryImageOut:
    event = _event_by_slug(db, slug)
    _authorize_event(event, edit_key, account)
    if len(event.gallery_images) >= MAX_GALLERY_IMAGES:
        raise HTTPException(
            status_code=409,
            detail=f"A galeria pode ter no máximo {MAX_GALLERY_IMAGES} imagens.",
        )
    file_path = save_upload(file, "invitations", ALLOWED_IMAGE)
    image = InvitationGalleryImage(
        event_id=event.id,
        file_path=file_path,
        sort_order=max((item.sort_order for item in event.gallery_images), default=-1) + 1,
    )
    db.add(image)
    db.commit()
    db.refresh(image)
    return InvitationGalleryImageOut(
        id=image.id,
        url=image.file_path,
        sort_order=image.sort_order,
    )


@router.delete("/{slug}/gallery/{image_id}", status_code=204)
def delete_invitation_gallery_image(
    slug: str,
    image_id: int,
    edit_key: str | None = Header(default=None, alias="X-Event-Edit-Key"),
    db: Session = Depends(get_db),
    account: UserAccount | None = Depends(get_optional_account),
) -> None:
    event = _event_by_slug(db, slug)
    _authorize_event(event, edit_key, account)
    image = next(
        (candidate for candidate in event.gallery_images if candidate.id == image_id),
        None,
    )
    if image is None:
        raise HTTPException(status_code=404, detail="Imagem não encontrada na galeria.")

    image_path = (UPLOAD_DIR / image.file_path.removeprefix("/uploads/")).resolve()
    upload_dir = (UPLOAD_DIR / "invitations").resolve()
    db.delete(image)
    db.commit()
    if image_path.parent == upload_dir and image_path.is_file():
        image_path.unlink()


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
    account: UserAccount | None = Depends(get_optional_account),
) -> list[InvitationRsvp]:
    event = _event_by_slug(db, slug)
    _authorize_event(event, edit_key, account)
    return (
        db.query(InvitationRsvp)
        .filter(InvitationRsvp.event_id == event.id)
        .order_by(InvitationRsvp.created_at.desc())
        .all()
    )
