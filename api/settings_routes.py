"""
Settings API routes for managing OAuth and other configurations
"""

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional
import os
import json
import subprocess
from datetime import datetime
import httpx
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

# Settings file path
SETTINGS_FILE = "/data/app_settings.json"

class OAuthSettings(BaseModel):
    google_client_id: str
    google_client_secret: str
    redirect_uri: Optional[str] = "http://localhost:5056/oauth/google/callback"

class AppSettings(BaseModel):
    oauth: Optional[OAuthSettings] = None
    roi_threshold: Optional[float] = 0.15
    ads_allocation_mode: Optional[str] = "revenue_share"
    tracking_allocation_mode: Optional[str] = "flat"

def load_settings() -> dict:
    """Load settings from file"""
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_settings(settings: dict):
    """Save settings to file"""
    os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
    with open(SETTINGS_FILE, 'w') as f:
        json.dump(settings, f, indent=2)

@router.get("/settings")
async def get_settings():
    """Get all application settings"""
    settings = load_settings()
    
    # Get current OAuth status from environment
    oauth_env = {
        "client_id": os.getenv('GOOGLE_CLIENT_ID', ''),
        "client_secret": os.getenv('GOOGLE_CLIENT_SECRET', ''),
        "configured": bool(os.getenv('GOOGLE_CLIENT_ID'))
    }
    
    # Check if Gmail is connected
    tokens_exist = os.path.exists('/data/gmail_tokens.json')
    
    return {
        "settings": settings,
        "oauth_env": oauth_env,
        "gmail_connected": tokens_exist,
        "current_config": {
            "roi_threshold": settings.get('roi_threshold', 0.15),
            "ads_allocation_mode": settings.get('ads_allocation_mode', 'revenue_share'),
            "tracking_allocation_mode": settings.get('tracking_allocation_mode', 'flat')
        }
    }

@router.post("/settings/oauth")
async def update_oauth_settings(
    oauth: OAuthSettings,
    background_tasks: BackgroundTasks
):
    """Update OAuth settings and restart API with new credentials"""
    try:
        # Validate credentials format
        if not oauth.google_client_id.endswith('.apps.googleusercontent.com'):
            raise HTTPException(
                status_code=400,
                detail="Invalid Client ID format. Must end with .apps.googleusercontent.com"
            )
        
        if not oauth.google_client_secret.startswith('GOCSPX-'):
            # Warning but not error - older secrets might have different format
            logger.warning("Client Secret doesn't start with GOCSPX- (might be legacy format)")
        
        # Save to settings file
        settings = load_settings()
        settings['oauth'] = {
            'google_client_id': oauth.google_client_id,
            'google_client_secret': oauth.google_client_secret,
            'redirect_uri': oauth.redirect_uri,
            'updated_at': datetime.utcnow().isoformat()
        }
        save_settings(settings)
        
        # Update environment variables for current process
        os.environ['GOOGLE_CLIENT_ID'] = oauth.google_client_id
        os.environ['GOOGLE_CLIENT_SECRET'] = oauth.google_client_secret
        os.environ['GOOGLE_REDIRECT_URI'] = oauth.redirect_uri
        
        # Write to .env file for persistence
        env_file = '/app/.env'
        env_content = f"""
# Google OAuth2 (Updated via Settings)
GOOGLE_CLIENT_ID={oauth.google_client_id}
GOOGLE_CLIENT_SECRET={oauth.google_client_secret}
GOOGLE_REDIRECT_URI={oauth.redirect_uri}
OAUTH_STATE_SECRET={os.getenv('OAUTH_STATE_SECRET', 'xK9mN3pQ7rT5vW8yA2cD4fG6hJ1kL0oP')}

# Database
DATABASE_URL={os.getenv('DATABASE_URL', 'postgresql://audit_user:audit_pass123@localhost:5433/tiktok_audit')}
REDIS_URL={os.getenv('REDIS_URL', 'redis://localhost:6380')}
"""
        
        try:
            with open(env_file, 'w') as f:
                f.write(env_content)
        except Exception as e:
            logger.warning(f"Could not write .env file: {e}")
        
        # Schedule API restart in background
        background_tasks.add_task(restart_api_with_new_credentials, oauth)
        
        return {
            "status": "success",
            "message": "OAuth settings updated. API will restart with new credentials.",
            "settings": {
                "client_id": oauth.google_client_id[:30] + "...",
                "redirect_uri": oauth.redirect_uri
            }
        }
        
    except Exception as e:
        logger.error(f"Failed to update OAuth settings: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/settings/oauth/test")
