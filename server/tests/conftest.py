import pytest
import os
import shutil
import tempfile
from pathlib import Path
from src.db.kuzu_client import get_kuzu_client, KuzuClient
from src.db.lancedb_client import get_lancedb_client, LanceDBClient

@pytest.fixture(scope="function")
def temp_db_dirs():
    """Create temporary directories for DBs and clean them up after."""
    temp_dir = tempfile.mkdtemp()
    kuzu_path = os.path.join(temp_dir, "test_kuzu")
    lancedb_path = os.path.join(temp_dir, "test_lancedb")
    
    yield {"kuzu": kuzu_path, "lancedb": lancedb_path}
    
    shutil.rmtree(temp_dir)

@pytest.fixture(scope="function")
def mock_pipeline_dbs(temp_db_dirs, monkeypatch):
    """
    Override the singleton clients to use temp directories.
    Also force the pipeline to re-initialize or use these clients.
    """
    # Override Env vars just in case
    monkeypatch.setenv("KUZU_DB_PATH", temp_db_dirs["kuzu"])
    monkeypatch.setenv("LANCEDB_DB_PATH", temp_db_dirs["lancedb"])
    
    # Re-initialize clients with new paths
    # We must reset the singletons manually or they might persist if imported previously
    import src.db.kuzu_client as kuzu_module
    import src.db.lancedb_client as lancedb_module
    
    # Reset singletons
    kuzu_module._client = None
    lancedb_module._client = None
    
    # Initialize new clients (which will pick up env vars or could be passed explicit paths)
    k_client = get_kuzu_client()
    l_client = get_lancedb_client()
    
    yield k_client, l_client
    
    # Cleanup singletons
    kuzu_module._client = None
    lancedb_module._client = None
