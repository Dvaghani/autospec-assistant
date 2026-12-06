# Findings

- Dense only: hit@5 38%, MRR 0.38 (8 questions). Misses every requirement ID.
- BM25: 75% / 0.42. Hybrid (RRF): 100% / 0.62. Hybrid + rerank: 100% / 0.85.
- Rerank costs ~5.6 s per question on CPU.
- Qwen 2.5 7B cited requirement IDs ([SWS_NvM_00279]) instead of source numbers;
  prompt changes did not fix it. JSON schema output did.
- Known failure: "one copy of a redundant block read successfully" -> right chunk
  ranked 1st, but the model answered from an unrelated source (faithful but wrong).
- Log facts are formatted in code (exact). Spec part: 4 correct claims, 1 unsupported
  (write protection tied to redundant blocks; spec says NvMWriteBlockOnce), 1 missing
  (NVM_REQ_NOT_OK). Same retrieval, Claude via MCP got this right: model limit, not retrieval.
- Later: route node should also extract the spec part of the question as the search query.

## 4 specs, 40-question golden set (dev split: 25 answerable)
- hit@5 / MRR: dense 52%/0.40, bm25 88%/0.67, hybrid 84%/0.64, hybrid_rerank 100%/0.91.
- Hybrid without rerank is worse than BM25 alone: dense adds distractors that RRF lets in.
- Multihop: hit@5 counts one ref. "All refs in top 5": hybrid 1/5, hybrid_rerank 3/5.
  Single-query retrieval misses one side of cross-document questions. Candidate fix:
  query decomposition (one search per sub-question).

## Answer evals, 4 specs (2026-12-06, hybrid_rerank, qwen2.5:7b)
- Dev: correct 24/25, refusal 5/5. Test (first and only clean run): correct 5/8, refusal 2/2.
- The run accidentally included the test split (split filter missing in run_evals.py);
  no tuning happened before it, so it stands as the clean test result. Fixed afterwards.
- Failures: q01 neighbouring requirement (model); q17 judge error (answer implies the
  fact); q29, q32 multihop retrieval found only one side or none.
- Dev 96% is likely optimistic: questions were written after reading the specs.
- q31, q35: correct but unfaithful = attribution errors. Claims are true but the cited
  pages don't contain them (NvM_GetErrorStatus is on Dem p27, cited p231; write-once rule
  is NvM p47, cited p68/p72). The faithfulness judge caught both correctly.
- Answer evals, dev: hybrid_rerank 24/25 vs decomp_rerank 24/25 correct (after label fix),
  faithful 24/25 vs 25/25. Retrieval gain (all-refs 3/5 -> 5/5) did not raise correctness:
  q33 got all evidence but the 7B model answered only the first part.
- Label fix: q31 expected answer was wrong (written from the p27 definitions table);
  SWS_Dem_00164 (p231) says NvM_WriteBlock + NvM_ReadBlock. Fixed with this evidence;
  dev question, test split untouched.

## Query decomposition (dev)
- Qwen splits a question into ≤3 search queries; each runs hybrid_rerank, results merged round-robin.
- v1 searched only the parts: all-refs 4/5 but MRR fell to 0.84 (single-topic questions got rewritten).
- v2 also searches the original question: all-refs 5/5, MRR 0.91, single-topic ranks unchanged.
- Cost: ~45 s vs ~37 s per question. Kept as rag.ask default; MCP search_specs stays hybrid_rerank
  (the client model can decompose by itself).
- q31 label was wrong (Dem p27 names WriteBlock/ReadBlock + GetErrorStatus); fixed, re-graded.
- q33 still fails: both passages retrieved, model answers only the MemIf part.
- Agent fix: for "both" questions the router now extracts spec_question. Before, the spec
  answer got the full question (incl. "which tests failed"), so Qwen said not covered 3x even
  with p72 ranked first, and the log facts were dropped. Now covered on the first try.
- Router eval 8/8 (3 log... 2 log, 3 spec, 3 both incl. "in our tests" without a file, log part second). Small set written after the prompt: sanity check, not proof.