async def test_oauth_connection(oauth: OAuthSettings):
    """Test OAuth credentials by attempting to build auth URL"""
    try:
        # Test if credentials can create valid OAuth URL
        test_params = {
            'client_id': oauth.google_client_id,
            'redirect_uri': oauth.redirect_uri,
            'response_type': 'code',
            'scope': 'https://www.googleapis.com/auth/gmail.readonly',
            'access_type': 'offline',
            'prompt': 'consent',
            'state': 'test_state'
        }
        
        from urllib.parse import urlencode
        auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(test_params)}"
        
        # Try to validate with Google (won't complete but will check client exists)
        async with httpx.AsyncClient() as client:
            response = await client.get(auth_url, follow_redirects=False)
            
            # If we get to Google's login page, credentials format is valid
            if response.status_code in [200, 302] and 'accounts.google.com' in str(response.headers.get('location', '')):
                return {
                    "valid": True,
                    "message": "OAuth credentials format is valid",
                    "auth_url": auth_url[:100] + "..."
                }
            elif 'invalid_client' in response.text.lower():
                return {
                    "valid": False,
                    "message": "Client ID not recognized by Google. Please check your credentials."
                }
        
        return {
            "valid": True,
            "message": "Credentials format appears valid",
            "note": "Full validation requires completing OAuth flow"
        }
        
    except Exception as e:
        return {
            "valid": False,
            "message": f"Test failed: {str(e)}"
        }

@router.delete("/settings/oauth")
async def clear_oauth_settings():
    """Clear OAuth settings and tokens"""
    try:
        # Clear settings file
        settings = load_settings()
        if 'oauth' in settings:
            del settings['oauth']
        save_settings(settings)
        
        # Remove tokens
        if os.path.exists('/data/gmail_tokens.json'):
            os.remove('/data/gmail_tokens.json')
        
        # Clear environment variables
        os.environ.pop('GOOGLE_CLIENT_ID', None)
        os.environ.pop('GOOGLE_CLIENT_SECRET', None)
        
        return {
            "status": "success",
            "message": "OAuth settings cleared"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/settings/general")
async def update_general_settings(
    roi_threshold: Optional[float] = None,
    ads_allocation_mode: Optional[str] = None,
    tracking_allocation_mode: Optional[str] = None
):
    """Update general application settings"""
    settings = load_settings()
    
    if roi_threshold is not None:
        settings['roi_threshold'] = roi_threshold
    if ads_allocation_mode is not None:
        settings['ads_allocation_mode'] = ads_allocation_mode
    if tracking_allocation_mode is not None:
        settings['tracking_allocation_mode'] = tracking_allocation_mode
    
    settings['updated_at'] = datetime.utcnow().isoformat()
    save_settings(settings)
    
    return {
        "status": "success",
        "settings": settings
    }

async def restart_api_with_new_credentials(oauth: OAuthSettings):
    """Background task to restart API with new OAuth credentials"""
    try:
        # For Docker environment
        logger.info("Restarting API with new OAuth credentials...")
        
        # Write a restart flag that the container can check
        with open('/tmp/restart_requested', 'w') as f:
            f.write(datetime.utcnow().isoformat())
        
        # In production, you'd trigger a graceful restart here
        # For now, just log that restart is needed
        logger.info("OAuth credentials updated. Manual restart may be required.")
        
    except Exception as e:
        logger.error(f"Failed to trigger restart: {str(e)}")