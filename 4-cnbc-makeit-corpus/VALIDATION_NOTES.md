# V2 Advanced 2.3.0 validation

- Existing V2 SQLite schema and ingestion pipeline: unchanged.
- Existing raw frequency, document, category, and context reports: retained.
- Advanced reports: include vocabulary/expression type classifications and real corpus example contexts.
- Automated tests: 27 passed.
- Export smoke test: fresh database generated all 9 CSV reports successfully.
- Supplied `phrase_frequency.csv`: all 339,515 rows inspected; 33 candidates passed the conservative phrase filter using the 111-document corpus summary represented by the supplied data.
- Preview: `validation/advanced_phrase_candidates_preview.csv`.
- The complete local SQLite corpus and original SRT/DOCX files were not present in this build workspace, so full 197-article report generation must be run against the user's original local source directories.

Scores are transparent corpus-learning priorities, not official CEFR/IELTS certifications or claims about learner knowledge.
