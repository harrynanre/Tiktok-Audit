from fastapi import APIRouter, Request, HTTPException, Depends
from fastapi.responses import RedirectResponse, JSONResponse
from sqlalchemy.orm import Session
from database import get_db
import os
import hmac
import hashlib
import base64
import json
import httpx
from datetime import datetime, timedelta
from urllib.parse import urlencode
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

# OAuth configuration
GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID', '')
GOOGLE_CLIENT_SECRET = os.getenv('GOOGLE_CLIENT_SECRET', '')
GOOGLE_REDIRECT_URI = os.getenv('GOOGLE_REDIRECT_URI', 'http://localhost:5056/oauth/google/callback')
OAUTH_STATE_SECRET = os.getenv('OAUTH_STATE_SECRET', 'default-secret-change-in-production')
APP_BASE_URL = os.getenv('APP_BASE_URL', 'http://localhost:5001')

# Google OAuth endpoints
GOOGLE_AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
GOOGLE_TOKEN_URL = 'https://oauth2.googleapis.com/token'
GOOGLE_SCOPE = 'https://www.googleapis.com/auth/gmail.readonly'

# Token storage (in production, use database)
TOKEN_FILE = '/data/gmail_tokens.json'

def generate_state():
    """Generate secure state parameter for OAuth"""
    timestamp = str(datetime.utcnow().timestamp())
    message = f"oauth-state-{timestamp}".encode()
    signature = hmac.new(
        OAUTH_STATE_SECRET.encode(),
        message,
        hashlib.sha256
    ).digest()
    state = base64.urlsafe_b64encode(signature[:16] + message).decode().rstrip('=')
    return state

def verify_state(state):
    """Verify OAuth state parameter"""
    try:
        decoded = base64.urlsafe_b64decode(state + '==')
        signature = decoded[:16]
        message = decoded[16:]
        
        expected_signature = hmac.new(
            OAUTH_STATE_SECRET.encode(),
            message,
            hashlib.sha256
        ).digest()[:16]
        
        if not hmac.compare_digest(signature, expected_signature):
            return False
        
        # Check timestamp (valid for 10 minutes)
        timestamp_str = message.decode().split('-')[-1]
        timestamp = float(timestamp_str)
        if datetime.utcnow().timestamp() - timestamp > 600:
            return False
            
        return True
    except Exception as e:
        logger.error(f"State verification failed: {str(e)}")
        return False

def save_tokens(tokens):
    """Save tokens to file (use database in production)"""
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    tokens['saved_at'] = datetime.utcnow().isoformat()
    with open(TOKEN_FILE, 'w') as f:
        json.dump(tokens, f, indent=2)

def load_tokens():
    """Load tokens from file"""
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, 'r') as f:
            return json.load(f)
    return None

async def refresh_access_token(refresh_token):
    """Refresh expired access token"""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                'client_id': GOOGLE_CLIENT_ID,
                'client_secret': GOOGLE_CLIENT_SECRET,
                'refresh_token': refresh_token,
                'grant_type': 'refresh_token'
            }
        )
        
        if response.status_code == 200:
            new_tokens = response.json()
            # Keep the refresh token if not returned
            if 'refresh_token' not in new_tokens:
                new_tokens['refresh_token'] = refresh_token
            save_tokens(new_tokens)
            return new_tokens
        else:
            logger.error(f"Token refresh failed: {response.text}")
            return None

@router.get("/oauth/google/start")
async def oauth_start():
    """Initiate Google OAuth flow with v2 endpoint"""
    # Validate required configuration
    missing_config = []
    if not GOOGLE_CLIENT_ID:
        missing_config.append('client_id')
    if not GOOGLE_CLIENT_SECRET:
        missing_config.append('client_secret')
    if not OAUTH_STATE_SECRET or OAUTH_STATE_SECRET == 'default-secret-change-in-production':
        missing_config.append('state_secret')
    
    if missing_config:
        return JSONResponse(
            status_code=400,
            content={
                "error": "oauth_config_missing",
                "missing": missing_config
            }
        )
    
    # Generate HMAC-signed state
    state = generate_state()
    
    # Build OAuth URL with exact v2 parameters
    params = {
        'client_id': GOOGLE_CLIENT_ID,
        'redirect_uri': GOOGLE_REDIRECT_URI,  # Fixed to localhost:5056
        'response_type': 'code',
        'scope': GOOGLE_SCOPE,
        'access_type': 'offline',
        'prompt': 'consent',
        'include_granted_scopes': 'true',
        'state': state
    }
    
    # Build the full auth URL
    auth_url = f"{GOOGLE_AUTH_URL}?{urlencode(params)}"
    
    logger.info(f"OAuth redirect initiated to: {GOOGLE_AUTH_URL}")
    return RedirectResponse(url=auth_url, status_code=302)

