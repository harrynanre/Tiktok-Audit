import os
import base64
import re
from datetime import datetime
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
import pickle
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from models import AmazonEmail
import logging

logger = logging.getLogger(__name__)

class GmailSync:
    def __init__(self):
        self.SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
        self.TOKEN_FILE = '/data/gmail_token.pickle'
        self.CREDENTIALS_FILE = os.getenv('GMAIL_CREDENTIALS', '/data/gmail_credentials.json')
        
    def authenticate(self) -> Credentials:
        """Authenticate with Gmail API"""
        creds = None
        
        # Load saved token
        if os.path.exists(self.TOKEN_FILE):
            with open(self.TOKEN_FILE, 'rb') as token:
                creds = pickle.load(token)
        
        # If no valid credentials, need to authenticate
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(self.CREDENTIALS_FILE):
                    raise Exception("Gmail credentials file not found. Please set up OAuth2 credentials.")
                
                flow = Flow.from_client_secrets_file(
                    self.CREDENTIALS_FILE, 
                    scopes=self.SCOPES,
                    redirect_uri='http://localhost:5001/auth/callback'
                )
                
                # For server environment, we need to handle OAuth differently
                # This would typically involve redirecting user to auth URL
                auth_url, _ = flow.authorization_url(prompt='consent')
                raise Exception(f"Please visit this URL to authorize: {auth_url}")
            
            # Save the credentials for next run
            with open(self.TOKEN_FILE, 'wb') as token:
                pickle.dump(creds, token)
        
        return creds
    
    def get_gmail_service(self):
        """Get authenticated Gmail service"""
        creds = self.authenticate()
        return build('gmail', 'v1', credentials=creds)
    
    def fetch_emails_with_labels(self, labels: List[str]) -> List[Dict[str, Any]]:
        """Fetch emails with specific labels"""
        try:
            service = self.get_gmail_service()
            emails = []
            
            for label in labels:
                try:
                    # Get label ID
                    label_response = service.users().labels().list(userId='me').execute()
                    label_id = None
                    for lbl in label_response.get('labels', []):
                        if lbl['name'] == label:
                            label_id = lbl['id']
                            break
                    
                    if not label_id:
                        logger.warning(f"Label {label} not found")
                        continue
                    
                    # Fetch messages with this label
                    results = service.users().messages().list(
                        userId='me',
                        labelIds=[label_id],
                        maxResults=100
                    ).execute()
                    
                    messages = results.get('messages', [])
                    
                    for msg in messages:
                        msg_data = service.users().messages().get(
                            userId='me', 
                            id=msg['id']
                        ).execute()
                        
                        email_data = self.parse_email(msg_data, label)
                        if email_data:
                            emails.append(email_data)
                    
                except Exception as e:
                    logger.error(f"Error fetching emails for label {label}: {str(e)}")
            
            return emails
            
        except Exception as e:
            logger.error(f"Gmail sync error: {str(e)}")
            raise
    
    def parse_email(self, msg_data: Dict, label: str) -> Dict[str, Any]:
        """Parse email message to extract Amazon order information"""
        try:
            headers = msg_data['payload'].get('headers', [])
            
            # Extract basic info
            subject = next((h['value'] for h in headers if h['name'] == 'Subject'), '')
            from_email = next((h['value'] for h in headers if h['name'] == 'From'), '')
            date_str = next((h['value'] for h in headers if h['name'] == 'Date'), '')
            
            # Get email body
            body = self.get_email_body(msg_data['payload'])
            
            # Parse Amazon order details
            amazon_order_id = self.extract_order_id(body)
            if not amazon_order_id:
                return None
            
            # Extract order details based on label type
            order_data = {
                'amazon_order_id': amazon_order_id,
                'email_label': label,
                'email_date': self.parse_date(date_str),
                'raw_content': {
                    'subject': subject,
                    'from': from_email,
                    'body_snippet': body[:500] if body else ''
                }
            }
            
            if 'AMZ-ORDERS' in label:
                order_data.update(self.parse_order_confirmation(body))
            elif 'AMZ-SHIPPED' in label:
                order_data.update(self.parse_shipment_notification(body))
                order_data['ship_status'] = 'SHIPPED'
            elif 'AMZ-DELIVERED' in label:
                order_data.update(self.parse_delivery_confirmation(body))
                order_data['ship_status'] = 'DELIVERED'
            elif 'AMZ-CANCELLED' in label:
                order_data['ship_status'] = 'CANCELLED'
            
            return order_data
            
        except Exception as e:
            logger.error(f"Error parsing email: {str(e)}")
            return None
    
    def get_email_body(self, payload: Dict) -> str:
        """Extract email body from payload"""
        body = ''
        
        if 'parts' in payload:
            for part in payload['parts']:
                if part['mimeType'] == 'text/plain':
                    data = part['body']['data']
                    body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                    break
                elif part['mimeType'] == 'text/html':
                    data = part['body']['data']
                    body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
        elif payload['body'].get('data'):
            body = base64.urlsafe_b64decode(payload['body']['data']).decode('utf-8', errors='ignore')
        
        return body
    
    def extract_order_id(self, body: str) -> str:
        """Extract Amazon order ID from email body"""
        # Amazon order IDs are typically in format: 111-1234567-1234567
        pattern = r'\b\d{3}-\d{7}-\d{7}\b'
        match = re.search(pattern, body)
        return match.group(0) if match else None
    
    def parse_order_confirmation(self, body: str) -> Dict:
        """Parse order confirmation email"""
        data = {}
        
        # Extract product name
        product_match = re.search(r'(?:Item|Product):\s*([^\n]+)', body)
        if product_match:
            data['product'] = product_match.group(1).strip()
        
        # Extract quantity
        qty_match = re.search(r'(?:Quantity|Qty):\s*(\d+)', body)
        if qty_match:
            data['qty'] = int(qty_match.group(1))
        
        # Extract price
        price_match = re.search(r'\$(\d+\.\d{2})', body)
        if price_match:
            data['price'] = float(price_match.group(1))
        
        # Extract delivery address
        address_match = re.search(r'(?:Deliver to|Ship to):\s*([^\n]+)\n([^\n]+),\s*([A-Z]{2})', body)
        if address_match:
            data['city'] = address_match.group(2).strip()
            data['state'] = address_match.group(3).strip()
        
        return data
    
    def parse_shipment_notification(self, body: str) -> Dict:
        """Parse shipment notification email"""
        data = {}
        
        # Extract ship date
        ship_date_match = re.search(r'(?:Shipped|Ship date):\s*([^\n]+)', body)
        if ship_date_match:
            data['ship_date'] = self.parse_date(ship_date_match.group(1))
        
        # Extract delivery estimate
        delivery_match = re.search(r'(?:Arriving|Delivery estimate):\s*([^\n]+)', body)
        if delivery_match:
            data['delivery_estimate'] = self.parse_date(delivery_match.group(1))
        
        return data
    
    def parse_delivery_confirmation(self, body: str) -> Dict:
        """Parse delivery confirmation email"""
        data = {}
        
        # Extract delivery date
        delivery_match = re.search(r'(?:Delivered|Delivery date):\s*([^\n]+)', body)
        if delivery_match:
            data['ship_date'] = self.parse_date(delivery_match.group(1))
        
        return data
    
    def parse_date(self, date_str: str) -> datetime:
        """Parse date string to datetime"""
        try:
            # Try common date formats
            for fmt in ['%a, %d %b %Y %H:%M:%S %z', '%Y-%m-%d', '%B %d, %Y', '%m/%d/%Y']:
                try:
                    return datetime.strptime(date_str.strip(), fmt)
                except:
                    continue
            return datetime.now()
        except:
            return datetime.now()
    
    def sync_to_database(self, db: Session, emails: List[Dict], import_log_id: int):
        """Save parsed emails to database"""
        imported_count = 0
        
        for email_data in emails:
            try:
                # Check if email already exists
                existing = db.query(AmazonEmail).filter(
                    AmazonEmail.amazon_order_id == email_data['amazon_order_id']
                ).first()
                
                if existing:
                    # Update existing record
                    for key, value in email_data.items():
                        setattr(existing, key, value)
                else:
                    # Create new record
                    amazon_email = AmazonEmail(**email_data)
                    db.add(amazon_email)
                
                imported_count += 1
                
            except Exception as e:
                logger.error(f"Error saving email to database: {str(e)}")
        
        db.commit()
        logger.info(f"Synced {imported_count} Amazon emails to database")
        
        return imported_count

# Update the sync_amazon_emails function in ingestion.py
def sync_amazon_emails_full(db: Session, import_log_id: int, gmail_labels: List[str]):
    """Full implementation of Amazon email sync"""
    try:
        from gmail_sync import GmailSync
        
        sync = GmailSync()
        emails = sync.fetch_emails_with_labels(gmail_labels)
        count = sync.sync_to_database(db, emails, import_log_id)
        
        import_log = db.query(ImportLog).filter(ImportLog.id == import_log_id).first()
        import_log.status = "completed"
        import_log.completed_at = datetime.utcnow()
        import_log.row_count = count
        db.commit()
        
        logger.info(f"Amazon email sync completed: {count} emails processed")
        
    except Exception as e:
        logger.error(f"Amazon sync failed: {str(e)}")
        import_log = db.query(ImportLog).filter(ImportLog.id == import_log_id).first()
        import_log.status = "failed"
        import_log.errors = [str(e)]
        db.commit()