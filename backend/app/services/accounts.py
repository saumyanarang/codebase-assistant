"""Users and their stored GitHub tokens."""

from datetime import UTC, datetime, timedelta

from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import DecryptionError, TokenCipher
from app.models import GitHubToken, User
from app.services.github import (
    GitHubAuthError,
    GitHubClient,
    GitHubTokens,
    GitHubUser,
)

# Renew a little early, so a token does not expire halfway through a request.
REFRESH_MARGIN = timedelta(minutes=5)


async def save_login(
    session: AsyncSession,
    cipher: TokenCipher,
    account: GitHubUser,
    tokens: GitHubTokens,
) -> User:
    """Create or update the user for a GitHub account. Does not commit."""
    # One statement, so two simultaneous first logins cannot create two users.
    user = await session.scalar(
        insert(User)
        .values(github_id=account.id, github_login=account.login)
        .on_conflict_do_update(
            index_elements=[User.github_id],
            set_={"github_login": account.login, "updated_at": func.now()},
        )
        .returning(User),
        execution_options={"populate_existing": True},
    )
    await session.merge(
        GitHubToken(user_id=user.id, **_encrypted_columns(cipher, tokens))
    )
    return user


async def get_access_token(
    session: AsyncSession, cipher: TokenCipher, github: GitHubClient, user_id: int
) -> SecretStr:
    """Return a working GitHub token for the user, renewing it if needed.

    Commits after renewing: GitHub has already cancelled the old tokens by then,
    so losing the new ones would sign the user out.
    """
    query = select(GitHubToken).where(GitHubToken.user_id == user_id)
    stored = await session.scalar(query)
    if stored is not None and _needs_refresh(stored):
        # A refresh token works once. The lock makes simultaneous requests take
        # turns, and the second one then finds the token already renewed.
        stored = await session.scalar(
            query.with_for_update(), execution_options={"populate_existing": True}
        )
        if stored is not None and _needs_refresh(stored):
            if stored.refresh_token_encrypted is None:
                raise GitHubAuthError("The user's GitHub token has expired")
            refresh_token = _decrypt(cipher, stored.refresh_token_encrypted)
            tokens = await github.refresh(refresh_token)
            for name, value in _encrypted_columns(cipher, tokens).items():
                setattr(stored, name, value)
        await session.commit()
    if stored is None:
        raise GitHubAuthError("The user has no GitHub token")
    return _decrypt(cipher, stored.access_token_encrypted)


def _needs_refresh(stored: GitHubToken) -> bool:
    expires_at = stored.access_token_expires_at
    return expires_at is not None and expires_at <= datetime.now(UTC) + REFRESH_MARGIN


def _encrypted_columns(
    cipher: TokenCipher, tokens: GitHubTokens
) -> dict[str, str | datetime | None]:
    refresh_token = tokens.refresh_token
    return {
        "access_token_encrypted": cipher.encrypt(
            tokens.access_token.get_secret_value()
        ),
        "access_token_expires_at": tokens.access_token_expires_at,
        "refresh_token_encrypted": (
            cipher.encrypt(refresh_token.get_secret_value()) if refresh_token else None
        ),
    }


def _decrypt(cipher: TokenCipher, value: str) -> SecretStr:
    try:
        return SecretStr(cipher.decrypt(value))
    except DecryptionError:
        raise GitHubAuthError("The user's GitHub token cannot be read") from None
