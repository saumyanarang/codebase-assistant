"""Values that several endpoints need, provided by FastAPI."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from pydantic import SecretStr

from app.core.config import Settings
from app.core.database import SessionDep
from app.core.security import TokenCipher
from app.models import User
from app.services.accounts import get_access_token
from app.services.github import GitHubClient
from app.services.sessions import find_user


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_settings)]


def session_cookie_name(settings: Settings) -> str:
    # Browsers accept the __Host- prefix only on secure cookies set by this exact
    # host, so another subdomain cannot plant one.
    return "__Host-session" if settings.secure_cookies else "session"


@dataclass(frozen=True)
class GitHubLogin:
    """What is needed to act on GitHub for a user."""

    client: GitHubClient
    cipher: TokenCipher


def get_github_login(request: Request) -> GitHubLogin:
    login: GitHubLogin | None = request.app.state.github_login
    if login is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "GitHub login is not configured"
        )
    return login


GitHubLoginDep = Annotated[GitHubLogin, Depends(get_github_login)]


async def get_current_user(
    request: Request, session: SessionDep, settings: SettingsDep
) -> User:
    """Return the signed-in user, or answer 401."""
    token = request.cookies.get(session_cookie_name(settings))
    user = await find_user(session, token) if token else None
    # Checked on every request, so removing someone from the list works at once.
    if user is None or not settings.may_sign_in(user.github_id):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_github_token(
    session: SessionDep, user: CurrentUser, login: GitHubLoginDep
) -> SecretStr:
    """Return a working GitHub token for the signed-in user."""
    return await get_access_token(session, login.cipher, login.client, user.id)


GitHubTokenDep = Annotated[SecretStr, Depends(get_github_token)]
