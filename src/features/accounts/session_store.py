import hashlib
import json
import secrets
import time
from dataclasses import dataclass

from src.config import AuthConfig
from src.constants.redis import SESSION_NAMESPACE, USER_SESSIONS_NAMESPACE
from src.errors import AuthUnavailableError
from src.features.accounts.user_model import Role
from src.platform.redis.redis_service import REDIS_UNAVAILABLE, RedisService


@dataclass(frozen=True)
class Session:
    """What a live session says about the request carrying its token."""

    user_id: str
    role: Role
    remember: bool


def _hash_token(token: str) -> str:
    # Redis holds the hash, so its contents alone cannot be replayed as cookies.
    return hashlib.sha256(token.encode()).hexdigest()


class SessionStore:
    """
    Server-side sessions in Redis, keyed by the SHA-256 of an opaque token.

    Expiry is Redis's alone: each session key carries its idle TTL, pushed back on use, and
    a cookie is only a pointer that is refused once the key is gone. A per-user set (no TTL,
    so ``volatile-lru`` never evicts it) lists each user's sessions for bulk revocation.

    Every Redis failure surfaces as ``AuthUnavailableError``: unlike the cache, an
    unanswered read cannot degrade to "not logged in".
    """

    def __init__(self, redis: RedisService, config: AuthConfig):
        """
        :param redis: The process's Redis connection.
        :type redis: RedisService
        :param config: The ``auth`` section of the settings.
        :type config: AuthConfig
        """
        self._redis = redis
        self._config = config

    async def create(self, user_id: str, role: Role, remember: bool) -> str:
        """
        Start a session.

        :param user_id: The user it belongs to.
        :type user_id: str
        :param role: The user's role, kept so a request needs no user lookup to authorise.
        :type role: Role
        :param remember: Whether it lives for ``remember_me_ttl`` rather than ``session_ttl``.
        :type remember: bool
        :return: The token, to be put in the cookie and nowhere else.
        :rtype: str
        :raises AuthUnavailableError: Redis did not answer.
        """
        token = secrets.token_urlsafe(32)
        token_hash = _hash_token(token)
        value = json.dumps({
            "user_id": user_id, "role": role.value, "remember": remember, "created_at": time.time(),
        })
        try:
            await self._prune(user_id)
            async with self._redis.client.pipeline(transaction=False) as pipe:
                pipe.set(self._session_key(token_hash), value, ex=self._ttl(remember))
                pipe.sadd(self._user_key(user_id), token_hash)
                await pipe.execute()
        except REDIS_UNAVAILABLE as e:
            raise AuthUnavailableError() from e
        return token

    async def read(self, token: str) -> Session | None:
        """
        Look a session up by its token, pushing its expiry back if it has gone stale.

        :param token: The cookie's value.
        :type token: str
        :return: The session, or None if it has expired or never existed.
        :rtype: Session | None
        :raises AuthUnavailableError: Redis did not answer.
        """
        key = self._session_key(_hash_token(token))
        try:
            async with self._redis.client.pipeline(transaction=False) as pipe:
                pipe.get(key)
                pipe.ttl(key)
                raw, remaining = await pipe.execute()
            if raw is None:
                return None
            data = json.loads(raw)
            full = self._ttl(data["remember"])
            if remaining < full - self._config.renew_interval:
                await self._redis.client.expire(key, full)
        except REDIS_UNAVAILABLE as e:
            raise AuthUnavailableError() from e
        return Session(user_id=data["user_id"], role=Role(data["role"]), remember=data["remember"])

    async def delete(self, token: str) -> None:
        """
        End one session (logout). Unknown tokens are ignored.

        :param token: The cookie's value.
        :type token: str
        :raises AuthUnavailableError: Redis did not answer.
        """
        token_hash = _hash_token(token)
        key = self._session_key(token_hash)
        try:
            raw = await self._redis.client.get(key)
            if raw is None:
                return
            async with self._redis.client.pipeline(transaction=False) as pipe:
                pipe.delete(key)
                pipe.srem(self._user_key(json.loads(raw)["user_id"]), token_hash)
                await pipe.execute()
        except REDIS_UNAVAILABLE as e:
            raise AuthUnavailableError() from e

    async def revoke_others(self, user_id: str, keep_token: str) -> None:
        """
        End every session of a user except one (after a password change on that one).

        :param user_id: Whose sessions end.
        :type user_id: str
        :param keep_token: The token of the session that survives.
        :type keep_token: str
        :raises AuthUnavailableError: Redis did not answer.
        """
        await self._revoke(user_id, keep=_hash_token(keep_token))

    async def revoke_all(self, user_id: str) -> None:
        """
        End every session of a user (after an operator reset their password).

        :param user_id: Whose sessions end.
        :type user_id: str
        :raises AuthUnavailableError: Redis did not answer.
        """
        await self._revoke(user_id, keep=None)

    async def _revoke(self, user_id: str, keep: str | None) -> None:
        user_key = self._user_key(user_id)
        try:
            doomed = [h for h in await self._redis.client.smembers(user_key) if h != keep]
            if not doomed:
                return
            async with self._redis.client.pipeline(transaction=False) as pipe:
                pipe.delete(*(self._session_key(h) for h in doomed))
                pipe.srem(user_key, *doomed)
                await pipe.execute()
        except REDIS_UNAVAILABLE as e:
            raise AuthUnavailableError() from e

    async def _prune(self, user_id: str) -> None:
        """Drop listed sessions whose key has expired, so the set does not grow forever."""
        user_key = self._user_key(user_id)
        members = list(await self._redis.client.smembers(user_key))
        if not members:
            return
        async with self._redis.client.pipeline(transaction=False) as pipe:
            for h in members:
                pipe.exists(self._session_key(h))
            exists = await pipe.execute()
        gone = [h for h, e in zip(members, exists) if not e]
        if gone:
            await self._redis.client.srem(user_key, *gone)

    def _ttl(self, remember: bool) -> int:
        return self._config.remember_me_ttl if remember else self._config.session_ttl

    def _session_key(self, token_hash: str) -> str:
        return self._redis.key(SESSION_NAMESPACE, token_hash)

    def _user_key(self, user_id: str) -> str:
        return self._redis.key(USER_SESSIONS_NAMESPACE, user_id)
