import uuid

from pydantic import BaseModel, EmailStr, Field

from ph.core.models import WorkspaceRole


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_]+$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    workspace_name: str = Field(min_length=2, max_length=120)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"

class UserOut(BaseModel):
    id: uuid.UUID
    username: str
    email: EmailStr

class WorkspaceOut(BaseModel):
    id: uuid.UUID
    name: str

class MembershipOut(BaseModel):
    workspace: WorkspaceOut
    role: WorkspaceRole