@router.get("/oauth/google/callback")
async def oauth_callback(code: str = None, state: str = None, error: str = None):
    """Handle Google OAuth callback"""
    
    # Check for errors
    if error:
        logger.error(f"OAuth error: {error}")
        return RedirectResponse(
            url=f"{APP_BASE_URL}/settings?error=oauth_failed",
            status_code=302
        )
    
    # Verify state
    if not state or not verify_state(state):
        raise HTTPException(status_code=400, detail="Invalid state parameter")
    
    if not code:
        raise HTTPException(status_code=400, detail="No authorization code received")
    
    # Exchange code for tokens
    async with httpx.AsyncClient() as client:
        response = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                'code': code,
                'client_id': GOOGLE_CLIENT_ID,
                'client_secret': GOOGLE_CLIENT_SECRET,
                'redirect_uri': GOOGLE_REDIRECT_URI,
                'grant_type': 'authorization_code'
            }
        )
        
        if response.status_code != 200:
            logger.error(f"Token exchange failed: {response.text}")
            return RedirectResponse(
                url=f"{APP_BASE_URL}/settings?error=token_exchange_failed",
                status_code=302
            )
        
        tokens = response.json()
        save_tokens(tokens)
        
        # Redirect back to UI with success
        return RedirectResponse(
            url=f"{APP_BASE_URL}/upload?connected=true",
            status_code=302
        )

@router.get("/oauth/google/debug")
async def oauth_debug():
    """Debug endpoint to show OAuth configuration and built URL"""
    # Check configuration
    config_status = {
        'client_id': GOOGLE_CLIENT_ID if GOOGLE_CLIENT_ID else None,
        'client_secret': 'configured' if GOOGLE_CLIENT_SECRET else None,
        'redirect_uri': GOOGLE_REDIRECT_URI,
        'state_secret': 'configured' if OAUTH_STATE_SECRET != 'default-secret-change-in-production' else 'using_default'
    }
    
    # Generate sample state for debugging
    sample_state = generate_state() if OAUTH_STATE_SECRET else 'state_secret_missing'
    
    # Build the auth URL
    params = {
        'client_id': GOOGLE_CLIENT_ID or 'MISSING_CLIENT_ID',
        'redirect_uri': GOOGLE_REDIRECT_URI,
        'response_type': 'code',
        'scope': GOOGLE_SCOPE,
        'access_type': 'offline',
        'prompt': 'consent',
        'include_granted_scopes': 'true',
        'state': sample_state
    }
    
    auth_url = f"{GOOGLE_AUTH_URL}?{urlencode(params)}"
    
    # Mask sensitive values for display
    masked_client_id = GOOGLE_CLIENT_ID[:30] + '...apps.googleusercontent.com' if GOOGLE_CLIENT_ID and len(GOOGLE_CLIENT_ID) > 30 else GOOGLE_CLIENT_ID
    
    return {
        "auth_url": auth_url,
        "using": {
            "client_id": masked_client_id,
            "redirect_uri": GOOGLE_REDIRECT_URI,
            "scope": GOOGLE_SCOPE,
            "auth_endpoint": GOOGLE_AUTH_URL,
            "include_granted_scopes": True,
            "access_type": "offline",
            "prompt": "consent"
        },
        "config_status": config_status,
        "ready": all([
            bool(GOOGLE_CLIENT_ID),
            bool(GOOGLE_CLIENT_SECRET),
            OAUTH_STATE_SECRET != 'default-secret-change-in-production'
        ])
    }

@router.get("/oauth/google/status")
async def oauth_status():
    """Check OAuth connection status"""
    tokens = load_tokens()
    
    if not tokens:
        return {"connected": False}
    
    # Check if token needs refresh
    if 'expires_in' in tokens and 'saved_at' in tokens:
        saved_at = datetime.fromisoformat(tokens['saved_at'])
        expires_at = saved_at + timedelta(seconds=tokens['expires_in'])
        
        if datetime.utcnow() > expires_at:
            # Try to refresh
            if 'refresh_token' in tokens:
                new_tokens = await refresh_access_token(tokens['refresh_token'])
                if new_tokens:
                    return {"connected": True, "refreshed": True}
                else:
                    return {"connected": False, "error": "token_refresh_failed"}
            else:
                return {"connected": False, "error": "no_refresh_token"}
    
    return {"connected": True}

@router.post("/oauth/google/disconnect")
async def oauth_disconnect():
    """Disconnect Gmail (delete stored tokens)"""
    if os.path.exists(TOKEN_FILE):
        os.remove(TOKEN_FILE)
    return {"ok": True, "message": "Gmail disconnected"}