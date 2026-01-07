import os
from fastapi import Header, HTTPException, status
from typing import Optional

async def verify_api_key(x_api_key: Optional[str] = Header(None)):
    """
    Verifies the X-API-Key header against the server's configured API_KEY.
    """
    expected_key = os.getenv("API_KEY")
    
    # If no key is configured, we default to a dev key? 
    # Or strict mode: if no key env is set, reject everything or allow everything?
    # Security best practice: Fail closed. But for dev UX, maybe default to "dev-secret".
    if not expected_key:
        expected_key = "dev-secret"

    if x_api_key != expected_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key"
        )
    return x_api_key
