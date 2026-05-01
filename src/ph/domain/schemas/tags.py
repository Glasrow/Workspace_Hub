import uuid

from pydantic import BaseModel, Field


class TagCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)

class TagOut(BaseModel):
    id: uuid.UUID
    name: str
