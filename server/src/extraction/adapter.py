from typing import Dict, Any, List
import uuid
from src.api.schemas import ExtractionResult, ExtractedEntity, ExtractedFact, ExtractedRelationship, ExtractedArtifact
from src.extraction.kimball_experts import Artifact, Fact, Dimension, Step, Determination

class KimballAdapter:
    """
    Adapts the output of the KimballExtractor (v1.3) to the legacy ExtractionResult schema (v1.2).
    Enables Hot Swap without rewriting the database ingestion logic immediately.
    """

    @staticmethod
    def _safe_parse_list(data, model_cls):
        """Robustly parse a list of Pydantic models from potentially malformed LLM output."""
        if isinstance(data, list):
            valid = []
            for item in data:
                if isinstance(item, model_cls):
                    valid.append(item)
                elif isinstance(item, dict):
                    try:
                        valid.append(model_cls(**item))
                    except:
                        pass
                elif isinstance(item, str):
                    # Try to parse string item as JSON?
                    pass
            return valid
            
        if isinstance(data, str):
            # Attempt to extract JSON objects from string using Regex
            import re
            import json
            # Regex for { ... } (non-nested)
            matches = re.findall(r"\{[^{}]+\}", data)
            valid = []
            for m in matches:
                try:
                    # Fix common JSON syntax errors from Python dict repr
                    m_fixed = m.replace("'", '"').replace("None", "null").replace("True", "true").replace("False", "false")
                    d = json.loads(m_fixed)
                    valid.append(model_cls(**d))
                except:
                    pass
            return valid
        return []

    @staticmethod
    def adapt(kimball_data: Dict[str, Any]) -> ExtractionResult:
        result = ExtractionResult()
        
        # Temp ID maps for relationships
        # We need to track entities and steps to link them
        entity_map = {} # value -> id
        step_ids = []

        # 1. Map Structures -> Artifacts
        # Handle both keys for compatibility
        raw_artifacts = kimball_data.get("artifacts", kimball_data.get("structures", []))
        if raw_artifacts:
            # Resiliency: Handle raw string output from LLM (Parsing failure recovery)
            if isinstance(raw_artifacts, str):
                # Check if it looks like a list of artifacts or just code
                if "{" in raw_artifacts and "}" in raw_artifacts:
                     # Try to parse as list
                     parsed = KimballAdapter._safe_parse_list(raw_artifacts, Artifact)
                     if parsed:
                         raw_artifacts = parsed
                     else:
                        # Fallback to single code block
                        raw_artifacts = [Artifact(name="recovered_snippet", type="code", content=raw_artifacts)]
                else:
                    raw_artifacts = [Artifact(name="recovered_snippet", type="code", content=raw_artifacts)]

            for idx, item in enumerate(raw_artifacts):
                # Ensure item is an Artifact model
                if isinstance(item, Artifact):
                    art = item
                elif isinstance(item, dict):
                    art = Artifact(**item)
                else:
                    # Fallback for unexpected types in list
                    art = Artifact(name=f"snippet_{idx}", type="text", content=str(item))
                
                art_id = f"art_{idx}"
                result.artifacts.append(ExtractedArtifact(
                    id=art_id,
                    name=art.name,
                    content=art.content,
                    type=art.type,
                    context="Extracted from Kimball Structure Expert"
                ))

        # 2. Map Dimensions -> Entities
        raw_dims = kimball_data.get("dimensions", [])
        dimensions = KimballAdapter._safe_parse_list(raw_dims, Dimension)
        for idx, dim in enumerate(dimensions):
            # Deduplicate by value/category
            key = f"{dim.category}:{dim.value}"
            if key in entity_map:
                continue
            
            ent_id = f"ent_{idx}"
            entity_map[key] = ent_id
            
            result.entities.append(ExtractedEntity(
                id=ent_id,
                type=dim.category,
                name=dim.value,
                properties={}
            ))

        # 3. Map Facts -> Facts
        raw_facts = kimball_data.get("facts", [])
        facts = KimballAdapter._safe_parse_list(raw_facts, Fact)
        for f in facts:
            claim_text = f"[{f.event_type}] {f.description}"
            if f.impact:
                claim_text += f" (Impact: {f.impact})"
            
            result.facts.append(ExtractedFact(
                claim=claim_text,
                confidence=1.0 # Base facts are assumed high confidence events
            ))

        # 4. Map Determinations -> Facts (with confidence)
        raw_dets = kimball_data.get("determinations", [])
        determinations = KimballAdapter._safe_parse_list(raw_dets, Determination)
        confidence_map = {"High": 1.0, "Medium": 0.7, "Low": 0.4}
        for det in determinations:
            claim_text = f"[Verdict: {det.subject}] {det.verdict}. Reason: {det.reasoning}"
            conf = confidence_map.get(det.confidence, 0.5)
            
            result.facts.append(ExtractedFact(
                claim=claim_text,
                confidence=conf
            ))

        # 5. Map Process (Steps) -> Entities & Relationships
        if "process" in kimball_data:
            raw_steps = kimball_data["process"]
            steps = KimballAdapter._safe_parse_list(raw_steps, Step)
            
            sorted_steps = sorted(steps, key=lambda x: x.order)
            
            previous_step_id = None
            
            for idx, step in enumerate(sorted_steps):
                step_id = f"step_{step.order}"
                
                # Create Entity for the Step
                result.entities.append(ExtractedEntity(
                    id=step_id,
                    type="Step",
                    name=f"Step {step.order}: {step.action[:50]}...",
                    properties={
                        "action": step.action,
                        "order": step.order,
                        "description": step.action
                    }
                ))
                
                # Link to previous step (Sequential Process)
                if previous_step_id:
                    result.relationships.append(ExtractedRelationship(
                        from_id=previous_step_id,
                        to_id=step_id,
                        type="NEXT_STEP"
                    ))
                
                previous_step_id = step_id
                
        return result
