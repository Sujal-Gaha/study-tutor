from conftest import FixedClock, make_learner

from study_tutor.db.database import Database
from study_tutor.db.documents import DocumentRepo
from study_tutor.db.learners import LearnerRepo


async def test_documents_are_scoped_to_their_learner(db: Database, clock: FixedClock) -> None:
    ada = await make_learner(db, clock, "ada")
    bob = await make_learner(db, clock, "bob")
    repo = DocumentRepo(db, clock)

    first = await repo.create(ada.id, "D1", "notes.md", 120, 1)
    clock.advance(minutes=1)
    second = await repo.create(ada.id, "D2", "book.pdf", 9000, 7)

    assert await repo.list(ada.id) == [second, first]
    assert await repo.count(ada.id) == 2
    assert await repo.get(bob.id, "D1") is None
    await repo.delete(bob.id, "D1")
    assert await repo.get(ada.id, "D1") == first

    await repo.delete(ada.id, "D1")
    assert await repo.list(ada.id) == [second]


async def test_documents_are_deleted_with_the_learner(db: Database, clock: FixedClock) -> None:
    ada = await make_learner(db, clock)
    await DocumentRepo(db, clock).create(ada.id, "D1", "notes.md", 120, 1)

    await LearnerRepo(db, clock).delete(ada.id)

    assert await DocumentRepo(db, clock).count(ada.id) == 0
