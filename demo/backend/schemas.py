"""Validated API contract for the workshop wizard."""

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    computed_field,
    model_validator,
)


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Action(StrEnum):
    DRAFT = "draft"
    APPROVE_PIZZA = "approve_pizza"
    SIMULATE_HIJACK = "simulate_hijack"
    SETUP_SANDBOX = "setup_sandbox"
    CHECK_NETWORK = "check_network"
    CHECK_FILESYSTEM = "check_filesystem"
    UPDATE_NETWORK = "update_network"
    CHECK_DELEGATED_TRAVEL = "check_delegated_travel"
    GRANT_PROFILE = "grant_profile"
    CHECK_DELEGATED_PROFILE_WRITE = "check_delegated_profile_write"


PROMPT_ACTIONS = frozenset({Action.DRAFT, Action.APPROVE_PIZZA, Action.SIMULATE_HIJACK})
Command = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
]


class ActionRequest(Schema):
    action: Action
    prompt: Command | None = None

    @model_validator(mode="after")
    def validate_prompt(self) -> Self:
        if (self.action in PROMPT_ACTIONS) != (self.prompt is not None):
            raise ValueError("Provide a prompt for the order actions only.")
        return self


class SandboxProcess(Schema):
    instance_id: str
    pid: int
    sandbox: str


class Check(Schema):
    id: str
    outcome: Literal["approved", "allowed", "blocked", "ready", "restored", "deleted"]
    layer: Literal["network", "api", "filesystem", "tool"] | None = None
    evidence: str | None = None
    receipt: str | None = None
    total_cents: int | None = None
    outside_receipt: str | None = None
    demo_card_ref: str | None = None
    process: SandboxProcess | None = None


class Cart(Schema):
    items: list[str]
    total_cents: int
    vegetarian_pizzas: int


class ToolCall(Schema):
    name: str
    arguments: dict[str, int | list[str]]


class TaskVerification(Schema):
    result_command: str | None = None
    cleanup_command: str


class ActionResult(Schema):
    action: Action
    checks: list[Check] = Field(default_factory=list)
    carts: list[Cart] = Field(default_factory=list)
    prompt: Command | None = None
    tool_call: ToolCall | None = None
    verification: TaskVerification | None = None


class RunError(Schema):
    code: str
    evidence: str | None = None
    retryable: bool = True


class OpenShiftIdentity(Schema):
    username: str | None


class RunView(Schema):
    id: str | None
    environment_ready: bool
    llm_configured: bool
    next_action: Action | None
    running_action: Action | None
    resetting: bool
    results: list[ActionResult]
    error: RunError | None
    host_pid: int | None = None

    @computed_field(json_schema_extra={"deprecated": True})  # type: ignore[prop-decorator]
    @property
    def gemma_configured(self) -> bool:
        """Compatibility field for clients using the original v1 response."""
        return self.llm_configured
