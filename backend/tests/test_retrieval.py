"""Tests for search: keywords, access, and quality on a small sample project.

The fake embedder only recognises shared words, so these numbers show that the
search works, not how good it is with real embeddings.
"""

import pytest
from factories import make_repository, make_user
from fake_embedder import FakeEmbedder
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chunk, File, RepoAccess, Repository, User
from app.services.chunking import chunk_python
from app.services.retrieval import (
    RetrievedChunk,
    is_overview_question,
    keywords,
    search,
)

pytestmark = pytest.mark.anyio

PROJECT = {
    "shop/cart.py": '''
class Cart:
    """Holds the items a customer wants to buy."""

    def add_item(self, product, quantity):
        self.items[product] = quantity

    def total_price(self):
        """Sum the price of all items, including tax."""
        return sum(p.price * q for p, q in self.items.items()) * TAX
''',
    "shop/payment.py": '''
def charge_card(card, amount):
    """Take a payment from a credit card."""
    return gateway.charge(card.number, amount)

def refundPayment(payment):
    """Give the money back."""
    gateway.refund(payment.id)
''',
    "shop/users.py": '''
def hash_password(password):
    """Protect a password before saving it."""
    return bcrypt.hash(password)

def login(email, password):
    """Check the password and start a session."""
    return create_session(find_user(email))
''',
    "shop/email.py": '''
def send_receipt(order):
    """Email a receipt after an order is paid."""
    mailer.send(order.email, os.path.join("templates", "receipt.html"))
''',
    "shop/stock.py": '''
RESTOCK_LIMIT = 5

def needs_restock(product):
    """Whether the warehouse is running low on a product."""
    return product.stock < RESTOCK_LIMIT
''',
}

# Each question with the symbol that answers it.
QUESTIONS = [
    ("How is the total price of a cart calculated?", "Cart.total_price"),
    ("Where do we charge a credit card?", "charge_card"),
    ("How can a payment be refunded? refundPayment", "refundPayment"),
    ("How are passwords protected before saving? password", "hash_password"),
    ("What happens when a user starts a session with login?", "login"),
    ("When is a receipt email sent?", "send_receipt"),
    ("How do we know the warehouse is running low?", "needs_restock"),
    ("What does add_item do?", "Cart.add_item"),
]


@pytest.fixture
async def project(db_session: AsyncSession) -> tuple[User, Repository]:
    """Save the sample project, and a user who may see it."""
    user, repository = make_user(), make_repository()
    repository.indexed_commit_sha = "abc"
    db_session.add_all([user, repository])
    await db_session.flush()
    db_session.add(RepoAccess(user_id=user.id, repository_id=repository.id))
    await save_files(db_session, repository, PROJECT)
    return user, repository


async def save_files(
    session: AsyncSession, repository: Repository, files: dict[str, str]
) -> None:
    embedder = FakeEmbedder()
    for path, source in files.items():
        chunks = chunk_python(source)
        texts = [f"{path}\n{c.symbol}\n{c.content}" for c in chunks]
        vectors = [v async for batch in embedder.embed_documents(texts) for v in batch]
        file = File(
            repository_id=repository.id, path=path, content_hash="x", line_count=99
        )
        file.chunks = [
            Chunk(**vars(chunk), embedding=vector)
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        session.add(file)
    await session.commit()


async def find(
    session: AsyncSession,
    user: User,
    repository: Repository,
    question: str,
    vector: list[float] | None = None,
) -> list[RetrievedChunk]:
    return await search(
        session,
        user_id=user.id,
        repository_id=repository.id,
        question=question,
        vector=vector or await FakeEmbedder().embed_query(question),
    )


async def test_the_right_code_is_found_near_the_top(
    db_session: AsyncSession, project: tuple[User, Repository]
) -> None:
    ranks = []
    for question, symbol in QUESTIONS:
        found = [chunk.symbol for chunk in await find(db_session, *project, question)]
        assert symbol in found[:3], (question, found)
        ranks.append(found.index(symbol) + 1)

    # Mean reciprocal rank: 1.0 would mean always first, 0.5 always second.
    assert sum(1 / rank for rank in ranks) / len(ranks) >= 0.8, ranks


@pytest.mark.parametrize(
    ("question", "symbol"),
    [
        ("refund_payment", "refundPayment"),  # Other naming style.
        ("RESTOCK LIMIT", "needs_restock"),
        ("os.path.join", "send_receipt"),
    ],
)
async def test_exact_names_are_found_even_if_the_vector_is_useless(
    db_session: AsyncSession,
    project: tuple[User, Repository],
    question: str,
    symbol: str,
) -> None:
    useless = [1.0] + [0.0] * 1023
    found = await find(db_session, *project, question, useless)

    assert symbol in [chunk.symbol for chunk in found[:2]]


async def test_results_never_come_from_other_repositories(
    db_session: AsyncSession, project: tuple[User, Repository]
) -> None:
    user, repository = project
    private = make_repository(github_id=2, full_name="other/private")
    stranger = make_user(github_id=2)
    db_session.add_all([private, stranger])
    await db_session.flush()
    await save_files(db_session, private, {"x.py": "def charge_card(): private\n"})

    found = await find(db_session, user, repository, "charge_card")
    assert found
    assert {chunk.repository for chunk in found} == {repository.full_name}
    assert await find(db_session, user, private, "charge_card") == []
    assert await find(db_session, stranger, repository, "charge_card") == []


async def test_questions_with_only_symbols_or_stop_words_are_safe(
    db_session: AsyncSession, project: tuple[User, Repository]
) -> None:
    for question in ("???", "how does it work", "' | & ! :* <->"):
        assert await find(db_session, *project, question, [1.0] + [0.0] * 1023)


def test_keywords_are_split_like_code() -> None:
    assert keywords("How does getUserName call get_user_name in os.path?") == [
        "user",
        "name",
        "call",
        "os",
        "path",
    ]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Explain this codebase", True),
        ("Describe its architecture", True),
        ("Give me an overview of the architecture", True),
        ("What are the main components?", True),
        ("How does the application work?", True),
        ("What does this project do, and where does it start?", True),
        # About one part, or about nothing in particular.
        ("Explain the architecture of the job queue", False),
        ("What does main do?", False),
        ("How does it work?", False),
        ("How does the application check passwords?", False),
        ("What is the weather?", False),
    ],
)
async def test_questions_about_the_whole_repository_are_recognised(
    question: str, expected: bool
) -> None:
    assert is_overview_question(question) is expected
