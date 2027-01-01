"""Tests for asking questions, from the API to the saved conversation."""

import httpx2 as httpx
import pytest
from conftest import sign_in
from fake_answer_model import FakeAnswerModel
from fake_embedder import FakeEmbedder
from fake_github import FakeGitHub
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, Message, RepoAccess
from app.services.answer_model import (
    MAX_REQUEST_BYTES,
    AnswerError,
    AnswerLimitError,
    ModelAnswer,
    Paragraph,
    SourceCitation,
)
from app.services.embeddings import EmbeddingError, EmbeddingLimitError
from app.services.indexing import Indexer

pytestmark = pytest.mark.anyio

FILES = {
    "auth.py": "def check_password(user, password):\n    return True\n",
    "mail.py": "def send_mail(address):\n    pass\n",
}


@pytest.fixture
async def url(api: httpx.AsyncClient, github: FakeGitHub, indexer: Indexer) -> str:
    """Connect and index a repository, and return its URL."""
    github.add_repository(11, "octocat/hello")
    github.files = dict(FILES)
    await sign_in(api, github)
    response = await api.post("/repositories", json={"github_id": 11})
    path = f"/repositories/{response.json()['id']}"
    await api.post(f"{path}/index")
    await indexer.run_next()
    return path


async def ask(api: httpx.AsyncClient, url: str, question: str, **more) -> dict:
    response = await api.post(f"{url}/questions", json={"question": question, **more})
    assert response.status_code == 200, response.text
    return response.json()


async def test_an_answer_cites_real_lines_of_the_indexed_commit(
    api: httpx.AsyncClient, url: str
) -> None:
    answer = await ask(api, url, "How is a password checked?")

    assert answer["answered"]
    assert answer["content"] == "It does this. [1]"
    [citation] = answer["citations"]
    assert (citation["path"], citation["start_line"], citation["end_line"]) == (
        "auth.py",
        1,
        2,
    )
    assert citation["url"].endswith(f"/blob/{'a' * 40}/auth.py#L1-L2")


async def test_no_evidence_gives_an_honest_non_answer(
    api: httpx.AsyncClient, url: str, answer_model: FakeAnswerModel
) -> None:
    answer_model.reply = ModelAnswer(answerable=False, paragraphs=[])
    answer = await ask(api, url, "What is the weather?")

    assert not answer["answered"]
    assert answer["citations"] == []
    assert "couldn't find enough evidence" in answer["content"]


async def test_a_follow_up_uses_the_conversation(
    api: httpx.AsyncClient, url: str, answer_model: FakeAnswerModel
) -> None:
    first = await ask(api, url, "How is a password checked?")
    conversation_id = first["conversation_id"]
    second = await ask(api, url, "Where is it called?", conversation_id=conversation_id)

    assert second["conversation_id"] == conversation_id
    _, sources, history = answer_model.calls[-1]
    assert [turn.role for turn in history] == ["user", "assistant"]
    # The follow-up names nothing itself, so this comes from the first question.
    assert sources[0].path == "auth.py"

    path = f"{url}/conversations/{conversation_id}"
    saved = (await api.get(path)).json()
    assert [m["role"] for m in saved["messages"]] == ["user", "assistant"] * 2
    assert saved["title"] == "How is a password checked?"
    assert len((await api.get(f"{url}/conversations")).json()) == 1

    assert (await api.delete(path)).status_code == 204
    assert (await api.get(path)).status_code == 404


async def test_questions_need_an_indexed_repository(
    api: httpx.AsyncClient, github: FakeGitHub, answer_model: FakeAnswerModel
) -> None:
    github.add_repository(11, "octocat/hello")
    await sign_in(api, github)
    created = (await api.post("/repositories", json={"github_id": 11})).json()
    path = f"/repositories/{created['id']}/questions"

    assert (await api.post(path, json={"question": "How?"})).status_code == 409
    assert answer_model.calls == []


async def test_a_repository_without_code_is_answered_without_the_model(
    api: httpx.AsyncClient,
    url: str,
    github: FakeGitHub,
    indexer: Indexer,
    answer_model: FakeAnswerModel,
) -> None:
    github.files = {}
    await api.post(f"{url}/index")
    await indexer.run_next()

    assert not (await ask(api, url, "How?"))["answered"]
    assert answer_model.calls == []


async def test_other_users_cannot_ask_or_read(
    api: httpx.AsyncClient, url: str, github: FakeGitHub, answer_model: FakeAnswerModel
) -> None:
    mine = await ask(api, url, "How is a password checked?")
    conversation = f"{url}/conversations/{mine['conversation_id']}"
    answer_model.calls.clear()
    github.user = {"id": 502, "login": "someone-else"}
    await sign_in(api, github)

    asked = await api.post(f"{url}/questions", json={"question": "How?"})
    assert asked.status_code == 404
    assert (await api.get(conversation)).status_code == 404
    assert answer_model.calls == []

    # Access to the repository still gives no access to someone's conversations.
    await api.post("/repositories", json={"github_id": 11})
    assert (await api.get(f"{url}/conversations")).json() == []
    assert (await api.get(conversation)).status_code == 404
    assert (await api.delete(conversation)).status_code == 404
    continued = await api.post(
        f"{url}/questions",
        json={"question": "How?", "conversation_id": mine["conversation_id"]},
    )
    assert continued.status_code == 404


