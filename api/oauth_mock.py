"""
Mock OAuth for development/testing
Bypasses Google OAuth completely
"""

from fastapi import APIRouter
from fastapi.responses import RedirectResponse, JSONResponse
import json
import os
from datetime import datetime

router = APIRouter()

@router.get("/oauth/mock/connect")
async def mock_connect():
    """Instant OAuth connection without Google"""
    tokens = {
        "access_token": f"mock_token_{datetime.utcnow().timestamp()}",
        "refresh_token": "mock_refresh_token",
        "token_type": "Bearer",
        "expires_in": 3600,
        "scope": "https://www.googleapis.com/auth/gmail.readonly",
        "saved_at": datetime.utcnow().isoformat(),
        "mock_mode": True
    }
    
    # Save mock tokens
    os.makedirs("/data", exist_ok=True)
    with open("/data/gmail_tokens.json", "w") as f:
        json.dump(tokens, f, indent=2)
    
    return JSONResponse({
        "status": "connected",
        "message": "Mock OAuth connected successfully",
        "mock_mode": True
    })

@router.get("/oauth/mock/status")
async def mock_status():
    """Check mock OAuth status"""
    if os.path.exists("/data/gmail_tokens.json"):
        return {"connected": True, "mock_mode": True}
    return {"connected": False}

@router.post("/oauth/mock/sync-gmail")
async def mock_sync():
    """Return mock Gmail data for testing"""
    mock_emails = [
        {
            "amazon_order_id": "111-1234567-1234567",
            "product": "Test Product 1",
            "qty": 2,
            "price": 49.99,
            "ship_status": "Delivered",
            "mock": True
        },
        {
            "amazon_order_id": "111-7654321-7654321",
            "product": "Test Product 2",
            "qty": 1,
            "price": 29.99,
            "ship_status": "Shipped",
            "mock": True
        }
    ]
    return {
        "emails_synced": len(mock_emails),
        "data": mock_emails,
        "mock_mode": True
    }
