"""How a vote is attributed.

`affected_count` feeds `priority_score`, which feeds City Pulse. These tests cover the
identity rules that decide whether a vote counts once or many times.
"""
from __future__ import annotations

import uuid

from app.auth import AuthedUser
from app.models import User
from app.routers.issues import _free_contact, _local_user


class TestFreeContact:
    def test_returns_the_contact_when_nobody_holds_it(self, db):
        assert _free_contact(db, "+919999900000", uuid.uuid4()) == "+919999900000"

    def test_returns_none_for_a_missing_contact(self, db):
        assert _free_contact(db, None, uuid.uuid4()) is None
        assert _free_contact(db, "", uuid.uuid4()) is None

    def test_drops_a_contact_another_user_already_holds(self, db):
        """users.contact is UNIQUE and phone numbers get recycled. Dropping the
        decoration beats failing a citizen's report with a 500."""
        held = uuid.uuid4()
        db.add(User(id=held, contact="+919999900000"))
        db.commit()

        assert _free_contact(db, "+919999900000", uuid.uuid4()) is None

    def test_a_user_keeps_their_own_contact(self, db):
        mine = uuid.uuid4()
        db.add(User(id=mine, contact="+919999900000"))
        db.commit()

        assert _free_contact(db, "+919999900000", mine) == "+919999900000"


class TestLocalUser:
    def test_anonymous_maps_to_no_user_row(self, db):
        assert _local_user(db, None) is None
        assert db.query(User).count() == 0

    def test_first_sight_of_a_token_creates_the_row(self, db):
        uid = str(uuid.uuid4())
        row = _local_user(db, AuthedUser(id=uid, phone="+919999900000", email=None))
        assert str(row.id) == uid
        assert row.contact == "+919999900000"

    def test_the_supabase_id_is_reused_not_regenerated(self, db):
        """The local id must equal Supabase's, or the two records drift apart."""
        user = AuthedUser(id=str(uuid.uuid4()), phone="+919999900000", email=None)
        first = _local_user(db, user)
        db.commit()
        second = _local_user(db, user)
        assert first.id == second.id
        assert db.query(User).count() == 1

    def test_a_changed_contact_is_picked_up(self, db):
        uid = str(uuid.uuid4())
        _local_user(db, AuthedUser(id=uid, phone="+919999900000", email=None))
        db.commit()
        row = _local_user(db, AuthedUser(id=uid, phone="+918888800000", email=None))
        assert row.contact == "+918888800000"

    def test_a_recycled_contact_does_not_raise(self, db):
        """Regression: this used to hit the UNIQUE constraint and 500 the request."""
        db.add(User(id=uuid.uuid4(), contact="+919999900000"))
        db.commit()

        row = _local_user(db, AuthedUser(id=str(uuid.uuid4()), phone="+919999900000", email=None))
        db.commit()

        assert row is not None
        assert row.contact is None, "identity kept, colliding decoration dropped"
        assert db.query(User).count() == 2

    def test_email_only_identities_work(self, db):
        row = _local_user(db, AuthedUser(id=str(uuid.uuid4()), phone=None, email="a@b.c"))
        assert row.contact == "a@b.c"

    def test_an_identity_with_no_contact_at_all_works(self, db):
        row = _local_user(db, AuthedUser(id=str(uuid.uuid4()), phone=None, email=None))
        assert row.contact is None
