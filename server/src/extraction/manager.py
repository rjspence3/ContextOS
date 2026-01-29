import dspy
from typing import List
import os
from dotenv import load_dotenv
from src.extraction.kimball_experts import (
    StructureExpert, FactExpert, DimensionExpert, ProcessExpert, DeterminationExpert
)

load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
if api_key:
    # Use gpt-4o-mini or turbo for cost/speed. User script used turbo.
    dspy.configure(lm=dspy.LM('openai/gpt-4o-mini', api_key=api_key))
else:
    print("⚠️ WARNING: OPENAI_API_KEY not found. DSPy might crash or fail.")

# CONFIG: Max characters per chunk to prevent "Lazy Summarization"
# 15,000 chars is roughly 3k-4k tokens, which is the "Sweet Spot" for high-fidelity extraction.
CHUNK_SIZE = 15000 
OVERLAP = 1000

class KimballExtractor(dspy.Module):
    def __init__(self):
        super().__init__()
        self.structure_agent = dspy.ChainOfThought(StructureExpert)
        self.fact_agent = dspy.ChainOfThought(FactExpert)
        self.dimension_agent = dspy.ChainOfThought(DimensionExpert)
        self.process_agent = dspy.ChainOfThought(ProcessExpert)
        self.determination_agent = dspy.ChainOfThought(DeterminationExpert)

    def _chunk_text(self, text):
        """Slices massive chat logs into digestible windows with context overlap."""
        if len(text) <= CHUNK_SIZE:
            return [text]
        
        chunks = []
        start = 0
        while start < len(text):
            end = min(start + CHUNK_SIZE, len(text))
            # Try to break on a newline to avoid cutting words in half
            if end < len(text):
                # Look for the last newline in the window
                newline_pos = text.rfind('\n', start, end)
                if newline_pos != -1 and newline_pos > start + (CHUNK_SIZE // 2):
                    end = newline_pos
            
            chunks.append(text[start:end])
            start = end - OVERLAP # Move window forward but keep some overlap context
        
        # print(f"🔪 Sliced input into {len(chunks)} windows for high-fidelity extraction.")
        return chunks

    def forward(self, chat_log, source_metadata=None):
        # 1. SLICE (The Divide)
        chunks = self._chunk_text(chat_log)
        
        all_structures = []
        all_facts = []
        all_dims = []
        all_process = []
        all_determinations = []

        # 2. CONQUER (Process each chunk)
        for i, chunk in enumerate(chunks):
            # We add a header so the LLM knows this is a continuation
            context_header = f"[PART {i+1}/{len(chunks)} of Chat Log]\n"
            window_text = context_header + chunk

            try:
                # Run experts on this window
                # Note: In a production v1.4, we would run these 5 calls in parallel asyncio
                s_pred = self.structure_agent(chat_log=window_text)
                f_pred = self.fact_agent(chat_log=window_text)
                d_pred = self.dimension_agent(chat_log=window_text)
                p_pred = self.process_agent(chat_log=window_text)
                det_pred = self.determination_agent(chat_log=window_text)

                # Aggregate
                all_structures.extend(s_pred.artifacts)
                all_facts.extend(f_pred.facts)
                all_dims.extend(d_pred.dimensions)
                # Corrected from p_pred.workflow to p_pred.process based on kimball_experts.py signature
                all_process.extend(p_pred.process)
                all_determinations.extend(det_pred.determinations)
                
            except Exception as e:
                print(f"⚠️ Extraction failed on Chunk {i+1}: {e}")
                # Continue to next chunk, don't crash the whole pipeline

        # 3. MERGE (Deduplicate & Clean)
        # Simple deduplication based on content strings to remove Overlap artifacts
        # (A more advanced version would use embedding similarity, but this works for v1.3)
        
        final_results = {
            "structures": self._dedupe(all_structures, key=lambda x: x.content),
            "facts": self._dedupe(all_facts, key=lambda x: x.description),
            "dimensions": self._dedupe(all_dims, key=lambda x: f"{x.category}:{x.value}"),
            "process": self._dedupe(all_process, key=lambda x: x.action),
            "determinations": self._dedupe(all_determinations, key=lambda x: x.verdict)
        }

        # THE STAMPING LOGIC
        if source_metadata:
            for category in final_results:
                for item in final_results[category]:
                    # Ensure item has a metadata dict (Pydantic models might need .dict() or extra fields)
                    # For v1.3, we assume these are Pydantic objects or dicts. 
                    # We inject into the 'metadata' attribute if it exists, or create a wrapper.
                    
                    if isinstance(item, dict):
                        if 'metadata' not in item:
                            item['metadata'] = {}
                        if isinstance(item['metadata'], dict):
                            item['metadata'].update(source_metadata)
                    else:
                        # Object handling (Pydantic/DSPy Prediction)
                        if not hasattr(item, "metadata"):
                            item.metadata = {}
                        
                        # If item.metadata is a dict, update it.
                        if isinstance(item.metadata, dict):
                            item.metadata.update(source_metadata)
                        else:
                            # If it's not a dict (e.g. None or some other type), we can't update it easily
                            pass

        return final_results

    def _dedupe(self, items, key):
        seen = set()
        unique = []
        for item in items:
            k = key(item)
            if k not in seen:
                seen.add(k)
                unique.append(item)
        return unique
