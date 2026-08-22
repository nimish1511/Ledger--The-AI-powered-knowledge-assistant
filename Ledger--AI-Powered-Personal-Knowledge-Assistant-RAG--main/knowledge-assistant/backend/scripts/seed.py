"""
Seed script for local development.

Creates a demo user and a handful of sample text documents (chunked and
embedded through the real ingestion pipeline) so you can try /chat
immediately after `docker-compose up` without connecting a real Gmail/Drive/
Notion account first.

Usage (from backend/, with the venv or docker container's Python):
    python -m scripts.seed
"""
import asyncio

from app.core.database import session_scope
from app.core.security import hash_password
from app.repositories.content_repository import ChunkRepository, DocumentRepository
from app.repositories.user_repository import UserRepository
from app.services.ingestion_service import IngestionService

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "demopassword123"

SAMPLE_DOCUMENTS = [
    {
        "title": "Project Atlas — kickoff notes.md",
        "text": (
            "Project Atlas kicked off on March 3rd with the full engineering team. "
            "The goal is to migrate our monolithic billing service into three "
            "independent services: invoicing, payments, and subscriptions.\n\n"
            "Key decisions from the meeting:\n"
            "- We will use PostgreSQL with logical replication during the migration "
            "to avoid downtime.\n"
            "- The payments service will be the first to be extracted, targeted for "
            "end of Q2.\n"
            "- Sarah is the tech lead for the invoicing service; Marcus is leading "
            "payments.\n\n"
            "Risks discussed: the subscriptions service has the most complex state "
            "machine and will likely take longest. We agreed to prototype it in "
            "parallel rather than sequentially after payments."
        ),
    },
    {
        "title": "1-on-1 notes — Marcus, April 2026.txt",
        "text": (
            "Marcus mentioned he's concerned about the payments service timeline. "
            "The Stripe webhook reconciliation logic is more complex than "
            "originally scoped because of partial refund edge cases. He's "
            "requesting one more engineer for three weeks.\n\n"
            "Also discussed: Marcus wants to move to a staff engineer track next "
            "cycle. Agreed to put together a promotion packet focused on the "
            "Atlas migration as the flagship project."
        ),
    },
    {
        "title": "Reading notes — Designing Data-Intensive Applications.md",
        "text": (
            "Chapter 5 covers replication. Key idea: leader-based replication is "
            "simple to reason about but creates a single point of write "
            "availability. Multi-leader replication solves availability at the "
            "cost of conflict resolution complexity — relevant to how we're "
            "thinking about the Atlas payments service, which needs to stay "
            "writable during a regional failover.\n\n"
            "Chapter 7 on transactions: read committed isolation prevents dirty "
            "reads but not non-repeatable reads. Snapshot isolation (what "
            "Postgres calls REPEATABLE READ) prevents both but can still allow "
            "write skew — worth checking whether our subscription state machine "
            "is vulnerable to this."
        ),
    },
]


async def seed():
    async with session_scope() as db:
        user_repo = UserRepository(db)
        document_repo = DocumentRepository(db)
        chunk_repo = ChunkRepository(db)
        ingestion_service = IngestionService(document_repo, chunk_repo)

        existing = await user_repo.get_by_email(DEMO_EMAIL)
        if existing:
            user = existing
            print(f"Demo user already exists: {DEMO_EMAIL}")
        else:
            user = await user_repo.create(
                email=DEMO_EMAIL, hashed_password=hash_password(DEMO_PASSWORD), full_name="Demo User"
            )
            print(f"Created demo user: {DEMO_EMAIL} / {DEMO_PASSWORD}")

        for doc in SAMPLE_DOCUMENTS:
            _, was_new = await ingestion_service.ingest_document(
                user_id=user.id,
                source_id=None,
                external_id=f"seed-{doc['title']}",
                title=doc["title"],
                raw_text=doc["text"],
                mime_type="text/markdown" if doc["title"].endswith(".md") else "text/plain",
            )
            print(f"  {'Indexed' if was_new else 'Already present'}: {doc['title']}")

    print("\nSeed complete. Log in with:")
    print(f"  email:    {DEMO_EMAIL}")
    print(f"  password: {DEMO_PASSWORD}")


if __name__ == "__main__":
    asyncio.run(seed())
