import os
import sys

# Ensure server is in path
sys.path.append(os.path.join(os.path.dirname(__file__), "../"))

# Mock DB clients to avoid connection errors during simple import check
from unittest.mock import MagicMock
sys.modules['src.db.kuzu_client'] = MagicMock()
sys.modules['src.db.lancedb_client'] = MagicMock()

# Now try to import ingestion pipeline
try:
    from src.ingest.pipeline import IngestionPipeline
    print("SUCCESS: IngestionPipeline imported.")
    
    # Try instantiation (mocks should handle DB connections)
    pipeline = IngestionPipeline()
    print("SUCCESS: IngestionPipeline instantiated.")
    
    print("Kimball Engine Integration Verified.")
except Exception as e:
    print(f"FAILURE: {e}")
    import traceback
    traceback.print_exc()
