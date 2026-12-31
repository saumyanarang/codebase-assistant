"""All communication with GitHub.

Errors raised here never contain tokens, response bodies or full URLs, so they
are safe to log.
"""

import base64
import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

import httpx2 as httpx
from pydantic import BaseModel, SecretStr, ValidationError

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"  # noqa: S105 (not a secret)
API_URL = "https://api.github.com"
PAGE_SIZE = 100


class GitHubError(Exception):
    """GitHub could not be reached or gave an answer we cannot use."""


class GitHubAuthError(GitHubError):
    """GitHub rejected the user's token. They need to sign in again."""


class GitHubNotFoundError(GitHubError):
    """It does not exist, or this user may not see it. GitHub does not say which."""


class GitHubTooLargeError(GitHubError):
    """The repository's archive is over our limit."""


class GitHubUser(BaseModel):
    """The parts of a GitHub account that we use."""

    id: int
    login: str


class GitHubRepository(BaseModel):
    """The parts of a GitHub repository that we use."""

    id: int
    full_name: str
    private: bool
    default_branch: str


class GitHubTokens(BaseModel):
    """Tokens issued for one user."""

    access_token: SecretStr
    access_token_expires_at: datetime | None = None
    refresh_token: SecretStr | None = None


class GitHubClient:
    """Talks to GitHub's login pages and REST API."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        client_id: str,
        client_secret: SecretStr,
        callback_url: str,
    ) -> None:
        self._http = http
        self._client_id = client_id
        self._client_secret = client_secret
        self._callback_url = callback_url

    def authorize_url(self, state: str, code_verifier: str) -> str:
        """Return the GitHub page where the user approves the login.

        GitHub sees only a hash of code_verifier (PKCE). Exchanging the code needs
        the original, so a stolen code is useless on its own.
        """
        digest = hashlib.sha256(code_verifier.encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        query = {
            "client_id": self._client_id,
            "redirect_uri": self._callback_url,
            "state": state,
            # Asks for a token that expires, with a refresh token to renew it.
            "scope": "offline_access",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        return f"{AUTHORIZE_URL}?{urlencode(query)}"

    async def exchange_code(self, code: str, code_verifier: str) -> GitHubTokens:
        """Swap the one-time code from the login callback for tokens."""
        return await self._request_tokens(
            code=code, code_verifier=code_verifier, redirect_uri=self._callback_url
        )

    async def refresh(self, refresh_token: SecretStr) -> GitHubTokens:
        """Get new tokens. The old refresh token stops working immediately."""
        return await self._request_tokens(
            grant_type="refresh_token", refresh_token=refresh_token.get_secret_value()
        )

    async def get_user(self, token: SecretStr) -> GitHubUser:
        """Return the account that the token belongs to."""
        return _parse(GitHubUser, await self._get("/user", token))

    async def get_repository(
        self, token: SecretStr, github_id: int
    ) -> GitHubRepository:
        """Return a repository if this user may see it.

        Uses the permanent ID: a name could since have been taken by another
        repository.
        """
        data = await self._get(f"/repositories/{github_id}", token)
        return _parse(GitHubRepository, data)

    async def list_repositories(self, token: SecretStr) -> list[GitHubRepository]:
        """Return the repositories the user has installed our GitHub App on."""
        installations = await self._get_pages(
            "/user/installations", token, "installations"
        )
        found: dict[int, GitHubRepository] = {}
        for installation in installations:
            path = f"/user/installations/{int(installation['id'])}/repositories"
            for item in await self._get_pages(path, token, "repositories"):
                repository = _parse(GitHubRepository, item)
                found[repository.id] = repository
        return sorted(found.values(), key=lambda item: item.full_name.lower())

    async def get_commit_sha(
        self, token: SecretStr, github_id: int, branch: str
    ) -> str:
        """Return the newest commit of a branch."""
        # A branch name may contain characters with a special meaning in URLs.
        path = f"/repositories/{github_id}/commits/{quote(branch, safe='')}"
        sha = (await self._get(path, token)).get("sha")
        if not isinstance(sha, str):
            raise GitHubError("GitHub sent an unexpected answer")
        return sha

    async def download_archive(
        self,
        token: SecretStr,
        github_id: int,
        commit_sha: str,
        destination: Path,
        max_bytes: int,
    ) -> None:
        """Save a commit's files as a .tar.gz, stopping if it is too large.

        An archive has no Git history and, unlike "git clone", runs no Git
        commands on untrusted data.
        """
        url = f"{API_URL}/repositories/{github_id}/tarball/{commit_sha}"
        try:
            async with self._http.stream(
                "GET", url, headers=_api_headers(token)
            ) as response:
                _check_status(response)
                size = 0
                with destination.open("wb") as file:
                    async for part in response.aiter_bytes():
                        size += len(part)
                        if size > max_bytes:
                            raise GitHubTooLargeError("The archive is too large")
                        file.write(part)
        except httpx.HTTPError as error:
            raise _connection_error(error) from None

    async def _request_tokens(self, **parameters: str) -> GitHubTokens:
        body = {
            "client_id": self._client_id,
            "client_secret": self._client_secret.get_secret_value(),
            **parameters,
        }
        response = await self._send(
            "POST", TOKEN_URL, data=body, headers={"Accept": "application/json"}
        )
        data = _json(response)
        # GitHub reports a rejected code or refresh token with status 200.
        if "error" in data:
            if data["error"] in ("bad_verification_code", "bad_refresh_token"):
                raise GitHubAuthError("GitHub rejected the login")
            raise GitHubError("GitHub refused to issue a token")
        expires_in = data.get("expires_in")
        return _parse(
            GitHubTokens,
            {
                "access_token": data.get("access_token"),
                "refresh_token": data.get("refresh_token"),
                "access_token_expires_at": (
                    datetime.now(UTC) + timedelta(seconds=int(expires_in))
                    if expires_in
                    else None
                ),
            },
        )

    async def _get_pages(
        self, path: str, token: SecretStr, key: str
    ) -> list[dict[str, Any]]:
        """Collect a list that GitHub splits over several pages."""
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            params = {"per_page": PAGE_SIZE, "page": page}
            data = await self._get(path, token, params)
            batch = data.get(key)
            if not isinstance(batch, list):
                raise GitHubError("GitHub sent an unexpected answer")
            items += batch
            if len(batch) < PAGE_SIZE:
                return items
            page += 1

    async def _get(
        self, path: str, token: SecretStr, params: dict[str, int] | None = None
    ) -> dict[str, Any]:
        response = await self._send(
            "GET", f"{API_URL}{path}", params=params, headers=_api_headers(token)
        )
        return _json(response)

    async def _send(self, method: str, url: str, **options: Any) -> httpx.Response:
        """Send a request and turn every kind of failure into a GitHubError."""
        try:
            response = await self._http.request(method, url, **options)
        except httpx.HTTPError as error:
            raise _connection_error(error) from None
        _check_status(response)
        return response


def _api_headers(token: SecretStr) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token.get_secret_value()}",
    }


def _connection_error(error: httpx.HTTPError) -> GitHubError:
    return GitHubError(f"Could not reach GitHub ({type(error).__name__})")


def _check_status(response: httpx.Response) -> None:
    code = response.status_code
    if code == 401:
        raise GitHubAuthError("GitHub rejected the user's token")
    # 409 means that the repository has no commits yet.
    if code in (404, 409):
        raise GitHubNotFoundError("GitHub did not find it")
    if not response.is_success:
        raise GitHubError(f"GitHub answered with status {code}")


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except ValueError:
        raise GitHubError("GitHub sent an unexpected answer") from None
    if not isinstance(data, dict):
        raise GitHubError("GitHub sent an unexpected answer")
    return data


def _parse[Model: BaseModel](model: type[Model], data: dict[str, Any]) -> Model:
    try:
        return model.model_validate(data)
    except ValidationError:
        # The original error quotes the data, which may include a token.
        raise GitHubError("GitHub sent an unexpected answer") from None
