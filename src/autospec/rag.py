import re

from autospec.generate import generate
from autospec.retrieve import dense_search


def cited_numbers(answer: str) -> list[int]:
    numbers = set()
    for group in re.findall(r"\[([\d,\s]+)\]", answer):
        numbers.update(int(n) for n in re.findall(r"\d+", group))
    return sorted(numbers)


def ask(question: str, k: int = 5) -> dict:
    chunks = dense_search(question, k=k)
    answer = generate(question, chunks)
    citations = [
        {"n": n, "doc": chunks[n - 1]["doc"], "page": chunks[n - 1]["page"]}
        for n in cited_numbers(answer)
        if 1 <= n <= len(chunks)
    ]
    return {"answer": answer, "citations": citations, "chunks": chunks}