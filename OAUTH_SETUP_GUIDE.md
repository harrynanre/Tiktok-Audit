# 🔧 Google OAuth Setup Guide - Fix "invalid_client" Error

## Problem
The client ID `592048886121-i6o83tosagnqal3fjtqtjsd3c1651tb08.apps.googleusercontent.com` is not recognized by Google.

## Solution Steps

### 1. Create New OAuth Credentials in Google Cloud Console

1. **Go to Google Cloud Console**
   - Visit: https://console.cloud.google.com/
   - Create a new project or select existing one

2. **Enable Gmail API**
   - Go to: https://console.cloud.google.com/apis/library
   - Search for "Gmail API"
   - Click on it and press "ENABLE"

3. **Configure OAuth Consent Screen** (REQUIRED!)
   - Go to: https://console.cloud.google.com/apis/credentials/consent
   - Choose "External" user type
   - Fill in:
     - App name: "TikTok Audit App"
     - User support email: (your email)
     - Developer contact: (your email)
   - Add scopes: 
     - `../auth/gmail.readonly`
   - Add test users: (your Gmail address)
   - Save and continue

4. **Create OAuth 2.0 Client ID**
   - Go to: https://console.cloud.google.com/apis/credentials
   - Click "+ CREATE CREDENTIALS" → "OAuth client ID"
   - Application type: "Web application"
   - Name: "TikTok Audit App"
   - Authorized redirect URIs - ADD ALL:
     ```
     http://localhost:5056/oauth/google/callback
     http://localhost:5001/oauth/callback
     https://automobile-meanwhile-rhode-porcelain.trycloudflare.com/api/oauth/google/callback
     ```
   - Click "CREATE"

5. **Copy Your New Credentials**
   - You'll get:
     - Client ID: (something like: 123456789-xxxxx.apps.googleusercontent.com)
     - Client Secret: (GOCSPX-xxxxxxxxxxxxx)

### 2. Update Application with New Credentials

Save these commands to update your app:

```bash
# Update .env file
cat > /home/harry/donny-orchestrate-ui/tiktok-audit-app/.env << 'EOF'
# Database
DATABASE_URL=postgresql://audit_user:audit_pass123@localhost:5432/tiktok_audit

# Redis
REDIS_URL=redis://localhost:6379

# JWT Secret
JWT_SECRET=tiktok_audit_jwt_secret_2025_secure_key
OAUTH_STATE_SECRET=xK9mN3pQ7rT5vW8yA2cD4fG6hJ1kL0oP

# Google OAuth2 - REPLACE WITH YOUR NEW CREDENTIALS
GOOGLE_CLIENT_ID=YOUR_NEW_CLIENT_ID_HERE.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=YOUR_NEW_CLIENT_SECRET_HERE
GOOGLE_REDIRECT_URI=http://localhost:5056/oauth/google/callback
GOOGLE_ALLOWED_LABELS=AMZ-ORDERS,AMZ-SHIPPED,AMZ-DELIVERED,AMZ-CANCELLED

# App URLs
APP_BASE_URL=http://localhost:5001
API_BASE_URL=http://localhost:5056

# Settings
ROI_THRESHOLD=0.15
ADS_ALLOCATION_MODE=revenue_share
TRACKING_ALLOCATION_MODE=flat
EOF

# Restart API with new credentials
docker rm -f tiktok-audit-app-api-1
docker run -d --name tiktok-audit-app-api-1 \
  --network host \
  -e DATABASE_URL="postgresql://audit_user:audit_pass123@localhost:5433/tiktok_audit" \
  -e REDIS_URL="redis://localhost:6380" \
  -e GOOGLE_CLIENT_ID="YOUR_NEW_CLIENT_ID_HERE.apps.googleusercontent.com" \
  -e GOOGLE_CLIENT_SECRET="YOUR_NEW_CLIENT_SECRET_HERE" \
  -e GOOGLE_REDIRECT_URI="http://localhost:5056/oauth/google/callback" \
  -e OAUTH_STATE_SECRET="xK9mN3pQ7rT5vW8yA2cD4fG6hJ1kL0oP" \
  -v /home/harry/donny-orchestrate-ui/tiktok-audit-app/api:/app \
  -v /home/harry/donny-orchestrate-ui/tiktok-audit-app/data:/data \
  tiktok-audit-app-api uvicorn main:app --host 0.0.0.0 --port 5056
```

### 3. Test Your New Setup

```bash
# Check configuration
curl http://localhost:5056/oauth/google/debug | jq

# Start OAuth flow
curl http://localhost:5056/oauth/google/start
```

## Common Issues & Fixes

### Error: "Access blocked: This app's request is invalid"
- Make sure OAuth consent screen is configured
- Add your email as a test user

### Error: "redirect_uri_mismatch"
- Add the EXACT redirect URI to Google Console
- Must match character-for-character including http/https

### Error: "invalid_client"
- Client ID doesn't exist
- OAuth consent screen not configured
- Project might be disabled

## Quick Diagnostic Script

```bash
# Run this to check your setup
curl -s http://localhost:5056/oauth/google/debug | python3 -c "
import json, sys
data = json.load(sys.stdin)
print('Current Client ID:', data['using']['client_id'])
print('Ready:', data['ready'])
if not data['ready']:
    print('Missing:', data['config_status'])
"
```