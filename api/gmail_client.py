import os
import json
import base64
import re
from datetime import datetime
from typing import List, Dict, Any
import httpx
import logging
from oauth_routes import load_tokens, refresh_access_token

logger = logging.getLogger(__name__)

GMAIL_API_BASE = 'https://gmail.googleapis.com/gmail/v1'
ALLOWED_LABELS = os.getenv('GOOGLE_ALLOWED_LABELS', 'AMZ-ORDERS,AMZ-SHIPPED,AMZ-DELIVERED,AMZ-CANCELLED').split(',')

class GmailClient:
    def __init__(self):
        self.tokens = None
        self.headers = {}
        
    async def authenticate(self):
        """Load and validate tokens"""
        self.tokens = load_tokens()
        
        if not self.tokens:
            raise Exception("No Gmail tokens found. Please connect Gmail first.")
        
        # Check if token needs refresh
        if 'saved_at' in self.tokens and 'expires_in' in self.tokens:
            from datetime import datetime, timedelta
            saved_at = datetime.fromisoformat(self.tokens['saved_at'])
            expires_at = saved_at + timedelta(seconds=self.tokens['expires_in'])
            
            if datetime.utcnow() > expires_at:
                logger.info("Access token expired, refreshing...")
                if 'refresh_token' in self.tokens:
                    new_tokens = await refresh_access_token(self.tokens['refresh_token'])
                    if new_tokens:
                        self.tokens = new_tokens
                    else:
                        raise Exception("Failed to refresh access token")
                else:
                    raise Exception("No refresh token available")
        
        self.headers = {
            'Authorization': f"Bearer {self.tokens['access_token']}",
            'Accept': 'application/json'
        }
    
    async def get_label_ids(self, label_names: List[str]) -> List[str]:
        """Get label IDs from label names"""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{GMAIL_API_BASE}/users/me/labels",
                headers=self.headers
            )
            
            if response.status_code != 200:
                logger.error(f"Failed to get labels: {response.text}")
                return []
            
            labels = response.json().get('labels', [])
            label_ids = []
            
            for label_name in label_names:
                for label in labels:
                    if label['name'] == label_name:
                        label_ids.append(label['id'])
                        logger.info(f"Found label: {label_name} -> {label['id']}")
                        break
            
            return label_ids
    
    async def list_messages(self, label_ids: List[str], max_results: int = 100) -> List[Dict]:
        """List messages with specific labels"""
        if not label_ids:
            return []
        
        query_params = {
            'maxResults': max_results,
            'labelIds': label_ids
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{GMAIL_API_BASE}/users/me/messages",
                headers=self.headers,
                params=query_params
            )
            
            if response.status_code != 200:
                logger.error(f"Failed to list messages: {response.text}")
                return []
            
            return response.json().get('messages', [])
    
    async def get_message(self, message_id: str) -> Dict:
        """Get full message content"""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{GMAIL_API_BASE}/users/me/messages/{message_id}",
                headers=self.headers
            )
            
            if response.status_code != 200:
                logger.error(f"Failed to get message {message_id}: {response.text}")
                return None
            
            return response.json()
    
    def parse_message(self, message: Dict, label: str) -> Dict[str, Any]:
        """Parse Gmail message to extract Amazon order data"""
        try:
            headers = {}
            payload = message.get('payload', {})
            
            # Extract headers
            for header in payload.get('headers', []):
                name = header['name'].lower()
                if name in ['subject', 'from', 'date']:
                    headers[name] = header['value']
            
            # Extract body
            body = self.extract_body(payload)
            
            # Parse Amazon order details
            order_data = {
                'email_label': label,
                'email_date': headers.get('date'),
                'subject': headers.get('subject'),
                'from': headers.get('from'),
                'raw_body': body[:1000]  # First 1000 chars for storage
            }
            
            # Extract Amazon order ID (format: 111-1234567-1234567)
            order_id_match = re.search(r'\b\d{3}-\d{7}-\d{7}\b', body)
            if order_id_match:
                order_data['amazon_order_id'] = order_id_match.group()
            
            # Extract product info
            product_match = re.search(r'(?:Item|Product):\s*([^\n]+)', body)
            if product_match:
                order_data['product'] = product_match.group(1).strip()
            
            # Extract quantity
            qty_match = re.search(r'(?:Quantity|Qty):\s*(\d+)', body)
            if qty_match:
                order_data['qty'] = int(qty_match.group(1))
            
            # Extract price
            price_match = re.search(r'\$(\d+\.\d{2})', body)
            if price_match:
                order_data['price'] = float(price_match.group(1))
            
            # Extract shipping address
            address_match = re.search(r'(?:Ship to|Deliver to):\s*([^\n]+)\n([^\n]+),\s*([A-Z]{2})', body)
            if address_match:
                order_data['city'] = address_match.group(2).strip()
                order_data['state'] = address_match.group(3).strip()
            
            # Set status based on label
            if 'AMZ-DELIVERED' in label:
                order_data['ship_status'] = 'DELIVERED'
            elif 'AMZ-SHIPPED' in label:
                order_data['ship_status'] = 'SHIPPED'
            elif 'AMZ-CANCELLED' in label:
                order_data['ship_status'] = 'CANCELLED'
            else:
                order_data['ship_status'] = 'ORDERED'
            
            return order_data
            
        except Exception as e:
            logger.error(f"Failed to parse message: {str(e)}")
            return None
    
    def extract_body(self, payload: Dict) -> str:
        """Extract text body from message payload"""
        body = ''
        
        if 'parts' in payload:
            for part in payload['parts']:
                if part['mimeType'] == 'text/plain':
                    data = part.get('body', {}).get('data', '')
                    if data:
                        body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                        break
                elif part['mimeType'] == 'text/html' and not body:
                    data = part.get('body', {}).get('data', '')
                    if data:
                        html = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                        # Simple HTML stripping
                        body = re.sub(r'<[^>]+>', '', html)
        elif payload.get('body', {}).get('data'):
            data = payload['body']['data']
            body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
        
        return body
    
    async def fetch_amazon_emails(self) -> List[Dict]:
        """Fetch and parse Amazon emails from Gmail"""
        try:
            await self.authenticate()
            
            # Get label IDs
            label_ids = await self.get_label_ids(ALLOWED_LABELS)
            if not label_ids:
                logger.warning("No matching labels found")
                return []
            
            # List messages
            messages = await self.list_messages(label_ids)
            logger.info(f"Found {len(messages)} messages with labels")
            
            # Fetch and parse each message
            parsed_emails = []
            for msg_ref in messages[:50]:  # Limit to 50 for performance
                message = await self.get_message(msg_ref['id'])
                if message:
                    # Determine which label this message has
                    message_labels = message.get('labelIds', [])
                    matching_label = None
                    for label_id in label_ids:
                        if label_id in message_labels:
                            matching_label = label_id
                            break
                    
                    parsed = self.parse_message(message, matching_label or 'UNKNOWN')
                    if parsed and parsed.get('amazon_order_id'):
                        parsed_emails.append(parsed)
            
            logger.info(f"Successfully parsed {len(parsed_emails)} Amazon emails")
            return parsed_emails
            
        except Exception as e:
            logger.error(f"Failed to fetch Amazon emails: {str(e)}")
            raise