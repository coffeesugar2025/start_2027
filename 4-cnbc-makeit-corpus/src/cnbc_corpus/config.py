from dataclasses import dataclass
from pathlib import Path

@dataclass
class Settings:
    srt_dir: Path = Path("data/srt")
    docx_dir: Path = Path("data/docx")
    db_path: Path = Path("output/cnbc_v2.sqlite3")
    out_dir: Path = Path("output/reports")
    min_ngram: int = 2
    max_ngram: int = 4
    context_window: int = 90

    def ensure_dirs(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.out_dir.mkdir(parents=True, exist_ok=True)
