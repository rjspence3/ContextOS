from dotenv import load_dotenv
import logging
import contextlib
import os

# Load env vars primarily before other imports that might use them
load_dotenv()

from fastapi import FastAPI
from src.api.routes import router as api_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize DB connections
    logger.info("Starting ContextOS Server...")
    try:
        from src.db.kuzu_client import get_kuzu_client
        from src.db.lancedb_client import get_lancedb_client
        
        get_kuzu_client()
        logger.info("Connected to KuzuDB.")
        
        get_lancedb_client()
        logger.info("Connected to LanceDB.")
    except Exception as e:
        logger.error(f"Error initializing databases: {e}")
        # Keep running but log error? Or fail hard? Fail hard safer.
        raise e
        
    yield
    # Shutdown: Close connections
    logger.info("Shutting down ContextOS Server...")

app = FastAPI(title="ContextOS API", version="1.1.0", lifespan=lifespan)
app.include_router(api_router, prefix="/api/v1")

@app.get("/")
async def root():
    return {"message": "Welcome to ContextOS (The Brain)"}

@app.get("/status")
async def status():
    return {"status": "running", "version": "1.1.0"}

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("SERVER_PORT", 8742))
    uvicorn.run(app, host="127.0.0.1", port=port, reload=False)
