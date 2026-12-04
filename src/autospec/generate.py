from openai import OpenAI

from autospec.config import settings

SYSTEM = """You answer questions about AUTOSAR specifications.
Use ONLY the numbered sources. Cite every claim like [1] or [2][3].
If the sources do not contain the answer, reply exactly:
"The provided specs don't cover this."
Never guess."""

# Ollama speaks the OpenAI API, so this works with your local Qwen
client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key)


def format_sources(chunks: list[dict]) -> str:
    return "\n\n".join(
        f"[{i}] ({c['doc']}, p. {c['page']})\n{c['text']}"
        for i, c in enumerate(chunks, start=1)
    )


def generate(question: str, chunks: list[dict]) -> str:
    resp = client.chat.completions.create(
        model=settings.llm_model,
        temperature=0,
        max_tokens=800,
        messages=[
            {"role": "system", "content": SYSTEM},
            {
                "role": "user",
                "content": f"Sources:\n{format_sources(chunks)}\n\nQuestion: {question}",
            },
        ],
    )
    return (resp.choices[0].message.content or "").strip()