async def test_access_lost_while_answering_saves_nothing(
    api: httpx.AsyncClient,
    url: str,
    answer_model: FakeAnswerModel,
    db_session: AsyncSession,
) -> None:
    write_answer = answer_model.answer

    async def lose_access(*arguments):
        await db_session.execute(delete(RepoAccess))
        await db_session.commit()
        return await write_answer(*arguments)

    answer_model.answer = lose_access
    response = await api.post(f"{url}/questions", json={"question": "How?"})

    assert response.status_code == 404
    count = select(func.count()).select_from(Conversation)
    assert await db_session.scalar(count) == 0


async def test_failures_save_nothing_and_hide_details(
    api: httpx.AsyncClient,
    url: str,
    embedder: FakeEmbedder,
    answer_model: FakeAnswerModel,
    db_session: AsyncSession,
) -> None:
    answer_model.error = AnswerError("private detail")
    first = await api.post(f"{url}/questions", json={"question": "How?"})
    embedder.error = EmbeddingError("private detail")
    second = await api.post(f"{url}/questions", json={"question": "How?"})

    for response in (first, second):
        assert response.status_code == 502
        assert "private" not in response.text
    assert await db_session.scalar(select(func.count()).select_from(Message)) == 0


async def test_the_rate_limit_tells_the_user_when_to_try_again(
    api: httpx.AsyncClient,
    url: str,
    embedder: FakeEmbedder,
    answer_model: FakeAnswerModel,
    db_session: AsyncSession,
) -> None:
    answer_model.error = AnswerLimitError(retry_after=8)
    first = await api.post(f"{url}/questions", json={"question": "How?"})
    embedder.error = EmbeddingLimitError()
    second = await api.post(f"{url}/questions", json={"question": "How?"})

    assert [first.status_code, second.status_code] == [429, 429]
    assert first.headers["retry-after"] == "8"
    assert second.headers["retry-after"] == "61"
    assert await db_session.scalar(select(func.count()).select_from(Message)) == 0


async def test_code_left_out_of_the_request_cannot_be_cited(
    api: httpx.AsyncClient,
    url: str,
    github: FakeGitHub,
    indexer: Indexer,
    answer_model: FakeAnswerModel,
) -> None:
    body = "    print('password')\n" * 200
    github.files = {f"f{n}.py": f"def password_{n}():\n{body}" for n in range(9)}
    await api.post(f"{url}/index")
    await indexer.run_next()
    await ask(api, url, "password")
    _, sources, _ = answer_model.calls[-1]
    assert 0 < sum(len(s.content) for s in sources) < MAX_REQUEST_BYTES
    assert len(sources) < 9

    citation = SourceCitation(source=len(sources) + 1, start_line=1, end_line=1)
    answer_model.reply = ModelAnswer(
        answerable=True, paragraphs=[Paragraph(text="Unseen.", citations=[citation])]
    )
    assert not (await ask(api, url, "password"))["answered"]


@pytest.mark.parametrize("question", ["", "   ", "x" * 2001])
async def test_empty_and_huge_questions_are_rejected(
    api: httpx.AsyncClient, github: FakeGitHub, question: str
) -> None:
    github.add_repository(11, "octocat/hello")
    await sign_in(api, github)
    created = (await api.post("/repositories", json={"github_id": 11})).json()
    response = await api.post(
        f"/repositories/{created['id']}/questions", json={"question": question}
    )
    assert response.status_code == 422


async def test_a_third_question_still_knows_the_first(
    api: httpx.AsyncClient, url: str, answer_model: FakeAnswerModel
) -> None:
    first = await ask(api, url, "How is a password checked?")
    more = {"conversation_id": first["conversation_id"]}
    await ask(api, url, "Explain the steps.", **more)
    await ask(api, url, "And afterwards?", **more)

    _, sources, history = answer_model.calls[-1]
    assert len(history) == 4
    # Neither follow-up names it, so this comes from the first question.
    assert sources[0].path == "auth.py"


async def test_broad_questions_see_the_whole_repository(
    api: httpx.AsyncClient,
    url: str,
    github: FakeGitHub,
    indexer: Indexer,
    embedder: FakeEmbedder,
    answer_model: FakeAnswerModel,
) -> None:
    github.files = {
        "README.md": "# Shop\nSells books.\n\n## Parts\nAn API and a worker.\n",
        "pyproject.toml": '[project]\nname = "shop"\n',
        "shop/main.py": "import x\n\ndef start():\n    a = 1\n    return a\n",
        "shop/mail.py": '"""Sends mail."""\n' + "x = 1\n" * 50,
        "web/page.tsx": "export const Page = () => null;\n",
        "tests/test_mail.py": "def test_mail():\n    pass\n",
    }
    await api.post(f"{url}/index")
    await indexer.run_next()
    # No search is needed, so a failing embedding service does not matter.
    embedder.error = EmbeddingError("unused")
    answer = await ask(api, url, "Explain this codebase")

    assert answer["answered"]
    assert answer["citations"][0]["path"] == "README.md"
    _, sources, _ = answer_model.calls[-1]
    assert [(s.path, s.start_line, s.end_line) for s in sources] == [
        ("README.md", 1, 2),
        ("README.md", 4, 5),
        ("shop/main.py", 3, 5),
        ("pyproject.toml", 1, 2),
        ("shop/mail.py", 1, 10),
        ("web/page.tsx", 1, 1),
        ("shop/main.py", 1, 1),
    ]


async def test_an_overview_is_refused_without_evidence(
    api: httpx.AsyncClient, url: str, answer_model: FakeAnswerModel
) -> None:
    # The model claims something, but cites lines it was not shown.
    made_up = SourceCitation(source=1, start_line=500, end_line=501)
    answer_model.reply = ModelAnswer(
        answerable=True, paragraphs=[Paragraph(text="Invented.", citations=[made_up])]
    )
    assert not (await ask(api, url, "Explain this codebase"))["answered"]
