from pydantic import BaseModel


class Passage(BaseModel):
    doc: str
    page: int
    text: str


class Citation(BaseModel):
    doc: str
    page: int


class Answer(BaseModel):
    covered: bool
    answer: str
    citations: list[Citation]

class LogSummary(BaseModel):
    file: str
    total_steps: int
    passed: int
    failed: int
    failed_tests: list[str]
    failed_signals: dict[str, int]
    first_failures: list[dict[str, str]]
