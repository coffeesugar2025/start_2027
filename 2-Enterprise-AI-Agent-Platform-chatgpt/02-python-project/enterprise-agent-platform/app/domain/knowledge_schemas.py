from pydantic import BaseModel, ConfigDict, Field


class KnowledgeDocumentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=2, max_length=300)
    service_name: str | None = Field(default=None, max_length=200)
    content: str = Field(min_length=20, max_length=100_000)
    source_uri: str | None = Field(default=None, max_length=1000)


class KnowledgeSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_name: str = Field(min_length=1, max_length=200)
    query: str = Field(min_length=2, max_length=2000)
    limit: int = Field(default=5, ge=1, le=10)
