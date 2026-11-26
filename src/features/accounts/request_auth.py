from dataclasses import dataclass

from starlette.requests import HTTPConnection
from starlette.responses import Response

from src.config import AuthConfig
from src.features.accounts.session_store import SessionStore
from src.features.accounts.user_model import Role


@dataclass(frozen=True)
class CurrentUser:
    """Who a request is from, as its session says. No username: authorising a request
    needs only the role, so it costs one Redis read and no database lookup."""

    id: str
    role: Role


_UNREAD = object()


def delete_session_cookie(response: Response, config: AuthConfig) -> None:
    """
    Add the Set-Cookie that deletes the session cookie to a response.

    :param response: The response to add it to.
    :type response: Response
    :param config: The ``auth`` section of the settings: the cookie's name and attributes.
    :type config: AuthConfig
    """
    response.delete_cookie(
        config.cookie_name, path="/", secure=config.cookie_secure, httponly=True, samesite="lax",
    )


class RequestAuth:
    """
    The session behind one HTTP request or one WebSocket connection, and the cookie that
    points at it.

    An HTTP request reads its session at most once. A WebSocket connection builds its
    context once and keeps it for its whole life, so it re-reads on every call: a
    subscription opened after logout must be refused.
    """

    def __init__(
        self,
        sessions: SessionStore,
        config: AuthConfig,
        token: str | None,
        response: Response | None,
        reuse_answer: bool,
    ):
        """
        :param sessions: Where sessions live.
        :type sessions: SessionStore
        :param config: The ``auth`` section of the settings: cookie name and attributes.
        :type config: AuthConfig
        :param token: The session cookie's value, if the request carried one.
        :type token: str | None
        :param response: Where Set-Cookie headers go; None where there is no response to set them on.
        :type response: Response | None
        :param reuse_answer: Whether the first answer is kept for later calls.
        :type reuse_answer: bool
        """
        self._sessions = sessions
        self._config = config
        self._token = token
        self._response = response
        self._reuse_answer = reuse_answer
        self._answer = _UNREAD

    @classmethod
    def from_connection(
        cls,
        connection: HTTPConnection,
        response: Response | None,
        sessions: SessionStore,
        config: AuthConfig,
    ) -> "RequestAuth":
        """
        Build the RequestAuth of an HTTP request or a WebSocket handshake.

        :param connection: The request or WebSocket; its cookie header carries the token.
        :type connection: HTTPConnection
        :param response: The response Set-Cookie headers are added to.
        :type response: Response | None
        :param sessions: Where sessions live.
        :type sessions: SessionStore
        :param config: The ``auth`` section of the settings.
        :type config: AuthConfig
        :rtype: RequestAuth
        """
        return cls(
            sessions,
            config,
            token=connection.cookies.get(config.cookie_name),
            response=response,
            reuse_answer=connection.scope["type"] == "http",
        )

    @property
    def token(self) -> str | None:
        """The session token this request carried, if any."""
        return self._token

    async def user(self) -> CurrentUser | None:
        """
        :return: The user whose live session this request carries, or None. A cookie that
            points at no session is deleted on the response.
        :rtype: CurrentUser | None
        :raises AuthUnavailableError: The session store did not answer.
        """
        if self._reuse_answer and self._answer is not _UNREAD:
            return self._answer
        user = None
        if self._token is not None:
            session = await self._sessions.read(self._token)
            if session is None:
                self.clear_cookie()
            else:
                user = CurrentUser(id=session.user_id, role=session.role)
        self._answer = user
        return user

    def set_cookie(self, token: str, remember: bool) -> None:
        """
        Point this response's client at a new session.

        :param token: The new session's token.
        :type token: str
        :param remember: Whether the cookie outlives the browser session. It is never
            re-sent, so its Max-Age is far longer than the session it points at.
        :type remember: bool
        """
        self._token = token
        self._answer = _UNREAD
        if self._response is None:
            return
        self._response.set_cookie(
            self._config.cookie_name,
            token,
            max_age=self._config.remember_cookie_max_age if remember else None,
            path="/",
            secure=self._config.cookie_secure,
            httponly=True,
            samesite="lax",
        )

    def clear_cookie(self) -> None:
        """Delete the session cookie on this response's client."""
        self._token = None
        self._answer = None
        if self._response is not None:
            delete_session_cookie(self._response, self._config)
