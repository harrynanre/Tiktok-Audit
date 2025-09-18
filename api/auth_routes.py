from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse, HTMLResponse
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
import pickle
import os
import json

router = APIRouter()

SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
CREDENTIALS_FILE = os.getenv('GMAIL_CREDENTIALS', '/data/gmail_credentials.json')
TOKEN_FILE = '/data/gmail_token.pickle'

@router.get("/auth/gmail")
async def gmail_auth():
    """Initiate Gmail OAuth flow"""
    if not os.path.exists(CREDENTIALS_FILE):
        return HTMLResponse("""
        <html>
        <body style="font-family: Arial; padding: 40px;">
        <h2>Gmail Setup Required</h2>
        <p>To sync Amazon emails, you need to:</p>
        <ol>
            <li>Go to <a href="https://console.cloud.google.com" target="_blank">Google Cloud Console</a></li>
            <li>Create a project and enable Gmail API</li>
            <li>Create OAuth 2.0 credentials</li>
            <li>Download the credentials JSON file</li>
            <li>Save it as <code>gmail_credentials.json</code> in the <code>data</code> folder</li>
        </ol>
        <p>Detailed instructions are in the GMAIL_SETUP.md file.</p>
        <a href="/">Back to App</a>
        </body>
        </html>
        """)
    
    flow = Flow.from_client_secrets_file(
        CREDENTIALS_FILE,
        scopes=SCOPES,
        redirect_uri=f"{os.getenv('APP_URL', 'http://localhost:5001')}/api/auth/callback"
    )
    
    auth_url, state = flow.authorization_url(
        prompt='consent',
        access_type='offline'
    )
    
    # Store state in session or temporary storage
    with open('/tmp/gmail_auth_state.txt', 'w') as f:
        f.write(state)
    
    return RedirectResponse(auth_url)

@router.get("/auth/callback")
async def gmail_callback(request: Request):
    """Handle OAuth callback"""
    try:
        # Get authorization code from query params
        code = request.query_params.get('code')
        if not code:
            raise HTTPException(status_code=400, detail="No authorization code received")
        
        # Load state
        with open('/tmp/gmail_auth_state.txt', 'r') as f:
            state = f.read()
        
        flow = Flow.from_client_secrets_file(
            CREDENTIALS_FILE,
            scopes=SCOPES,
            redirect_uri=f"{os.getenv('APP_URL', 'http://localhost:5001')}/api/auth/callback",
            state=state
        )
        
        # Exchange code for token
        flow.fetch_token(code=code)
        
        # Save credentials
        creds = flow.credentials
        with open(TOKEN_FILE, 'wb') as token:
            pickle.dump(creds, token)
        
        return HTMLResponse("""
        <html>
        <body style="font-family: Arial; padding: 40px; text-align: center;">
        <h2 style="color: green;">✓ Gmail Successfully Connected!</h2>
        <p>You can now sync Amazon emails from your Gmail account.</p>
        <p>Make sure you have labeled your Amazon emails with:</p>
        <ul style="text-align: left; display: inline-block;">
            <li>AMZ-ORDERS</li>
            <li>AMZ-SHIPPED</li>
            <li>AMZ-DELIVERED</li>
            <li>AMZ-CANCELLED</li>
        </ul>
        <br><br>
        <a href="/" style="padding: 10px 20px; background: #1890ff; color: white; text-decoration: none; border-radius: 5px;">
            Return to App
        </a>
        </body>
        </html>
        """)
        
    except Exception as e:
        return HTMLResponse(f"""
        <html>
        <body style="font-family: Arial; padding: 40px;">
        <h2 style="color: red;">Gmail Connection Failed</h2>
        <p>Error: {str(e)}</p>
        <a href="/api/auth/gmail">Try Again</a>
        </body>
        </html>
        """)

@router.get("/auth/status")
async def gmail_status():
    """Check Gmail authentication status"""
    if os.path.exists(TOKEN_FILE):
        try:
            with open(TOKEN_FILE, 'rb') as token:
                creds = pickle.load(token)
                return {
                    "authenticated": True,
                    "valid": creds.valid if hasattr(creds, 'valid') else False,
                    "expired": creds.expired if hasattr(creds, 'expired') else False
                }
        except:
            return {"authenticated": False, "error": "Invalid token file"}
    
    return {"authenticated": False}