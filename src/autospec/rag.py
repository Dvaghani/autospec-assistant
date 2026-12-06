from autospec.generate import generate
from autospec.retrieve import search


def ask(question: str, k: int = 5, mode: str = "decomp_rerank") -> dict:
    chunks = search(question, k=k, mode=mode)
    result = generate(question, chunks)
    citations = [
        {"n": n, "doc": chunks[n - 1]["doc"], "page": chunks[n - 1]["page"]}
        for n in result["sources"]
    ]
    return {
        "answer": result["answer"],
        "covered": result["covered"],
        "citations": citations,
        "chunks": chunks,
    }

if __name__ == "__main__":
    import sys
    out = ask(" ".join(sys.argv[1:]))
    print(out["answer"])
    for c in out["citations"]:
        print(f"  - {c['doc']}, p. {c['page']}")