import pytest

from glean_grocery_list_exchange_and_availability_network.errors import (
    ConflictError, NotFoundError, ValidationError,
)
from glean_grocery_list_exchange_and_availability_network.repository import SQLiteRepository


def test_repository_persists_entities_across_instances(tmp_path):
    path = str(tmp_path / "glean.sqlite3")
    first = SQLiteRepository(path)
    record = first.create_entity("store", "owner-1", {"name": "Corner Shop"})
    assert first.schema_version == 1

    second = SQLiteRepository(path)
    loaded = second.get_entity("store", record["id"], owner_id="owner-1")
    assert loaded["data"]["name"] == "Corner Shop"
    assert second.schema_version == 1
    second.close()
    first.close()


def test_repository_enforces_ownership_and_optimistic_locking():
    repository = SQLiteRepository()
    record = repository.create_entity("grocery_list", "alice", {"title": "Weekly"})
    with pytest.raises(NotFoundError):
        repository.get_entity("grocery_list", record["id"], owner_id="bob")
    repository.update_entity("grocery_list", record["id"], "alice", {"title": "Updated"},
                             expected_version=1)
    with pytest.raises(ConflictError):
        repository.update_entity("grocery_list", record["id"], "alice", {"title": "Stale"},
                                 expected_version=1)


def test_repository_rejects_non_json_values():
    repository = SQLiteRepository()
    with pytest.raises(ValidationError):
        repository.create_entity("record", "owner", {"invalid": object()})
