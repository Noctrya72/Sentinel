from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    title: str
    message: str
    file: str | None = None
    line: int | None = None
    evidence: str | None = None
    recommendation: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)
