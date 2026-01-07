import os
import lancedb
from pathlib import Path
from lancedb.embeddings import EmbeddingFunctionRegistry
from lancedb.pydantic import LanceModel, Vector

import logging

logger = logging.getLogger(__name__)

# Default path
DEFAULT_DB_PATH = Path("data/lancedb")

class ContextFacts(LanceModel):
    vector: Vector(1536)
    text: str
    source: str
    confidence: float
    type: str  # 'entity' or 'fact'
    id: str

class LanceDBClient:
    def __init__(self, db_path: str = None):
        if db_path:
            self.db_path = Path(db_path)
        else:
            env_path = os.getenv("LANCEDB_DB_PATH")
            self.db_path = Path(env_path) if env_path else DEFAULT_DB_PATH

        logger.info(f"Initializing LanceDB at {self.db_path}")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = lancedb.connect(str(self.db_path))
        
        # Setup Embedding Function
        registry = EmbeddingFunctionRegistry.get_instance()
        api_key = os.getenv("OPENAI_API_KEY")
        
        if api_key:
            self.func = registry.get("openai").create(name="text-embedding-3-small")
        else:
            logger.warning("No OpenAI Key found for LanceDB. Falling back to local/mock mode maybe, or failing?")
            # Fallback for dev/test without key - use a smaller local model or mock?
            # LanceDB registry supports sentence-transformers too.
            # "all-MiniLM-L6-v2" is common default.
            self.func = registry.get("sentence-transformers").create(name="all-MiniLM-L6-v2")

        # Table schema is inferred from Pydantic model
        if "context_facts" in self.db.table_names():
            self.table = self.db.open_table("context_facts")
        else:
            # Create table
            logger.info("Creating 'context_facts' table in LanceDB")
            self.table = self.db.create_table("context_facts", schema=ContextFacts, mode="overwrite")
            
        # Ensure Indices
        try:
            # Create FTS index on 'text' field
            # This is lightweight and can be done early
            self.table.create_fts_index("text", replace=True)
        except Exception as e:
            logger.warning(f"Could not create FTS index (might need more data or already exists): {e}")

        # Note: IVF_PQ index typically requires significant data to train (e.g. > 256 rows)
        # We skip auto-creation of IVF_PQ here to avoid errors on empty DBs.
        # It can be created periodically by a background job.

    def add_facts(self, documents: list[str], metadatas: list[dict], ids: list[str]):
        try:
            # LanceDB expects list of dicts or pydantic objects
            data = []
            for doc, meta, id in zip(documents, metadatas, ids):
                # We need to rely on the embedding function to generate vectors automatically
                # LanceDB's high level API automatically handles this if we pass the pydantic model via registry?
                # Simpler: Use the .add() with automatic embedding generation if configured on table?
                # Actually, LanceDB Python API with Pydantic + EmbeddingFunction is cleaner.
                
                # Note: For this to work seamlessly, we need to register the model with the table likely.
                # Or manually embed.
                
                # Let's assume manual embedding for simplicity if the registry magic is complex to setup in one go,
                # BUT the registry is the modern way.
                
                # Let's accept that we might need to verify if 'func' works directly.
                # Actually, simpler approach for MVP without fighting registry:
                # Just store text and use the query time embedding.
                # But we need vectors for storage.
                
                # Re-read LanceDB docs mental cache: 
                # table.add(data=[{"text": "...", ...}]) works if schema has vector column and we provide vector OR 
                # if we use the embedding API.
                
                # Let's try to use the func to generate vectors explicitly here to be safe and deterministic.
                # usage: vector = func.compute_query_embeddings(doc) (returns list)
                # Actually func is usually attached to the class.
                
                # MVP Strategy: Generate embeddings here using the func, then insert.
                vec = self.func.compute_source_embeddings([doc])[0]
                
                entry = {
                    "vector": vec,
                    "text": doc,
                    "source": meta.get("source", ""),
                    "confidence": meta.get("confidence", 0.0),
                    "type": meta.get("type", "unknown"),
                    "id": id
                }
                data.append(entry)
                
            self.table.add(data)
            logger.info(f"Added {len(data)} facts to LanceDB")
        except Exception as e:
            logger.error(f"Failed to add facts to LanceDB: {e}")
            raise e

    def query(self, query_text: str, n_results: int = 5):
        try:
            # Embed query
            query_vec = self.func.compute_query_embeddings(query_text)[0]
            
            results = self.table.search(query_vec).limit(n_results).to_list()
            return results
        except Exception as e:
            logger.error(f"LanceDB Query Failed: {e}")
            return []

# Singleton
_client = None

def get_lancedb_client():
    global _client
    if _client is None:
        _client = LanceDBClient()
    return _client
