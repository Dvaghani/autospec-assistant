# Findings

- Dense only: hit@5 38%, MRR 0.38 (8 questions). Misses every requirement ID.
- BM25: 75% / 0.42. Hybrid (RRF): 100% / 0.62. Hybrid + rerank: 100% / 0.85.
- Rerank costs ~5.6 s per question on CPU.
- Qwen 2.5 7B cited requirement IDs ([SWS_NvM_00279]) instead of source numbers;
  prompt changes did not fix it. JSON schema output did.
- Known failure: "one copy of a redundant block read successfully" -> right chunk
  ranked 1st, but the model answered from an unrelated source (faithful but wrong).
