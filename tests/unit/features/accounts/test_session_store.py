"""SessionStore against a real Redis: what is stored, for how long, and what revokes it."""

import hashlib
import json

import pytest

from src.errors import AuthUnavailableError
from src.features.accounts.models.user_model import Role

pytestmark = pytest.mark.unit

USER_U = "656565656565656565656565"
USER_V = "707070707070707070707070"


def _session_key(redis_service, token: str) -> str:
    return redis_service.key("session", hashlib.sha256(token.encode()).hexdigest())


def _user_sessions_key(redis_service, user_id: str) -> str:
    return redis_service.key("user-sessions", user_id)


async def _set_remaining_ttl(redis_service, token: str, seconds: int) -> None:
    await redis_service.client.expire(_session_key(redis_service, token), seconds)


async def _ttl(redis_service, token: str) -> int:
    return await redis_service.client.ttl(_session_key(redis_service, token))


class TestCreate:
    async def test_stores_the_token_hash_not_the_token(self, session_store, redis_service, redis_keys):
        """
        Given an empty Redis
        When a session is created for user U with role admin
        Then the returned token appears in no Redis key
        And the key {prefix}:session:{sha256(token)} holds user_id U, role admin and remember
        """
        token = await session_store.create(USER_U, Role.ADMIN, remember=False)

        keys = await redis_keys()
        assert not any(token in k for k in keys)
        stored = json.loads(await redis_service.client.get(_session_key(redis_service, token)))
        assert stored["user_id"] == USER_U
        assert stored["role"] == "admin"
        assert stored["remember"] is False
        for k in keys:
            if await redis_service.client.type(k) == "string":
                assert token not in await redis_service.client.get(k)

    async def test_without_remember_me_lives_for_the_session_ttl(self, session_store, redis_service):
        """
        Given auth.session_ttl = 43200
        When a session is created with remember=False
        Then its key's TTL is 43200 seconds (within a second)
        """
        token = await session_store.create(USER_U, Role.USER, remember=False)

        assert 43199 <= await _ttl(redis_service, token) <= 43200

    async def test_with_remember_me_lives_for_the_remember_me_ttl(self, session_store, redis_service):
        """
        Given auth.remember_me_ttl = 1296000
        When a session is created with remember=True
        Then its key's TTL is 1296000 seconds (within a second)
        """
        token = await session_store.create(USER_U, Role.USER, remember=True)

        assert 1295999 <= await _ttl(redis_service, token) <= 1296000

    async def test_is_listed_under_its_user_with_no_ttl(self, session_store, redis_service):
        """
        Given an empty Redis
        When two sessions are created for user U
        Then {prefix}:user-sessions:U holds both session hashes
        And that set has no TTL
        """
        first = await session_store.create(USER_U, Role.USER, remember=False)
        second = await session_store.create(USER_U, Role.USER, remember=True)

        members = await redis_service.client.smembers(_user_sessions_key(redis_service, USER_U))
        assert members == {
            hashlib.sha256(first.encode()).hexdigest(),
            hashlib.sha256(second.encode()).hexdigest(),
        }
        assert await redis_service.client.ttl(_user_sessions_key(redis_service, USER_U)) == -1

    async def test_prunes_members_whose_session_is_gone(self, session_store, redis_service):
        """
        Given user U's set lists a session whose key has already expired
        When a new session is created for U
        Then the set lists only the new session
        """
        expired = await session_store.create(USER_U, Role.USER, remember=False)
        await redis_service.client.delete(_session_key(redis_service, expired))

        fresh = await session_store.create(USER_U, Role.USER, remember=False)

        members = await redis_service.client.smembers(_user_sessions_key(redis_service, USER_U))
        assert members == {hashlib.sha256(fresh.encode()).hexdigest()}


