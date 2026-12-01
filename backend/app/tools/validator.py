"""Phase 7.2 — Validate tool arguments against the tool args_model."""
from pydantic import BaseModel, ValidationError

from backend.app.tools.exceptions import ToolArgumentError
from backend.app.tools.types import ToolDefinition


class _EmptyArgs(BaseModel):
    model_config = {"extra": "forbid"}


def validate_arguments(definition: ToolDefinition, raw_arguments: dict) -> BaseModel:
    """Validate raw args. Raises ToolArgumentError on any failure."""
    model_cls = definition.args_model
    if model_cls is None:
        if raw_arguments:
            raise ToolArgumentError(
                f"Tool {definition.name!r} accepts no arguments"
            )
        return _EmptyArgs()
    if not (isinstance(model_cls, type) and issubclass(model_cls, BaseModel)):
        raise ToolArgumentError(
            f"Tool {definition.name!r} has invalid args_model"
        )
    try:
        return model_cls.model_validate(raw_arguments)
    except ValidationError as exc:
        fields = sorted({str(e["loc"][0]) if e["loc"] else "?" for e in exc.errors()})
        raise ToolArgumentError(
            f"Invalid arguments for {definition.name!r}: {fields}"
        ) from None
