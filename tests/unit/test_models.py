import re

import pytest

from domain.exceptions import InvalidIdError, InvalidQueryError, ValidationError
from domain.models import (
    TITLE_MAX_LENGTH,
    Task,
    TaskStatus,
    new_task_id,
    parse_status,
    utc_now_iso,
    validate_completed,
    validate_task_id,
    validate_title,
)


class TestValidateTitle:
    def test_strips_surrounding_whitespace(self):
        assert validate_title("  Revisar arquitectura  ") == "Revisar arquitectura"

    def test_accepts_exact_max_length(self):
        assert len(validate_title("a" * TITLE_MAX_LENGTH)) == TITLE_MAX_LENGTH

    def test_length_is_measured_after_strip(self):
        assert validate_title("  " + "a" * TITLE_MAX_LENGTH + "  ") == "a" * TITLE_MAX_LENGTH

    def test_counts_unicode_code_points(self):
        assert validate_title("ñ" * TITLE_MAX_LENGTH) == "ñ" * TITLE_MAX_LENGTH

    @pytest.mark.parametrize("value", ["", "   ", "\n\t"])
    def test_rejects_empty(self, value):
        with pytest.raises(ValidationError) as exc:
            validate_title(value)
        assert exc.value.details == {"field": "title", "reason": "empty"}

    def test_rejects_too_long(self):
        with pytest.raises(ValidationError) as exc:
            validate_title("a" * (TITLE_MAX_LENGTH + 1))
        assert exc.value.details["reason"] == "too_long"
        assert exc.value.code == "VALIDATION_ERROR"

    @pytest.mark.parametrize("value", [None, 123, True, ["x"], {"t": 1}])
    def test_rejects_non_string(self, value):
        with pytest.raises(ValidationError) as exc:
            validate_title(value)
        assert exc.value.details["reason"] == "type"


class TestValidateCompleted:
    @pytest.mark.parametrize("value", [True, False])
    def test_accepts_booleans(self, value):
        assert validate_completed(value) is value

    @pytest.mark.parametrize("value", [0, 1, "true", "false", None, []])
    def test_rejects_non_booleans(self, value):
        with pytest.raises(ValidationError):
            validate_completed(value)


class TestValidateTaskId:
    def test_returns_canonical_lowercase(self):
        raw = "550E8400-E29B-41D4-A716-446655440000"
        assert validate_task_id(raw) == raw.lower()

    @pytest.mark.parametrize("value", ["abc", "", "123", "550e8400-e29b-41d4-a716", None])
    def test_rejects_invalid(self, value):
        with pytest.raises(InvalidIdError) as exc:
            validate_task_id(value)
        assert exc.value.code == "INVALID_ID"


class TestParseStatus:
    @pytest.mark.parametrize("value", [None, "", "  "])
    def test_defaults_to_all(self, value):
        assert parse_status(value) is TaskStatus.ALL

    @pytest.mark.parametrize(
        ("value", "expected"),
        [("pending", TaskStatus.PENDING), (" COMPLETED ", TaskStatus.COMPLETED)],
    )
    def test_parses_case_insensitive(self, value, expected):
        assert parse_status(value) is expected

    def test_rejects_unknown(self):
        with pytest.raises(InvalidQueryError) as exc:
            parse_status("done")
        assert exc.value.details["allowed"] == ["all", "pending", "completed"]


class TestTask:
    def test_round_trip_camel_case(self):
        data = {
            "id": "550e8400-e29b-41d4-a716-446655440000",
            "title": "Tarea",
            "completed": False,
            "createdAt": "2026-12-08T17:00:00.000Z",
            "updatedAt": "2026-12-08T17:00:00.000Z",
        }
        assert Task.from_dict(data).to_dict() == data


def test_utc_now_iso_has_millisecond_precision_and_z_suffix():
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", utc_now_iso())


def test_new_task_id_is_uuid4():
    assert validate_task_id(new_task_id())
