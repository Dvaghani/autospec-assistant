import json

from openai import OpenAI

from autospec.config import settings

REFUSAL = "The provided specs don't cover this."

SYSTEM = """You answer questions about AUTOSAR specifications using ONLY the numbered sources.
Return JSON with:
- covered: true if any source answers the question, even partly; otherwise false.
- answer: the answer, using only the sources. Empty string if not covered.
- sources: the numbers of the sources you used, like [1, 3]. Empty list if not covered."""

SCHEMA = {
    "type": "object",
    "properties": {
        "covered": {"type": "boolean"},
        "answer": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["covered", "answer", "sources"],
}

# Ollama speaks the OpenAI API, so this works with your local Qwen
client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key)


def format_sources(chunks: list[dict]) -> str:
    return "\n\n".join(
        f"[{i}] ({c['doc']}, p. {c['page']})\n{c['text']}"
        for i, c in enumerate(chunks, start=1)
    )


def generate(question: str, chunks: list[dict]) -> dict:
    resp = client.chat.completions.create(
        model=settings.llm_model,
        temperature=0,
        max_tokens=800,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Sources:\n{format_sources(chunks)}\n\nQuestion: {question}"},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": SCHEMA},
        },
    )
    data = json.loads(resp.choices[0].message.content or "")

    if not data["covered"]:
        return {"covered": False, "answer": REFUSAL, "sources": []}

    valid = sorted({n for n in data["sources"] if 1 <= n <= len(chunks)})
    return {"covered": True, "answer": data["answer"].strip(), "sources": valid}

def ask_json(system: str, user: str, schema: dict, max_tokens: int = 800) -> dict:
    resp = client.chat.completions.create(
        model=settings.llm_model,
        temperature=0,
        max_tokens=max_tokens,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_schema", "json_schema": {"name": "out", "schema": schema}},
    )
    return json.loads(resp.choices[0].message.content or "")