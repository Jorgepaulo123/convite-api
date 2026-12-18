import unittest

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.account_auth import get_optional_account
from app.database import Base
from app.models import InvitationEvent, InvitationRsvp, UserAccount
from app.routers.accounts import (
    list_account_events,
    login_account,
    logout_account,
    register_account,
)
from app.schemas import AccountEventOut, AccountLogin, AccountRegister


class AccountApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()

    def tearDown(self) -> None:
        self.session.close()
        self.engine.dispose()

    def test_registration_login_and_logout(self) -> None:
        registered = register_account(
            AccountRegister(
                display_name="  Ana Silva ",
                email=" ANA@Example.com ",
                password="safe-password-123",
            ),
            self.session,
        )
        stored_account = self.session.query(UserAccount).one()
        self.assertEqual(stored_account.email, "ana@example.com")
        self.assertNotEqual(stored_account.password_hash, "safe-password-123")

        logged_in = login_account(
            AccountLogin(email="ana@example.com", password="safe-password-123"),
            self.session,
        )
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials=logged_in.access_token,
        )
        self.assertEqual(
            get_optional_account(credentials, self.session).id,
            registered.account.id,
        )

        logout_account(credentials, stored_account, self.session)
        self.assertIsNone(get_optional_account(credentials, self.session))

    def test_duplicate_registration_and_invalid_password_are_rejected(self) -> None:
        register_account(
            AccountRegister(
                display_name="Ana",
                email="ana@example.com",
                password="safe-password-123",
            ),
            self.session,
        )

        with self.assertRaises(HTTPException) as duplicate:
            register_account(
                AccountRegister(
                    display_name="Ana Outra",
                    email="ANA@example.com",
                    password="safe-password-456",
                ),
                self.session,
            )
        self.assertEqual(duplicate.exception.status_code, 409)

        with self.assertRaises(HTTPException) as invalid_login:
            login_account(
                AccountLogin(email="ana@example.com", password="wrong-password"),
                self.session,
            )
        self.assertEqual(invalid_login.exception.status_code, 401)

    def test_account_event_dashboard_reports_people_by_rsvp_status(self) -> None:
        account = register_account(
            AccountRegister(
                display_name="Ana",
                email="ana@example.com",
                password="safe-password-123",
            ),
            self.session,
        ).account
        event = InvitationEvent(
            slug="ana-e-paulo",
            edit_key_hash="0" * 64,
            owner_id=account.id,
            event_type="wedding",
            title="Ana e Paulo",
            hosts="Ana e Paulo",
            event_date="2027-06-12",
        )
        self.session.add(event)
        self.session.flush()
        self.session.add_all(
            [
                InvitationRsvp(
                    event_id=event.id,
                    guest_name="João",
                    attending=True,
                    party_size=3,
                ),
                InvitationRsvp(
                    event_id=event.id,
                    guest_name="Maria",
                    attending=False,
                    party_size=2,
                ),
            ]
        )
        other_account = UserAccount(
            display_name="Rui",
            email="rui@example.com",
            password_hash="test-password-hash",
        )
        self.session.add(other_account)
        self.session.flush()
        self.session.add(
            InvitationEvent(
                slug="rui-aniversario",
                edit_key_hash="1" * 64,
                owner_id=other_account.id,
                event_type="birthday",
                title="Aniversário do Rui",
                hosts="Rui",
            )
        )
        self.session.commit()

        dashboard_events = list_account_events(account, self.session)

        self.assertEqual(len(dashboard_events), 1)
        self.assertIsInstance(dashboard_events[0], AccountEventOut)
        self.assertEqual(dashboard_events[0].accepted_people, 3)
        self.assertEqual(dashboard_events[0].declined_people, 2)
        self.assertEqual(dashboard_events[0].response_count, 2)
        self.assertTrue(dashboard_events[0].rsvp_enabled)


if __name__ == "__main__":
    unittest.main()
