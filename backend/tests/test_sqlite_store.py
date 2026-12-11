from __future__ import annotations

import threading
from pathlib import Path

import pytest

from code_rag.domain.models import Chunk, FileChunks, RawChunk
from code_rag.storage.sqlite_store import SqliteChunkRepository, SqliteDatabase


def make_chunks(path: str, *texts: str) -> list[Chunk]:
    raws = tuple(RawChunk("function", f"f{i}", i + 1, i + 1, text) for i, text in enumerate(texts))
    return Chunk.from_file(FileChunks(path, "python", raws))


@pytest.fixture
def database(tmp_path: Path) -> SqliteDatabase:
    db = SqliteDatabase(tmp_path / "index.sqlite3")
    yield db
    db.close()


def test_rollback_discards_writes(database: SqliteDatabase) -> None:
    repository = SqliteChunkRepository(database)
    with pytest.raises(RuntimeError), database.transaction():
        repository.upsert(make_chunks("a.py", "x"))
        raise RuntimeError("boom")
    assert repository.count() == 0


def test_writer_sees_its_own_uncommitted_rows(database: SqliteDatabase) -> None:
    repository = SqliteChunkRepository(database)
    with database.transaction():
        repository.upsert(make_chunks("a.py", "x", "y"))
        assert len(repository.ids_for_path("a.py")) == 2


def test_readers_are_not_blocked_by_a_running_transaction(database: SqliteDatabase) -> None:
    repository = SqliteChunkRepository(database)
    repository.upsert(make_chunks("a.py", "committed"))
    inside = threading.Event()
    release = threading.Event()

    def long_indexing_run() -> None:
        with database.transaction():
            repository.upsert(make_chunks("b.py", "pending"))
            inside.set()
            release.wait(10)

    writer = threading.Thread(target=long_indexing_run)
    writer.start()
    try:
        assert inside.wait(10)
        result: list[int] = []
        reader = threading.Thread(target=lambda: result.append(repository.count()))
        reader.start()
        reader.join(5)
        assert not reader.is_alive(), "a read waited for the indexing transaction"
        assert result == [1]  # only committed data is visible to other threads
    finally:
        release.set()
        writer.join()
    assert repository.count() == 2


def test_chunk_ids_change_when_the_embedded_header_changes() -> None:
    raw = RawChunk("function", "Foo.run", 1, 2, "def run(self):\n    pass")
    renamed = RawChunk("function", "Bar.run", 1, 2, raw.text)
    moved = RawChunk("function", "Foo.run", 10, 11, raw.text)
    [a] = Chunk.from_file(FileChunks("m.py", "python", (raw,)))
    [b] = Chunk.from_file(FileChunks("m.py", "python", (renamed,)))
    [c] = Chunk.from_file(FileChunks("m.py", "python", (moved,)))
    assert a.id != b.id
    assert a.id == c.id
