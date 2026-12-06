from functools import lru_cache

from autospec.generate import ask_json

DECOMPOSE = """Split a question about AUTOSAR specifications into search queries.
- If it asks about one thing, return exactly one query: the question itself.
- If it combines several things (for example two modules, or a cause in one module and
  its effect in another), return one short query per part, at most 3.
- Keep module and API names exactly as written.

Examples:
"What does Fee_Write return when the module is busy?"
-> ["What does Fee_Write return when the module is busy?"]
"Which status does Ea_GetStatus report during internal operations, and how does NvM_WriteAll react when a job fails?"
-> ["Ea_GetStatus status during internal operations", "NvM_WriteAll behaviour when a job fails"]

Return JSON with: queries."""

SCHEMA = {
    "type": "object",
    "properties": {"queries": {"type": "array", "items": {"type": "string"}}},
    "required": ["queries"],
}


@lru_cache(maxsize=256)
def decompose(question: str) -> tuple[str, ...]:
    queries = [q.strip() for q in ask_json(DECOMPOSE, question, SCHEMA, max_tokens=300)["queries"]]
    queries = [q for q in queries if q][:3]
    return tuple(queries) or (question,)
