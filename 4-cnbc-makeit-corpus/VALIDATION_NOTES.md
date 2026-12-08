# V2 Advanced algorithm validation

- Package version: 2.1.0
- Existing V2 database schema: unchanged
- Existing ingestion and raw frequency reports: retained
- New reports: `advanced_word_candidates.csv`, `advanced_phrase_candidates.csv`
- Unit tests: 15 passed in the build environment
- Export smoke test: initialized an empty V2 SQLite database and verified all 9 CSV reports are emitted
- Corpus-data check: ran the phrase scoring function against the supplied `phrase_frequency.csv` (339,515 source rows; 197 corpus documents from the corpus summary). The preview in `validation/advanced_phrase_candidates_preview.csv` contains only candidate rows passing the Advanced-oriented heuristic threshold.

Important limitation: the supplied files include phrase-frequency statistics and corpus summary, but not the full SQLite database or complete `word_frequency.csv` / context dataset. Therefore the final Advanced word and phrase reports were not generated from all 197 documents in this build session. The included phrase preview validates the phrase-ranking behavior against the real frequency CSV; a full local run against the user's database is still required to validate complete outputs and inspect phrase contexts.

Scores are transparent ranking heuristics, not formal CEFR labels and not a claim that an item is unknown to the learner. The learner should review the context and mark known/unknown status separately.
