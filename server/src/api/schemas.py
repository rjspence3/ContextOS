from pydantic import BaseModel, Field
from typing import List

class Message(BaseModel):
    role: str
    content: str
    timestamp: str

class IngestRequest(BaseModel):
    platform: str
    url: str
    messages: List[Message]

class IngestResponse(BaseModel):
    job_id: str
    status: str

# Schema for LLM Extraction Output
class ExtractedEntity(BaseModel):
    id: str  # We ask LLM to generate a temporary ID (e.g., "person_1")
    type: str # Person, Project, Event, Document
    name: str
    properties: dict = Field(default_factory=dict)

class ExtractedFact(BaseModel):
    claim: str
    confidence: float

class ExtractedRelationship(BaseModel):
    from_id: str
    to_id: str
    type: str # WORKS_ON, AUTHORED, etc
    properties: dict = Field(default_factory=dict)

class ExtractedArtifact(BaseModel):
    id: str
    name: str # e.g. "Quickbase JSON Mapping"
    content: str # The raw content/code/json
    type: str # json, code, schema, log
    context: str # Description of what this is

class ExtractionResult(BaseModel):
    entities: List[ExtractedEntity] = Field(default_factory=list)
    relationships: List[ExtractedRelationship] = Field(default_factory=list)
    facts: List[ExtractedFact] = Field(default_factory=list)
    artifacts: List[ExtractedArtifact] = Field(default_factory=list)
