"""Signing in with GitHub, and signing out."""

import secrets
from urllib.parse import urljoin

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict

from app.api.dependencies import (
    CurrentUser,
    GitHubLoginDep,
    SettingsDep,
    session_cookie_name,
)
from app.core.database import SessionDep
from app.core.security import new_token
from app.services.accounts import save_login
from app.services.sessions import SESSION_LIFETIME, end_session, start_session

router = APIRouter(prefix="/auth", tags=["auth"])

LOGIN_COOKIE = "github_login"
LOGIN_COOKIE_SECONDS = 600


class UserResponse(BaseModel):
    """The signed-in user."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    github_login: str


@router.get("/github/login")
def start_login(login: GitHubLoginDep, settings: SettingsDep) -> RedirectResponse:
    """Send the browser to GitHub.

    The cookie remembers two secrets for the callback. "state" proves that this
    browser started the login; the other completes PKCE.
    """
    state, code_verifier = new_token(), new_token()
    response = RedirectResponse(
        login.client.authorize_url(state, code_verifier), status.HTTP_302_FOUND
    )
    response.set_cookie(
        LOGIN_COOKIE,
        f"{state}.{code_verifier}",
        max_age=LOGIN_COOKIE_SECONDS,
        path="/auth/github",
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )
    return response


@router.get("/github/callback")
async def finish_login(
    request: Request,
    session: SessionDep,
    login: GitHubLoginDep,
    settings: SettingsDep,
    state: str = "",
    code: str = "",
) -> RedirectResponse:
    """Finish the login when GitHub sends the browser back."""
    expected_state, _, code_verifier = request.cookies.get(LOGIN_COOKIE, "").partition(
        "."
    )
    # Without this check, an attacker could sign a victim in to the attacker's
    # account by getting them to open a prepared callback link.
    if not expected_state or not secrets.compare_digest(
        state.encode(), expected_state.encode()
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "This login has expired. Start again."
        )
    if not code:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "GitHub login was cancelled")

    tokens = await login.client.exchange_code(code, code_verifier)
    account = await login.client.get_user(tokens.access_token)
    if not settings.may_sign_in(account.id):
        # Nothing about this person is saved. The frontend's start page explains it.
        start_page = urljoin(settings.login_redirect_url, "/?reason=not-invited")
        response = RedirectResponse(start_page, status.HTTP_302_FOUND)
        response.delete_cookie(LOGIN_COOKIE, path="/auth/github")
        return response
    user = await save_login(session, login.cipher, account, tokens)
    session_token = await start_session(session, user)
    await session.commit()

    response = RedirectResponse(settings.login_redirect_url, status.HTTP_302_FOUND)
    response.delete_cookie(LOGIN_COOKIE, path="/auth/github")
    # HttpOnly hides the cookie from JavaScript. SameSite=Lax stops other sites
    # from sending it with POST and DELETE requests (CSRF).
    response.set_cookie(
        session_cookie_name(settings),
        session_token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path="/",
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )
    return response


@router.get("/me")
def get_me(user: CurrentUser) -> UserResponse:
    """Return the signed-in user."""
    return UserResponse.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def log_out(
    request: Request, response: Response, session: SessionDep, settings: SettingsDep
) -> None:
    """End the session. Succeeds even if there is none."""
    name = session_cookie_name(settings)
    if token := request.cookies.get(name):
        await end_session(session, token)
        await session.commit()
    response.delete_cookie(
        name, path="/", httponly=True, secure=settings.secure_cookies, samesite="lax"
    )
