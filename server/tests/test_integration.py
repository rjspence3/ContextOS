import json
import pytest
from unittest.mock import MagicMock
from src.ingest.pipeline import pipeline
from src.query.engine import engine
from src.api.schemas import IngestRequest, Message

# Test Data
MOCK_TRANSCRIPT = [
    Message(role="user", content="I'm starting a new project called 'Project Phoenix'.", timestamp="2023-10-27T10:00:00Z"),
    Message(role="assistant", content="What is it about?", timestamp="2023-10-27T10:00:05Z"),
    Message(role="user", content="It's a rewrite of our legacy auth system. Verify High priority. Deadline is next Friday.", timestamp="2023-10-27T10:01:00Z")
]

MOCK_EXTRACTION = {
    "entities": [
        {
            "id": "p1",
            "type": "Project",
            "name": "Project Phoenix",
            "properties": {"status": "active", "priority": "high", "deadline": "next Friday"}
        },
        {
            "id": "e1",
            "type": "Person",
            "name": "User",
            "properties": {"role": "Lead"}
        }
    ],
    "relationships": [
        {
            "from_id": "e1",
            "to_id": "p1",
            "type": "WORKS_ON",
            "properties": {"role": "Owner"}
        }
    ],
    "facts": [
        {"claim": "User is rewriting legacy auth system.", "confidence": 0.95}
    ]
}

@pytest.fixture
def mock_pipeline(mock_pipeline_dbs):
    # Mock behavior of the singleton pipeline for testing
    # But now using REAL (temp) DBs!
    
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.choices[0].message.content = json.dumps(MOCK_EXTRACTION)
    mock_client.chat.completions.create.return_value = mock_response
    
    # Inject mock OpenAI client into pipeline
    pipeline._client = mock_client
    
    # Mock LanceDB Embedding Function to avoid API key
    # Pipeline uses pipeline.lancedb.func
    mock_ef = MagicMock()
    # Mock compute_source_embeddings to return list of vectors
    mock_ef.compute_source_embeddings.side_effect = lambda input: [[0.1] * 1536 for _ in input]
    mock_ef.compute_query_embeddings.side_effect = lambda input: [[0.1] * 1536]
    
    pipeline.lancedb.func = mock_ef
    
    return pipeline

def test_full_ingestion_and_retrieval(mock_pipeline):
    """
    Integration test verifying:
    1. Ingestion of transcript
    2. Extraction (Mocked LLM)
    3. Storage in KuzuDB/ChromaDB
    4. Retrieval via ContextEngine
    """
    # 1. Run Ingest
    req = IngestRequest(platform="test", url="http://test.com", messages=MOCK_TRANSCRIPT)
    job_id = mock_pipeline.run(req)
    
    assert job_id is not None
    assert len(job_id) > 0

    # 2. Verify Retrieval
    context = engine.get_context(agent_type="general")
    injection_xml = context['injection']
    
    # Assertions
    assert "Project Phoenix" in injection_xml, "Project Phoenix not found in context!"
    assert "legacy auth system" in injection_xml, "Fact about auth system not found in context!"
