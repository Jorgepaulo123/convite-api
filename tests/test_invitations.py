import asyncio
from io import BytesIO
import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.datastructures import Headers
from starlette.datastructures import UploadFile

from app.config import UPLOAD_DIR
from app.database import Base
from app.models import InvitationEvent, UserAccount
from app.routers.invitations import (
    create_invitation,
    create_rsvp,
    delete_invitation_gallery_image,
    get_invitation,
    list_rsvps,
    update_invitation,
    upload_invitation_gallery_image,
)
from app.schemas import InvitationEventCreate, InvitationEventUpdate, InvitationRsvpCreate


class InvitationApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        self.account = UserAccount(
            display_name="Ana",
            email="ana@example.com",
            password_hash="test-password-hash",
        )
        self.session.add(self.account)
        self.session.commit()

    def tearDown(self) -> None:
        self.session.close()
        self.engine.dispose()

    def create_event(self, **overrides):
        values = {
            "event_type": "wedding",
            "title": "Ana e Paulo",
            "hosts": "Ana e Paulo",
            "event_date": "2027-06-12",
        }
        values.update(overrides)
        return create_invitation(InvitationEventCreate(**values), self.session, self.account)

    def test_events_are_independent_and_only_their_owner_can_edit(self) -> None:
        first = self.create_event()
        second = self.create_event()

        self.assertNotEqual(first.slug, second.slug)
        stored_first = self.session.query(InvitationEvent).filter_by(slug=first.slug).one()
        self.assertEqual(stored_first.owner_id, self.account.id)
        other_account = UserAccount(
            display_name="Paulo",
            email="paulo@example.com",
            password_hash="test-password-hash",
        )
        self.session.add(other_account)
        self.session.commit()
        with self.assertRaises(HTTPException) as error:
            update_invitation(
                first.slug,
                InvitationEventUpdate(title="Alterado"),
                None,
                self.session,
                other_account,
            )
        self.assertEqual(error.exception.status_code, 403)

        updated = update_invitation(
            first.slug,
            InvitationEventUpdate(title="Novo título"),
            None,
            self.session,
            self.account,
        )
        self.assertEqual(updated.title, "Novo título")
        self.assertEqual(second.title, "Ana e Paulo")

    def test_supported_event_types_are_persisted(self) -> None:
        graduation = self.create_event(event_type="graduation", title="Formatura da Lia")
        birthday = self.create_event(event_type="birthday", title="Aniversário do Rui")

        self.assertEqual(graduation.event_type, "graduation")
        self.assertEqual(birthday.event_type, "birthday")

    def test_gallery_image_upload_is_public_and_can_be_removed(self) -> None:
        event = self.create_event()
        image = UploadFile(
            filename="memoria.jpg",
            file=BytesIO(b"image-data"),
            headers=Headers({"content-type": "image/jpeg"}),
        )

        uploaded = asyncio.run(
            upload_invitation_gallery_image(
                event.slug,
                image,
                None,
                self.session,
                self.account,
            )
        )
        public_event = get_invitation(event.slug, self.session)
        self.assertEqual(len(public_event.gallery), 1)
        self.assertEqual(public_event.gallery[0].url, uploaded.url)

        delete_invitation_gallery_image(
            event.slug,
            uploaded.id,
            None,
            self.session,
            self.account,
        )
        self.assertEqual(get_invitation(event.slug, self.session).gallery, [])
        self.assertFalse((UPLOAD_DIR / uploaded.url.removeprefix("/uploads/")).exists())

    def test_rsvp_is_saved_per_event_and_can_be_closed(self) -> None:
        event = self.create_event()
        rsvp = create_rsvp(
            event.slug,
            InvitationRsvpCreate(guest_name="Convidado", attending=True, party_size=2),
            self.session,
        )
        responses = list_rsvps(event.slug, None, self.session, self.account)
        self.assertEqual(rsvp.guest_name, "Convidado")
        self.assertEqual(len(responses), 1)
        self.assertEqual(responses[0].party_size, 2)

        update_invitation(
            event.slug,
            InvitationEventUpdate(rsvp_enabled=False),
            None,
            self.session,
            self.account,
        )
        with self.assertRaises(HTTPException) as error:
            create_rsvp(
                event.slug,
                InvitationRsvpCreate(guest_name="Outro", attending=True),
                self.session,
            )
        self.assertEqual(error.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
