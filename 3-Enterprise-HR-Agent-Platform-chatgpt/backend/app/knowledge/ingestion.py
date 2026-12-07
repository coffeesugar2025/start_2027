from pathlib import Path
from app.knowledge.retrieval import Document

def load_markdown_documents(directory: str) -> list[Document]:
    """Simple local ingestion adapter. Production should add OCR, chunking, ACL metadata and deduplication."""
    root=Path(directory)
    docs=[]
    if not root.exists(): return docs
    for path in root.rglob("*.md"):
        docs.append(Document(path.stem,path.stem,path.read_text(encoding="utf-8"),str(path)))
    return docs
