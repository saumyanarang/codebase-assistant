"""An in-memory GitHub, so tests need no network or credentials."""

import base64
import hashlib
from urllib.parse import parse_qs

import httpx2 as httpx


class FakeGitHub:
    """Answers the requests our client makes, enforcing GitHub's main rules."""

    def __init__(self) -> None:
        self.user = {"id": 501, "login": "octocat"}
        self.repositories: dict[int, dict] = {}
        self.installed: list[int] = []
        # Set to answer every API request with this status instead.
        self.failure: int | None = None
        self.token_lifetime = 28800
        self.requests: list[str] = []
        self._challenges: dict[str, str] = {}
        self._access_token = ""
        self._refresh_token = ""
        self._issued = 0

    def add_repository(
        self, github_id: int, full_name: str, *, private: bool = True
    ) -> None:
        self.repositories[github_id] = {
            "id": github_id,
            "full_name": full_name,
            "private": private,
            "default_branch": "main",
        }
        self.installed.append(github_id)

    def approve(self, challenge: str) -> str:
        """Act as a user approving the login. Returns the one-time code."""
        code = f"code-{len(self._challenges)}"
        self._challenges[code] = challenge
        return code

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requests.append(path)
        if path == "/login/oauth/access_token":
            return self._token(parse_qs(request.content.decode()))
        if self.failure is not None:
            return httpx.Response(self.failure, json={"message": "failure"})
        if request.headers.get("Authorization") != f"Bearer {self._access_token}":
            return httpx.Response(401, json={"message": "Bad credentials"})
        return self._api(path, request.url.params)

    def _api(self, path: str, params: httpx.QueryParams) -> httpx.Response:
        if path == "/user":
            return httpx.Response(200, json=self.user)
        if path == "/user/installations":
            return httpx.Response(200, json={"installations": [{"id": 9}]})
        if path == "/user/installations/9/repositories":
            size, page = int(params["per_page"]), int(params["page"])
            ids = self.installed[(page - 1) * size : page * size]
            items = [self.repositories[i] for i in ids]
            return httpx.Response(200, json={"repositories": items})
        if path.startswith("/repositories/"):
            repository = self.repositories.get(int(path.split("/")[2]))
            if repository is not None:
                return httpx.Response(200, json=repository)
        return httpx.Response(404, json={"message": "Not Found"})

    def _token(self, form: dict[str, list[str]]) -> httpx.Response:
        if form["client_secret"] != ["test-client-secret"]:
            return httpx.Response(200, json={"error": "incorrect_client_credentials"})
        if form.get("grant_type") == ["refresh_token"]:
            if form["refresh_token"] != [self._refresh_token]:
                return httpx.Response(200, json={"error": "bad_refresh_token"})
        else:
            # pop: a code works only once.
            challenge = self._challenges.pop(form["code"][0], None)
            digest = hashlib.sha256(form["code_verifier"][0].encode()).digest()
            expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
            if challenge != expected:
                return httpx.Response(200, json={"error": "bad_verification_code"})
        self._issued += 1
        self._access_token = f"access-{self._issued}"
        self._refresh_token = f"refresh-{self._issued}"
        return httpx.Response(
            200,
            json={
                "access_token": self._access_token,
                "refresh_token": self._refresh_token,
                "expires_in": self.token_lifetime,
                "token_type": "bearer",
            },
        )
