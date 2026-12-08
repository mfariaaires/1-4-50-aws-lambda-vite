import pytest

from application.task_service import TaskService
from domain.exceptions import InvalidIdError, InvalidQueryError, NotFoundError, ValidationError
from tests.conftest import make_clock, make_id_factory

MISSING_ID = "00000000-0000-4000-8000-000000000999"


@pytest.fixture
def service(memory_repository):
    return TaskService(memory_repository, clock=make_clock(), id_factory=make_id_factory())


class TestCreate:
    def test_creates_pending_task_with_timestamps(self, service, memory_repository):
        task = service.create_task({"title": "  Escribir ADR  "})
        assert task.title == "Escribir ADR"
        assert task.completed is False
        assert task.created_at == task.updated_at == "2026-12-08T17:00:00.000Z"
        assert memory_repository.items[task.id] == task

    def test_accepts_completed_flag(self, service):
        assert service.create_task({"title": "Hecha", "completed": True}).completed is True

    def test_ignores_unknown_fields(self, service):
        task = service.create_task({"title": "X", "id": "forged", "createdAt": "1999"})
        assert task.id != "forged"
        assert task.created_at != "1999"

    def test_requires_title(self, service):
        with pytest.raises(ValidationError) as exc:
            service.create_task({"completed": False})
        assert exc.value.details["reason"] == "required"

    def test_rejects_non_boolean_completed(self, service):
        with pytest.raises(ValidationError):
            service.create_task({"title": "X", "completed": "yes"})


class TestList:
    @pytest.fixture
    def seeded(self, service):
        first = service.create_task({"title": "Comprar pan"})
        second = service.create_task({"title": "Revisar Terraform", "completed": True})
        third = service.create_task({"title": "Pan de molde"})
        return first, second, third

    def test_orders_by_created_at_desc(self, service, seeded):
        first, second, third = seeded
        assert service.list_tasks() == [third, second, first]

    def test_ties_on_created_at_are_broken_by_id_desc(self, memory_repository):
        service = TaskService(
            memory_repository,
            clock=lambda: "2026-12-08T17:00:00.000Z",
            id_factory=make_id_factory(),
        )
        a = service.create_task({"title": "a"})
        b = service.create_task({"title": "b"})
        assert service.list_tasks() == [b, a]

    def test_filters_pending(self, service, seeded):
        first, _, third = seeded
        assert service.list_tasks(status="pending") == [third, first]

    def test_filters_completed(self, service, seeded):
        assert service.list_tasks(status="completed") == [seeded[1]]

    def test_search_is_case_insensitive_and_trimmed(self, service, seeded):
        first, _, third = seeded
        assert service.list_tasks(query="  PAN ") == [third, first]

    def test_combines_status_and_search(self, service, seeded):
        assert service.list_tasks(status="completed", query="pan") == []

    def test_blank_search_returns_all(self, service, seeded):
        assert len(service.list_tasks(query="   ")) == 3

    def test_rejects_unknown_status(self, service):
        with pytest.raises(InvalidQueryError):
            service.list_tasks(status="archived")


class TestGet:
    def test_returns_task(self, service):
        task = service.create_task({"title": "X"})
        assert service.get_task(task.id.upper()) == task

    def test_not_found(self, service):
        with pytest.raises(NotFoundError) as exc:
            service.get_task(MISSING_ID)
        assert exc.value.details == {"id": MISSING_ID}

    def test_invalid_id(self, service):
        with pytest.raises(InvalidIdError):
            service.get_task("not-a-uuid")


class TestUpdate:
    def test_updates_title_only(self, service):
        task = service.create_task({"title": "Viejo"})
        updated = service.update_task(task.id, {"title": " Nuevo "})
        assert updated.title == "Nuevo"
        assert updated.completed is False
        assert updated.created_at == task.created_at
        assert updated.updated_at > task.updated_at

    def test_updates_completed_only(self, service):
        task = service.create_task({"title": "X"})
        assert service.update_task(task.id, {"completed": True}).completed is True

    def test_requires_at_least_one_field(self, service):
        task = service.create_task({"title": "X"})
        with pytest.raises(ValidationError) as exc:
            service.update_task(task.id, {"other": 1})
        assert exc.value.details["fields"] == ["title", "completed"]

    def test_validates_fields(self, service):
        task = service.create_task({"title": "X"})
        with pytest.raises(ValidationError):
            service.update_task(task.id, {"title": ""})
        with pytest.raises(ValidationError):
            service.update_task(task.id, {"completed": 1})

    def test_not_found(self, service):
        with pytest.raises(NotFoundError):
            service.update_task(MISSING_ID, {"completed": True})


class TestDelete:
    def test_deletes_and_returns_id(self, service, memory_repository):
        task = service.create_task({"title": "X"})
        assert service.delete_task(task.id) == task.id
        assert memory_repository.items == {}

    def test_not_found(self, service):
        with pytest.raises(NotFoundError):
            service.delete_task(MISSING_ID)