class TestRead:
    async def test_returns_the_session_of_a_live_token(self, session_store):
        """
        Given a session created for user U with role user
        When it is read by its token
        Then the session's user_id is U and its role is user
        """
        token = await session_store.create(USER_U, Role.USER, remember=False)

        session = await session_store.read(token)

        assert session.user_id == USER_U
        assert session.role == Role.USER

    async def test_unknown_token_reads_as_none(self, session_store):
        """
        Given no session for token "made-up"
        When it is read
        Then None is returned
        """
        assert await session_store.read("made-up") is None

    async def test_does_not_extend_a_session_used_within_the_renew_interval(self, session_store, redis_service):
        """
        Given a session with full TTL 43200 and renew_interval 3600
        And its TTL has fallen to 43200 - 100
        When it is read
        Then its TTL is still about 43200 - 100
        """
        token = await session_store.create(USER_U, Role.USER, remember=False)
        await _set_remaining_ttl(redis_service, token, 43200 - 100)

        await session_store.read(token)

        assert 43200 - 101 <= await _ttl(redis_service, token) <= 43200 - 100

    async def test_extends_a_session_idle_past_the_renew_interval(self, session_store, redis_service):
        """
        Given a session with full TTL 43200 and renew_interval 3600
        And its TTL has fallen to 43200 - 3601
        When it is read
        Then its TTL is back to 43200
        """
        token = await session_store.create(USER_U, Role.USER, remember=False)
        await _set_remaining_ttl(redis_service, token, 43200 - 3601)

        await session_store.read(token)

        assert 43199 <= await _ttl(redis_service, token) <= 43200

    async def test_extends_a_remember_me_session_to_its_own_ttl(self, session_store, redis_service):
        """
        Given a remember-me session with full TTL 1296000 whose TTL has fallen below 1296000 - 3600
        When it is read
        Then its TTL is back to 1296000, not to the 43200 of an ordinary session
        """
        token = await session_store.create(USER_U, Role.USER, remember=True)
        await _set_remaining_ttl(redis_service, token, 1296000 - 3601)

        await session_store.read(token)

        assert 1295999 <= await _ttl(redis_service, token) <= 1296000


class TestDelete:
    async def test_removes_the_session_and_its_listing(self, session_store, redis_service):
        """
        Given two sessions A and B for user U
        When A is deleted by its token
        Then A reads as None
        And U's set lists only B
        """
        a = await session_store.create(USER_U, Role.USER, remember=False)
        b = await session_store.create(USER_U, Role.USER, remember=False)

        await session_store.delete(a)

        assert await session_store.read(a) is None
        members = await redis_service.client.smembers(_user_sessions_key(redis_service, USER_U))
        assert members == {hashlib.sha256(b.encode()).hexdigest()}


class TestRevoke:
    async def test_revoke_others_keeps_only_the_current_session(self, session_store):
        """
        Given sessions A, B and C for user U, and session D for user V
        When U's sessions other than A are revoked
        Then A still reads, B and C read as None
        And D still reads
        """
        a, b, c = [await session_store.create(USER_U, Role.USER, remember=False) for _ in range(3)]
        d = await session_store.create(USER_V, Role.USER, remember=False)

        await session_store.revoke_others(USER_U, keep_token=a)

        assert await session_store.read(a) is not None
        assert await session_store.read(b) is None
        assert await session_store.read(c) is None
        assert await session_store.read(d) is not None

    async def test_revoke_all_removes_every_session_of_the_user(self, session_store):
        """
        Given sessions A and B for user U, and session D for user V
        When all of U's sessions are revoked
        Then A and B read as None
        And D still reads
        """
        a = await session_store.create(USER_U, Role.USER, remember=False)
        b = await session_store.create(USER_U, Role.USER, remember=True)
        d = await session_store.create(USER_V, Role.USER, remember=False)

        await session_store.revoke_all(USER_U)

        assert await session_store.read(a) is None
        assert await session_store.read(b) is None
        assert await session_store.read(d) is not None


class TestRedisUnavailable:
    async def test_read_raises_auth_unavailable(self, unreachable_session_store):
        """
        Given a SessionStore whose Redis does not answer
        When a token is read
        Then AuthUnavailableError is raised (not None: a missing answer is not "logged out")
        """
        with pytest.raises(AuthUnavailableError):
            await unreachable_session_store.read("any-token")

    async def test_create_raises_auth_unavailable(self, unreachable_session_store):
        """
        Given a SessionStore whose Redis does not answer
        When a session is created
        Then AuthUnavailableError is raised
        """
        with pytest.raises(AuthUnavailableError):
            await unreachable_session_store.create(USER_U, Role.USER, remember=False)
