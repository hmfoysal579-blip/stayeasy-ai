"""Phase 7.2 — Validator tests."""
import pytest
from pydantic import BaseModel, Field
from backend.app.tools.exceptions import ToolArgumentError
from backend.app.tools.types import ToolCategory, ToolDefinition
from backend.app.tools.validator import validate_arguments


class _Args(BaseModel):
    model_config = {"extra": "forbid"}
    limit: int = Field(default=20, ge=1, le=50)


def _d(args_model=_Args):
    return ToolDefinition(name="x_y", description="d",
                          category=ToolCategory.READ, args_model=args_model)


class TestValid:
    def test_defaults(self):
        assert validate_arguments(_d(), {}).limit == 20

    def test_explicit(self):
        assert validate_arguments(_d(), {"limit": 5}).limit == 5


class TestInvalid:
    def test_wrong_type(self):
        with pytest.raises(ToolArgumentError):
            validate_arguments(_d(), {"limit": "five"})

    def test_unknown_field(self):
        with pytest.raises(ToolArgumentError):
            validate_arguments(_d(), {"hotel_id": 2})

    def test_out_of_range(self):
        with pytest.raises(ToolArgumentError):
            validate_arguments(_d(), {"limit": 1000})

    def test_no_model_with_args(self):
        d = ToolDefinition(name="x_y", description="d",
                           category=ToolCategory.READ)
        with pytest.raises(ToolArgumentError):
            validate_arguments(d, {"any": 1})

    def test_no_model_no_args(self):
        d = ToolDefinition(name="x_y", description="d",
                           category=ToolCategory.READ)
        assert validate_arguments(d, {}) is not None
