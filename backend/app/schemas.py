from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserSummary(BaseModel):
    id: str
    email: EmailStr
    display_name: str
    role: Literal["admin", "broadcaster"]

    model_config = ConfigDict(from_attributes=True)


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserSummary


class AssignmentRequest(BaseModel):
    broadcaster_id: str


class BroadcasterStatus(BaseModel):
    id: str
    display_name: str
    email: EmailStr
    status: Literal["offline", "broadcasting"]
    broadcast_session_id: str | None = None


class LiveKitSessionResponse(BaseModel):
    room_name: str
    livekit_url: str
    token: str
    expires_in: int


class BroadcastStartResponse(LiveKitSessionResponse):
    session_id: str
    authorized_listener_identities: list[str]


class SessionRow(BaseModel):
    id: str
    user_id: str
    user_name: str
    state: str
    started_at: datetime
    ended_at: datetime | None


class SessionHistoryResponse(BaseModel):
    broadcasts: list[SessionRow]
    listening: list[SessionRow]


class HealthResponse(BaseModel):
    status: Literal["ok"]
