from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    seq: int = Field(ge=1)
    at: AwareDatetime
    speaker: Literal["agent", "caller", "system"]
    type: Literal[
        "turn", "identity_verified", "callback_requested", "intro", "recording_notice",
        "waiver_authorized", "human_transfer", "action_executed", "ended",
    ]
    text: str = Field(default="", max_length=4000)
    confidence: float = Field(default=1, ge=0, le=1)
    reference: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def check_source(self) -> Self:
        if self.type == "turn":
            if self.speaker == "system" or not self.text.strip():
                raise ValueError("A turn requires agent or caller speech")
        elif self.speaker != "system":
            raise ValueError("Control events require a trusted system source")
        if self.type in {"action_executed", "waiver_authorized", "callback_requested"} and not self.reference:
            raise ValueError("Control event requires a reference")
        return self


class Call(BaseModel):
    model_config = ConfigDict(extra="forbid")
    call_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")
    borrower_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")
    started_at: AwareDatetime
    events: list[Event] = Field(max_length=1000)


class LiveRequest(BaseModel):
    call: Call
    draft: Event
