import json
import uuid
import os
import logging
import re
from typing import Any, Optional
from datetime import datetime, timezone

from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential, before_sleep_log
from src.api.schemas import IngestRequest, ExtractionResult
from src.ingest.prompts import EXTRACTION_SYSTEM_PROMPT, EXTRACTION_USER_PROMPT
from src.db.kuzu_client import get_kuzu_client
from src.db.lancedb_client import get_lancedb_client

# Use a module-level logger. Configuration should happen at the app entry point.
logger = logging.getLogger(__name__)

class IngestionPipeline:
    """
    Handles the extraction of knowledge from raw transcripts to Graph and Vector stores.
    """
    
    # Whitelist pattern for Cypher labels (Alphanumeric only to prevent injection)
    _SAFE_LABEL_PATTERN = re.compile(r"^[a-zA-Z0-9_]+$")

    def __init__(self):
        self.kuzu = get_kuzu_client()
        self.lancedb = get_lancedb_client()
        self._client: Optional[OpenAI] = None

    @property
    def client(self) -> OpenAI:
        if not self._client:
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError("OPENAI_API_KEY environment variable is not set.")
            self._client = OpenAI(api_key=api_key)
        return self._client

    def _sanitize_label(self, label: str) -> str:
        """
        Sanitizes dynamic Cypher labels (Node types / Relationship types) to prevent injection.
        Fallback to 'Generic' if invalid chars are found.
        """
        if self._SAFE_LABEL_PATTERN.match(label):
            return label
        logger.warning("Sanitization violation: Invalid label detected", extra={"bad_label": label})
        return "GenericEntity"

    def run(self, request: IngestRequest) -> str:
        job_id = str(uuid.uuid4())
        logger.info("Starting ingestion job", extra={"job_id": job_id, "platform": request.platform})
        
        # 1. Format Transcript
        transcript_str = "\n".join([f"{m.role}: {m.content}" for m in request.messages])
        
        # 2. Extract via LLM
        MAX_CHARS = 100_000
        if len(transcript_str) > MAX_CHARS:
             logger.warning("Transcript truncated", extra={"original_len": len(transcript_str), "limit": MAX_CHARS})
             transcript_str = transcript_str[:MAX_CHARS]

        try:
            extraction = self._extract_with_llm(transcript_str)
        except Exception:
            # Catch-all is okay here IF we log the full stack trace and potentially update a job status DB.
            logger.error("Critical failure during LLM extraction", exc_info=True, extra={"job_id": job_id})
            # TODO: Update job status in DB to 'FAILED' so the UI knows.
            raise # Re-raise to ensure the background worker knows it failed, unless we explicitly want to suppress.

        # 2.5 Generate IDs for Facts to ensure Sync between Graph and Vector
        # We wrap facts in a tuple (id, fact) to pass around
        fact_tuples = [(str(uuid.uuid4()), f) for f in extraction.facts]

        # 3. Store in Graph (Kuzu)
        # We need to ensure Entity IDs are generated/stored so we can index them in Vector DB too.
        # _store_graph_data mutates local entity objects to add '_real_id' property.
        self._store_graph_data(extraction, fact_tuples, job_id)

        # 4. Store Facts and Entities in Vector DB (LanceDB)
        self._store_vector_data(extraction, fact_tuples, request.url)
        
        logger.info("Ingestion job completed successfully", extra={"job_id": job_id})
        return job_id

    @retry(
        stop=stop_after_attempt(3), 
        wait=wait_exponential(multiplier=1, min=4, max=10), 
        before_sleep=before_sleep_log(logger, logging.WARNING)
    )
    def _extract_with_llm(self, transcript: str) -> ExtractionResult:
        response = self.client.chat.completions.create(
            model="gpt-4o-mini",
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": EXTRACTION_USER_PROMPT.format(transcript=transcript)}
            ]
        )
        
        content = response.choices[0].message.content
        if not content:
            raise ValueError("Received empty response from OpenAI")

        data = json.loads(content)
        return ExtractionResult(**data)

    def _store_graph_data(self, data: ExtractionResult, fact_tuples: list[tuple[str, Any]], job_id: str) -> None:
        # Shared timestamp for this batch
        now_str = datetime.now(timezone.utc).isoformat()

        # Nodes
        for entity in data.entities:
            # SECURITY: Sanitize the entity type
            safe_type = self._sanitize_label(entity.type)
            
            # Determine real ID
            real_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{entity.type}:{entity.name}"))
            
            # Note: We use the sanitized `safe_type` in the Cypher string
            cypher = f"MERGE (n:{safe_type} {{id: $id}}) ON CREATE SET n.name = $name, n.created_at = $created_at"
            params: dict[str, Any] = {"id": real_id, "name": entity.name, "created_at": now_str}
            
            valid_keys = {"role", "company", "email", "status", "priority", "deadline", "type", "description", "outcome", "date", "claim", "title"}
            if entity.properties is None:
                entity.properties = {}
            props = entity.properties
            
            for k, v in props.items():
                if k in valid_keys and v:
                     # Keys are from our code/schema whitelist, so direct interpolation is arguably safe, 
                     # but technically `valid_keys` should be checked strictly.
                     cypher += f", n.{k} = ${k}"
                     params[k] = v
            
            self.kuzu.execute(cypher, params)
            # Store internal ID for edge creation
            props['_real_id'] = real_id

        # Artifacts
        # Store artifacts and generate real IDs
        for artifact in data.artifacts:
            # Deterministic ID based on content hash or name
            # Using uuid5 with content ensures we don't duplicate identical artifacts
            real_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"Artifact:{artifact.name}:{artifact.content[:64]}"))
            
            cypher = "MERGE (a:Artifact {id: $id}) ON CREATE SET a.name = $name, a.content = $content, a.type = $type, a.context = $context, a.created_at = $created_at"
            params = {
                "id": real_id, 
                "name": artifact.name,
                "content": artifact.content,
                "type": artifact.type,
                "context": artifact.context,
                "created_at": now_str
            }
            self.kuzu.execute(cypher, params)
            
            # Monkey-patch the real_id onto the artifact object for relationship linking
            # Artifact is a Pydantic model, so we use setattr or a dict wrapper. 
            # Pydantic v2 might block setattr if not frozen=False.
            # Safe bet: Maintain a lookup map for temporary IDs.
            # See below.

        # ID Lookup Map (Temp ID -> Real ID)
        # We need this because we can't easily attach _real_id to Pydantic models without config changes
        temp_to_real = {}
        for e in data.entities:
            if '_real_id' in e.properties:
                temp_to_real[e.id] = e.properties['_real_id']
        
        # We need to re-loop/re-calc for artifacts to populate the map because I didn't save it above
        for artifact in data.artifacts:
             real_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"Artifact:{artifact.name}:{artifact.content[:64]}"))
             temp_to_real[artifact.id] = real_id

        # Edges
        # Updated to handle connections involving Artifacts
        for rel in data.relationships:
            src_real_id = temp_to_real.get(rel.from_id)
            dst_real_id = temp_to_real.get(rel.to_id)
            
            if src_real_id and dst_real_id:
                # We need to know the type to generate the Cypher Match
                # This is tricky without looking up the object again.
                # Optimization: Kuzu MATCH (a), (b) WHERE a.id=$sid AND b.id=$did works if IDs are globally unique?
                # Yes, UUIDs are unique.
                # But Kuzu MATCH (a), (b) scans all nodes if labels aren't provided?
                # It's better to provide labels.
                
                # Helper to find type
                def get_type_and_label(tid):
                    # Check entities
                    ent = next((e for e in data.entities if e.id == tid), None)
                    if ent: return self._sanitize_label(ent.type)
                    # Check artifacts
                    art = next((a for a in data.artifacts if a.id == tid), None)
                    if art: return "Artifact"
                    return "GenericEntity"

                safe_src_type = get_type_and_label(rel.from_id)
                safe_dst_type = get_type_and_label(rel.to_id)
                safe_rel_type = self._sanitize_label(rel.type)

                cypher = f"""
                MATCH (a:{safe_src_type}), (b:{safe_dst_type})
                WHERE a.id = $sid AND b.id = $did
                MERGE (a)-[r:{safe_rel_type}]->(b)
                ON CREATE SET r.created_at = $created_at
                """
                params = {"sid": src_real_id, "did": dst_real_id, "created_at": now_str}
                self.kuzu.execute(cypher, params)
        
        # Explicitly link all Artifacts to the 'User' (Person) if not already linked?
        # The prompt asks for relationships, but LLM might miss connecting Artifact to User.
        # Fallback: Find 'Person' named 'User' or similar and link? 
        # For now, rely on LLM. If LLM fails to link, Artifact is orphaned in Graph but reachable via Vector.

        # Facts
        try:
            for fid, fact in fact_tuples:
                cypher = "CREATE (f:Fact {id: $id, claim: $claim, extraction_confidence: $conf, extracted_at: $date, created_at: $date})"
                
                fact_params = {
                    "id": fid, 
                    "claim": fact.claim, 
                    "conf": fact.confidence,
                    "date": now_str
                }
                self.kuzu.execute(cypher, fact_params)

        except Exception:
            logger.error("Failed to write Facts to Graph", exc_info=True, extra={"job_id": job_id})
            # Continue to vector store even if Graph fails? Probably safer to fail partial.
            raise

    def _store_vector_data(self, data: ExtractionResult, fact_tuples: list[tuple[str, Any]], source_url: str) -> None:
        docs = []
        ids = []
        metadatas = []

        # 1. Index Facts
        for fid, fact in fact_tuples:
            docs.append(fact.claim)
            ids.append(fid)
            metadatas.append({"confidence": fact.confidence, "source": source_url, "type": "fact"})

        # 2. Index Entities
        for entity in data.entities:
            real_id = entity.properties.get('_real_id')
            if real_id:
                docs.append(entity.name)
                ids.append(real_id)
                metadatas.append({"confidence": 1.0, "source": source_url, "type": "entity"})
        
        # 3. Index Artifacts
        # We index the content AND the context/name
        for artifact in data.artifacts:
            real_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"Artifact:{artifact.name}:{artifact.content[:64]}"))
            
            # Combine context and name for the search document
            # We explicitly add the content too so "JSON keys" search works.
            # But we might truncate if massive.
            doc_text = f"{artifact.name}: {artifact.context}\n{artifact.content}"
            docs.append(doc_text)
            ids.append(real_id)
            metadatas.append({"confidence": 1.0, "source": source_url, "type": "artifact"})

        if docs:
            self.lancedb.add_facts(docs, metadatas, ids)

pipeline = IngestionPipeline()
