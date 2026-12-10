"""Building blocks shared by every contract: versioning, teams, times and pitch points."""

from enum import StrEnum
from typing import Annotated, Any, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator


class ContractError(ValueError):
    """A file does not match its contract (wrong version, missing column, ...)."""


def check_version(found: object, supported: str, schema: str) -> str:
    """Accept `found` if a reader that knows `supported` can read it.

    Same major, and minor no newer than ours. Patch is ignored. See docs/adr/0001.
    """
    if not isinstance(found, str):
        raise ContractError(f"{schema} schema_version must be a string like {supported!r}")
    try:
        major, minor, _patch = (int(p) for p in found.split("."))
    except ValueError:
        raise ContractError(f"{schema} schema_version {found!r} is not MAJOR.MINOR.PATCH") from None
    our_major, our_minor, _ = (int(p) for p in supported.split("."))
    if major != our_major:
        raise ContractError(
            f"{schema} major version {major} is not supported: this reader knows {supported}"
        )
    if minor > our_minor:
        raise ContractError(
            f"{schema} version {found} is newer than this reader ({supported}): "
            "upgrade the contracts package"
        )
    return found


def version_check(supported: str, schema: str) -> BeforeValidator:
    """Validator for a `schema_version` field; runs first, so errors read clearly."""
    return BeforeValidator(lambda v: check_version(v, supported, schema))


def version_constraint(supported: str, schema: str) -> Any:
    """Field info for a `schema_version` field: the pattern shows up in JSON Schema."""
    major = supported.split(".")[0]
    return Field(
        pattern=rf"^{major}\.[0-9]+\.[0-9]+$",
        description=f"Semantic version of the {schema} contract this file follows.",
        examples=[supported],
    )


class Strict(BaseModel):
    """Base model: unknown fields are an error, so typos never pass silently; NaN and
    infinity are rejected in every float."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, use_enum_values=True, allow_inf_nan=False
    )


class Team(StrEnum):
    """`A` and `B` are the two sides; `none` for referee/ball; `unknown` when unsure."""

    A = "A"
    B = "B"
    NONE = "none"
    UNKNOWN = "unknown"


class Provenance(StrEnum):
    """Where data came from: the pipeline's guess, or a dataset's labels."""

    PREDICTED = "predicted"
    GROUND_TRUTH = "ground_truth"


Confidence = Annotated[float, Field(ge=0.0, le=1.0)]
Seconds = Annotated[float, Field(ge=0.0, description="Seconds from the start of the video.")]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$", description="Lowercase hex SHA-256.")]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_.-]*$", max_length=120)]


class TimeRange(Strict):
    """A stretch of video, in seconds from its start."""

    start_s: Seconds
    end_s: Seconds

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.end_s < self.start_s:
            raise ValueError("end_s must not be before start_s")
        return self


class PitchPoint(Strict):
    """A point on the pitch in metres (coordinate system: docs/adr/0002)."""

    x_m: float
    y_m: float


class PlayerRef(Strict):
    """A player, by tracker id and/or stitched identity id. At least one is required."""

    track_id: int | None = None
    identity_id: int | None = None

    @model_validator(mode="after")
    def _has_id(self) -> Self:
        if self.track_id is None and self.identity_id is None:
            raise ValueError("a player reference needs track_id or identity_id")
        return self
