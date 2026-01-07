import sys
import os
import json
from unittest.mock import MagicMock

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), ".."))

# Mock OpenAI Key for testing BEFORE importing pipeline
os.environ["OPENAI_API_KEY"] = "sk-test-key-mock"

from src.ingest.pipeline import pipeline
from src.query.engine import engine
from src.api.schemas import IngestRequest, Message

# Mock Data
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

def verify_ingest():
    print("--- Starting Verification ---")
    
    # Mock OpenAI client
    # Since we lazy load, we can patch the property or the class.
    # Let's patch 'openai.OpenAI' so when it's called it returns our mock.
    # But pipeline uses self.client property.
    
    # Easiest: Set the _client directly on the pipeline instance
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.choices[0].message.content = json.dumps(MOCK_EXTRACTION)
    mock_client.chat.completions.create.return_value = mock_response
    
    pipeline._client = mock_client
    
    # Also Mock Chroma Embedding Function to avoid "old API" errors and key usage
    # We replace the embedding function in the Chroma client
    mock_ef = MagicMock()
    # Embeddings expected format: list of lists of floats
    mock_ef.side_effect = lambda input: [[0.1] * 1536 for _ in input]
    pipeline.chroma.collection._embedding_function = mock_ef

    # Run Ingest
    req = IngestRequest(platform="test", url="http://test.com", messages=MOCK_TRANSCRIPT)
    job_id = pipeline.run(req)
    print(f"Ingestion Job ID: {job_id}")

    # Verify DB Side Effects using Context Engine
    # 1. Active Projects
    context = engine.get_context(agent_type="general")
    print("\n--- Retrieved Context ---")
    print(context['injection'])
    
    # Assertions
    assert "Project Phoenix" in context['injection'], "Project Phoenix not found in context!"
    assert "legacy auth system" in context['injection'], "Fact about auth system not found in context!"
    
    print("\n[SUCCESS] Verification Passed: Ingestion -> DB -> Context Retrieval")

if __name__ == "__main__":
    verify_ingest()
