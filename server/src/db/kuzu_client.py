import kuzu
from pathlib import Path

import os

import logging

logger = logging.getLogger(__name__)

# Default legacy path if not configured
DEFAULT_DB_PATH = Path("data/context_graph.kuzu")

class KuzuClient:
    def __init__(self, db_path: str = None):
        if db_path:
            self.db_path = Path(db_path)
        else:
            env_path = os.getenv("KUZU_DB_PATH")
            self.db_path = Path(env_path) if env_path else DEFAULT_DB_PATH

        logger.info(f"Initializing KuzuDB at {self.db_path}")
        # ensure directory exists
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = kuzu.Database(str(self.db_path))
        self.conn = kuzu.Connection(self.db)
        self.init_schema()

    def init_schema(self):
        """Initialize the graph schema if it doesn't exist."""
        # Check if tables exist (naively by just trying to create and catching error, 
        # or checking generic system tables if Kuzu exposes them easily. 
        # For simplicity in MVP, we use 'CREATE NODE TABLE IF NOT EXISTS' if supported,
        # or try-except blocks.)
        
        # NOTE: Kuzu doesn't support IF NOT EXISTS for tables yet in all versions.
        # We will try to create and ignore "already exists" errors.
        
        tables = [
            "CREATE NODE TABLE Person(id STRING, name STRING, role STRING, company STRING, email STRING, last_mentioned STRING, created_at STRING, PRIMARY KEY (id))",
            "CREATE NODE TABLE Project(id STRING, name STRING, status STRING, priority STRING, deadline STRING, description STRING, last_mentioned STRING, created_at STRING, PRIMARY KEY (id))",
            "CREATE NODE TABLE Event(id STRING, name STRING, type STRING, description STRING, date STRING, outcome STRING, status STRING, created_at STRING, PRIMARY KEY (id))",
            "CREATE NODE TABLE Fact(id STRING, claim STRING, extraction_confidence DOUBLE, source_session_id STRING, extracted_at STRING, created_at STRING, PRIMARY KEY (id))",
            "CREATE NODE TABLE Document(id STRING, name STRING, title STRING, status STRING, created_at STRING, PRIMARY KEY (id))",
            "CREATE NODE TABLE Tool(id STRING, name STRING, vendor STRING, purpose STRING, description STRING, created_at STRING, PRIMARY KEY (id))",
            "CREATE NODE TABLE Artifact(id STRING, name STRING, content STRING, type STRING, context STRING, created_at STRING, PRIMARY KEY (id))",
            "CREATE NODE TABLE Step(id STRING, name STRING, description STRING, sequence_index INT64, created_at STRING, PRIMARY KEY (id))",
            "CREATE NODE TABLE Environment(id STRING, name STRING, description STRING, created_at STRING, PRIMARY KEY (id))",
            "CREATE NODE TABLE Language(id STRING, name STRING, description STRING, created_at STRING, PRIMARY KEY (id))"
        ]
        
        rels = [
            "CREATE REL TABLE WORKS_ON(FROM Person TO Project, role STRING, since STRING, created_at STRING)",
            "CREATE REL TABLE AUTHORED(FROM Person TO Document, role STRING, date STRING, created_at STRING)",
            "CREATE REL TABLE DECIDED_ON(FROM Person TO Event, decision_type STRING, outcome STRING, created_at STRING)",
            "CREATE REL TABLE BLOCKED_BY_PROJECT(FROM Project TO Project, reason STRING, since STRING, created_at STRING)",
            "CREATE REL TABLE BLOCKED_BY_EVENT(FROM Project TO Event, reason STRING, since STRING, created_at STRING)",
            "CREATE REL TABLE SUPERSEDES(FROM Fact TO Fact, reason STRING, created_at STRING)",
            "CREATE REL TABLE HAS_TASK(FROM Project TO Event, priority STRING, status STRING, created_at STRING)",
            "CREATE REL TABLE USES(FROM Person TO Tool, purpose STRING, since STRING, created_at STRING)",
            "CREATE REL TABLE HAS_ARTIFACT(FROM Person TO Artifact, context STRING, created_at STRING)",
            "CREATE REL TABLE NEXT_STEP(FROM Step TO Step, reason STRING, created_at STRING)"
        ]

        for ddl in tables + rels:
            try:
                self.conn.execute(ddl)
            except RuntimeError as e:
                # If table exists, try to alter to add created_at if missing
                # Generic approach: extract table name and try ALTER
                # This is a bit hacky but ensures we have the column
                # DDL format: CREATE NODE TABLE Name(...) or CREATE REL TABLE Name(...)
                try:
                    parts = ddl.split(" ")
                    # parts[2] should be TABLE
                    # parts[3] should be Name followed by (
                    name = parts[3].split("(")[0]
                    self.conn.execute(f"ALTER TABLE {name} ADD created_at STRING")
                except Exception:
                    # Ignore if column already exists or other error
                    pass
                
                if "already exists" in str(e):
                    continue
                logger.warning(f"DDL Warning: {e}") 

    def execute(self, query, params=None):
        if params is None:
            params = {}
        try:
            return self.conn.execute(query, params)
        except Exception as e:
            logger.error(f"Kuzu Query Failed: {e} | Query: {query}")
            raise e

# Singleton instance
_client = None

def get_kuzu_client():
    global _client
    if _client is None:
        _client = KuzuClient()
    return _client
