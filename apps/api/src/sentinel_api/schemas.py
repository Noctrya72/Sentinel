from datetime import datetime
from pydantic import BaseModel, Field, HttpUrl


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    path: str = Field(min_length=1, max_length=2048)
    repository_url: HttpUrl | None = None


class ProjectRead(BaseModel):
    id: str
    name: str
    path: str
    repository_url: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
