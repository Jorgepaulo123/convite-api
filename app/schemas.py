from datetime import datetime
from typing import Literal
import re
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

from app.models import DrinkCategory, DrinkOrderStatus, RsvpStatus, ScreenMode


class GuestPublic(BaseModel):
    code: str
    name: str
    table: str | None = None
    rsvp_status: RsvpStatus = RsvpStatus.pending

    model_config = {"from_attributes": True}


class BookStatsOut(BaseModel):
    reads: int
    downloads: int


class GuestAdmin(GuestPublic):
    id: int
    contact: str
    party_size: int = 1
    created_at: datetime
    checked_in_at: datetime | None = None


class AdminLogin(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class GuestCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    contact: str = Field(default="", max_length=120)
    table: str | None = Field(default=None, max_length=80)
    party_size: int = Field(default=1, ge=1, le=20)


class GuestUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    contact: str | None = Field(default=None, max_length=120)
    table: str | None = Field(default=None, max_length=80)
    party_size: int | None = Field(default=None, ge=1, le=20)


class CodeVerify(BaseModel):
    code: str = Field(min_length=6, max_length=15, pattern=r"^\d{6,15}$")


class RsvpCreate(BaseModel):
    code: str = Field(min_length=6, max_length=15, pattern=r"^\d{6,15}$")
    status: RsvpStatus


class FelicitationCreate(BaseModel):
    code: str = Field(min_length=6, max_length=15, pattern=r"^\d{6,15}$")
    message: str = Field(min_length=1, max_length=2000)


class FelicitationOpenCreate(BaseModel):
    """Felicitação sem código (app Irlanda / evento aberto)."""
    guest_name: str = Field(min_length=1, max_length=10)
    message: str = Field(min_length=1, max_length=4000)

    @field_validator("guest_name")
    @classmethod
    def trim_name(cls, v: str) -> str:
        return v.strip()

    @field_validator("message")
    @classmethod
    def trim_message(cls, v: str) -> str:
        return v.strip()


class FelicitationAdmin(BaseModel):
    id: int
    guest_name: str
    message: str
    created_at: datetime
    displayed_at: datetime | None

    model_config = {"from_attributes": True}


class FelicitationRecent(BaseModel):
    id: int
    guest_name: str
    message: str


class GuestPhotoAdmin(BaseModel):
    id: int
    guest_name: str
    url: str
    created_at: datetime


class GalleryItemOut(BaseModel):
    id: int
    url: str
    sort_order: int

    model_config = {"from_attributes": True}


class ScreenMediaOut(BaseModel):
    id: int
    url: str
    media_type: str

    model_config = {"from_attributes": True}


class ScreenLiveSlideOut(BaseModel):
    id: int
    url: str
    sort_order: int

    model_config = {"from_attributes": True}


class ScreenStateOut(BaseModel):
    mode: ScreenMode
    active_media: ScreenMediaOut | None = None
    live_slides: list[ScreenLiveSlideOut] = []


class ScreenToastPhoto(BaseModel):
    kind: str = "photo"
    id: int
    guest_name: str
    url: str


class ScreenToastMessage(BaseModel):
    kind: str = "message"
    id: int
    guest_name: str
    message: str


ScreenToast = ScreenToastPhoto | ScreenToastMessage


class PresentAck(BaseModel):
    code: str = Field(min_length=6, max_length=15, pattern=r"^\d{6,15}$")


class EventInfoOut(BaseModel):
    event_date: str

    model_config = {"from_attributes": True}


class EventInfoUpdate(BaseModel):
    event_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


class AccountRegister(BaseModel):
    display_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("display_name")
    @classmethod
    def trim_display_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Introduza o seu nome.")
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Introduza um endereço de email válido.")
        return value


class AccountLogin(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Introduza um endereço de email válido.")
        return value


class AccountPublic(BaseModel):
    id: int
    display_name: str
    email: str

    model_config = {"from_attributes": True}


class AccountAuthOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    account: AccountPublic


class AccountEventOut(BaseModel):
    slug: str
    title: str
    event_type: Literal["wedding", "graduation", "birthday"]
    event_date: str | None
    accepted_people: int = 0
    declined_people: int = 0
    response_count: int = 0
    rsvp_enabled: bool = True

    model_config = {"from_attributes": True}


class InvitationProgramItem(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    time: str = Field(min_length=1, max_length=40)


class InvitationEventFields(BaseModel):
    event_type: Literal["wedding", "graduation", "birthday"] = "wedding"
    title: str = Field(min_length=1, max_length=120)
    hosts: str = Field(min_length=1, max_length=200)
    event_date: str | None = Field(default=None, max_length=40, pattern=r"^\d{4}-\d{2}-\d{2}$")
    event_time: str | None = Field(default=None, max_length=40)
    venue: str | None = Field(default=None, max_length=200)
    map_url: str | None = Field(default=None, max_length=1000)
    description: str | None = Field(default=None, max_length=2000)
    theme: Literal["gold", "rose", "blue"] = "gold"
    hero_image: str | None = Field(default=None, max_length=500)
    program: list[InvitationProgramItem] = Field(default_factory=list, max_length=20)
    gift_info: str | None = Field(default=None, max_length=2000)
    rsvp_enabled: bool = True

    @field_validator("map_url")
    @classmethod
    def validate_map_url(cls, value: str | None) -> str | None:
        return _validated_http_url(value)


class InvitationEventCreate(InvitationEventFields):
    pass


class InvitationEventUpdate(BaseModel):
    event_type: Literal["wedding", "graduation", "birthday"] | None = None
    title: str | None = Field(default=None, min_length=1, max_length=120)
    hosts: str | None = Field(default=None, min_length=1, max_length=200)
    event_date: str | None = Field(default=None, max_length=40, pattern=r"^\d{4}-\d{2}-\d{2}$")
    event_time: str | None = Field(default=None, max_length=40)
    venue: str | None = Field(default=None, max_length=200)
    map_url: str | None = Field(default=None, max_length=1000)
    description: str | None = Field(default=None, max_length=2000)
    theme: Literal["gold", "rose", "blue"] | None = None
    hero_image: str | None = Field(default=None, max_length=500)
    program: list[InvitationProgramItem] | None = Field(default=None, max_length=20)
    gift_info: str | None = Field(default=None, max_length=2000)
    rsvp_enabled: bool | None = None

    @field_validator("map_url")
    @classmethod
    def validate_map_url(cls, value: str | None) -> str | None:
        return _validated_http_url(value)


class InvitationGalleryImageOut(BaseModel):
    id: int
    url: str
    sort_order: int


class InvitationEventOut(InvitationEventFields):
    slug: str
    gallery: list[InvitationGalleryImageOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class InvitationRsvpCreate(BaseModel):
    guest_name: str = Field(min_length=1, max_length=120)
    attending: bool
    party_size: int = Field(default=1, ge=1, le=20)
    contact: str | None = Field(default=None, max_length=120)
    message: str | None = Field(default=None, max_length=500)

    @field_validator("guest_name", "contact", "message")
    @classmethod
    def trim_optional_strings(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("guest_name")
    @classmethod
    def validate_guest_name(cls, value: str) -> str:
        if not value:
            raise ValueError("Introduza o seu nome.")
        return value


class InvitationRsvpOut(BaseModel):
    id: int
    guest_name: str
    attending: bool
    party_size: int
    contact: str | None
    message: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


def _validated_http_url(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    normalized = value.strip()
    parsed = urlsplit(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("O link do mapa deve começar por http:// ou https://.")
    return normalized


class ProgramItemOut(BaseModel):
    id: int
    title: str
    time: str
    sort_order: int

    model_config = {"from_attributes": True}


class ProgramItemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    time: str = Field(min_length=1, max_length=40)


class ProgramItemUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    time: str | None = Field(default=None, max_length=40)
    sort_order: int | None = None


class CheckinResult(BaseModel):
    ok: bool
    on_list: bool
    name: str | None = None
    table: str | None = None
    party_size: int | None = None
    already_checked_in: bool = False
    message: str


class CheckinRecent(BaseModel):
    name: str
    table: str | None = None
    checked_in_at: datetime


class AttendanceStats(BaseModel):
    total_guests: int
    checked_in: int
    remaining: int
    recent: list[CheckinRecent]
    present_guests: list[CheckinRecent] = []


class CheckinRosterGuest(BaseModel):
    name: str
    table: str | None = None
    code: str
    checked_in_at: datetime | None = None


class CheckinRoster(BaseModel):
    total_guests: int
    checked_in: int
    guests: list[CheckinRosterGuest]


class DrinkOut(BaseModel):
    id: int
    name: str
    category: DrinkCategory
    quantity: int
    active: bool
    sort_order: int
    image_url: str | None = None


class DrinkCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    quantity: int = Field(ge=0, le=100_000)


class DrinkUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    category: DrinkCategory | None = None
    quantity: int | None = Field(default=None, ge=0, le=100_000)
    active: bool | None = None
    sort_order: int | None = None


class DrinkOrderCreate(BaseModel):
    code: str = Field(min_length=6, max_length=15, pattern=r"^\d{6,15}$")
    drink_id: int = Field(ge=1)
    quantity: int = Field(ge=1, le=50)
    guest_table: str = Field(min_length=1, max_length=80)

    @field_validator("guest_table")
    @classmethod
    def trim_order_table(cls, v: str) -> str:
        return v.strip()


class DrinkOrderOpenCreate(BaseModel):
    """Pedido de bebida sem autenticação — identifica pela mesa."""
    drink_id: int = Field(ge=1)
    quantity: int = Field(ge=1, le=50)
    guest_table: str = Field(min_length=1, max_length=80)

    @field_validator("guest_table")
    @classmethod
    def trim_table(cls, v: str) -> str:
        return v.strip()


class DrinkOrderOut(BaseModel):
    id: int
    guest_name: str
    guest_table: str | None = None
    drink_name: str
    quantity: int
    status: DrinkOrderStatus
    created_at: datetime
    delivered_at: datetime | None = None

    model_config = {"from_attributes": True}


class DrinkOrderStatusUpdate(BaseModel):
    status: DrinkOrderStatus
