
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, JSONResponse
import uuid

router = APIRouter()

# Mock OAuth that always succeeds for testing
@router.get("/oauth/google/mock-start")
async def mock_oauth_start():
    """Mock OAuth flow that bypasses Google"""
    mock_token = str(uuid.uuid4())
    
    # Save mock token
    with open("/data/gmail_tokens.json", "w") as f:
        json.dump({
            "access_token": f"mock_access_{mock_token}",
            "refresh_token": f"mock_refresh_{mock_token}",
            "token_type": "Bearer",
            "expires_in": 3600,
            "scope": "https://www.googleapis.com/auth/gmail.readonly",
            "saved_at": datetime.utcnow().isoformat()
        }, f)
    
    return RedirectResponse(
        url="http://localhost:5001/upload?connected=true&mock=true",
        status_code=302
    )

@router.get("/oauth/google/mock-status")
async def mock_oauth_status():
    """Always return connected for testing"""
    return {"connected": True, "mock_mode": True}
