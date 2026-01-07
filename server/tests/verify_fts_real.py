
import sys
import os
import logging
from unittest.mock import MagicMock, patch
from dotenv import load_dotenv

# Setup Paths
current_dir = os.path.dirname(os.path.abspath(__file__))
server_dir = os.path.dirname(current_dir)
sys.path.append(server_dir)

# Load Env
load_dotenv(os.path.join(server_dir, ".env"))

# Configure Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("verify_fts")

def verify_fts():
    logger.info("Starting FTS Verification...")

    # Ensure module is loaded so patch can find it
    import src.db.kuzu_client

    # Mock Kuzu BEFORE importing retrieval/db clients to avoid lock contention
    with patch('src.db.kuzu_client.KuzuClient') as MockKuzuClient:
        mock_kuzu_instance = MagicMock()
        # Fix infinite loop: has_next() must eventually return False
        mock_result = MagicMock()
        mock_result.has_next.return_value = False
        mock_kuzu_instance.execute.return_value = mock_result
        
        MockKuzuClient.return_value = mock_kuzu_instance
        
        # Now import modules
        from src.features.retrieval import BrainRecall
        from src.db.lancedb_client import get_lancedb_client
        
        # Initialize
        brain = BrainRecall()
        ldb = get_lancedb_client()
        
        logger.info(f"Table names: {ldb.db.table_names()}")

        # Seed Data
        needle_text = '{"api_key": "sk-99283-test-beta"}'
        needle_id = "test_artifact_001"
        
        try:
            ldb.table.delete(f"id = '{needle_id}'")
        except:
            pass

        logger.info("Seeding Artifact...")
        ldb.add_facts(
            documents=[needle_text],
            metadatas=[{"type": "artifact", "source": "test_script", "confidence": 1.0}],
            ids=[needle_id]
        )

        # Query
        query = "What is the beta api key?"
        logger.info(f"Querying: '{query}'")
        
        result = brain.hybrid_search(query)
        
        logger.info("--- Result ---")
        print(result)
        logger.info("--------------")

        # Assert
        if "sk-99283-test-beta" in result:
            logger.info("✅ SUCCESS: Found the Needle via FTS!")
        else:
            logger.error("❌ FAILURE: Did not find the API key artifact.")
            sys.exit(1)

if __name__ == "__main__":
    verify_fts()
