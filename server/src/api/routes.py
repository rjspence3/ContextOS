from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from src.api.schemas import IngestRequest, IngestResponse
from pydantic import BaseModel

from src.ingest.pipeline import pipeline
from src.api.deps import verify_api_key

import logging

logger = logging.getLogger(__name__)

router = APIRouter()

@router.post("/ingest", response_model=IngestResponse, dependencies=[Depends(verify_api_key)])
async def ingest_transcript(request: IngestRequest, background_tasks: BackgroundTasks):
    logger.info(f"Received ingestion request from {request.platform} ({len(request.messages)} messages)")
    
    # Run in background to not block
    # Note: pipeline.run is sync, so we might block the event loop if we just call it.
    # Ideally use run_in_executor or make pipeline async. 
    # For MVP low load, we'll just run it. 
    # Or, FastAPI BackgroundTasks can accept sync functions and run them in threadpool.
    
    background_tasks.add_task(pipeline.run, request)
    logger.info("Ingestion task queued successfully.")
    return IngestResponse(job_id="queued", status="accepted")

@router.get("/context", dependencies=[Depends(verify_api_key)])
async def get_context(agent_type: str = "general"):
    logger.info(f"Context request received for agent: {agent_type}")
    from src.query.engine import engine
    ctx = engine.get_context(agent_type=agent_type)
    logger.info(f"Returning context with {ctx.get('token_count', 0)} tokens")
    return ctx

class RecallRequest(BaseModel):
    query: str
    limit: int = 5
    filter_url: str | None = None

class GraphData(BaseModel):
    nodes: list[dict]
    links: list[dict]

class RecallResponse(BaseModel):
    status: str
    injection_text: str
    graph_data: GraphData

@router.post("/recall", response_model=RecallResponse, dependencies=[Depends(verify_api_key)])
async def recall_memory(request: RecallRequest):
    """
    Called by the Extension when user searches.
    """
    try:
        # Import inside handler to avoid circular imports if any, or just top level
        from src.features.retrieval import brain
        
        # 1. Run the Hybrid Search
        # Now returns a dict {"text": ..., "graph": ...}
        result = brain.hybrid_search(
            request.query, 
            limit=request.limit, 
            filter_url=request.filter_url
        )
        
        return {
            "status": "success",
            "injection_text": result["text"],
            "graph_data": result["graph"]
        }
    except Exception as e:
        logger.error(f"Recall Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/brief", dependencies=[Depends(verify_api_key)])
async def get_morning_brief():
    """Returns a markdown summary of the last 24h."""
    try:
        from src.features.brief import generate_brief
        summary = generate_brief(hours=24)
        return {"status": "success", "brief": summary}
    except Exception as e:
        logger.error(f"Brief Generation Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
