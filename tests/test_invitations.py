import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import InvitationEvent
from app.routers.invitations import create_invitation, create_rsvp, list_rsvps, update_invitation
from app.schemas import InvitationEventCreate, InvitationEventUpdate, InvitationRsvpCreate


class InvitationApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()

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
        return create_invitation(InvitationEventCreate(**values), self.session)

    def test_events_are_independent_and_require_their_private_edit_key(self) -> None:
        first = self.create_event()
        second = self.create_event()

        self.assertNotEqual(first.slug, second.slug)
        stored_first = self.session.query(InvitationEvent).filter_by(slug=first.slug).one()
        self.assertNotEqual(stored_first.edit_key_hash, first.edit_key)
        with self.assertRaises(HTTPException) as error:
            update_invitation(first.slug, InvitationEventUpdate(title="Alterado"), "wrong-key", self.session)
        self.assertEqual(error.exception.status_code, 403)

        updated = update_invitation(
            first.slug,
            InvitationEventUpdate(title="Novo título"),
            first.edit_key,
            self.session,
        )
        self.assertEqual(updated.title, "Novo título")
        self.assertEqual(second.title, "Ana e Paulo")

    def test_supported_event_types_are_persisted(self) -> None:
        graduation = self.create_event(event_type="graduation", title="Formatura da Lia")
        birthday = self.create_event(event_type="birthday", title="Aniversário do Rui")

        self.assertEqual(graduation.event_type, "graduation")
        self.assertEqual(birthday.event_type, "birthday")

    def test_rsvp_is_saved_per_event_and_can_be_closed(self) -> None:
        event = self.create_event()
        rsvp = create_rsvp(
            event.slug,
            InvitationRsvpCreate(guest_name="Convidado", attending=True, party_size=2),
            self.session,
        )
        responses = list_rsvps(event.slug, event.edit_key, self.session)
        self.assertEqual(rsvp.guest_name, "Convidado")
        self.assertEqual(len(responses), 1)
        self.assertEqual(responses[0].party_size, 2)

        update_invitation(
            event.slug,
            InvitationEventUpdate(rsvp_enabled=False),
            event.edit_key,
            self.session,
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
