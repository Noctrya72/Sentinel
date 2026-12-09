from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator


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


class MonitoredFilesUpdate(BaseModel):
    files: list[str] = Field(max_length=1000)


class MonitoredURLRead(BaseModel):
    id: str
    file_path: str
    url: str
    line_number: int
    discovered_at: datetime

    model_config = {"from_attributes": True}


class URLMonitoringSettingsUpdate(BaseModel):
    enabled: bool = False
    check_time_1: str = Field(default="08:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    check_time_2: str = Field(default="20:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    timezone: str = Field(default="Europe/Paris", min_length=1, max_length=80)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Fuseau horaire inconnu.") from exc
        return value

    @model_validator(mode="after")
    def validate_distinct_times(self):
        if self.check_time_1 == self.check_time_2:
            raise ValueError("Les deux horaires de contrôle doivent être différents.")
        return self
