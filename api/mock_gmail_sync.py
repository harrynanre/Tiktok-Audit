"""
Mock Gmail sync for testing without OAuth setup
This simulates Amazon email data for demonstration
"""

from datetime import datetime, timedelta
import random
from sqlalchemy.orm import Session
from models import AmazonEmail, ImportLog
import logging

logger = logging.getLogger(__name__)

def sync_mock_amazon_emails(db: Session, import_log_id: int):
    """Create mock Amazon email data for testing"""
    try:
        # Sample Amazon order IDs that match our test TikTok orders
        mock_emails = [
            # Orders for TK001 (split shipment)
            {
                'amazon_order_id': 'AMZ001',
                'product': 'Widget A - Part 1',
                'qty': 1,
                'price': 10.00,
                'city': 'New York',
                'state': 'NY',
                'ship_status': 'DELIVERED',
                'ship_date': datetime.now() - timedelta(days=5),
                'delivery_estimate': datetime.now() - timedelta(days=3),
                'email_label': 'AMZ-DELIVERED'
            },
            {
                'amazon_order_id': 'AMZ002',
                'product': 'Widget A - Part 2',
                'qty': 1,
                'price': 10.00,
                'city': 'New York',
                'state': 'NY',
                'ship_status': 'DELIVERED',
                'ship_date': datetime.now() - timedelta(days=5),
                'delivery_estimate': datetime.now() - timedelta(days=3),
                'email_label': 'AMZ-DELIVERED'
            },
            # Order for TK002
            {
                'amazon_order_id': 'AMZ003',
                'product': 'Widget B',
                'qty': 1,
                'price': 12.00,
                'city': 'Los Angeles',
                'state': 'CA',
                'ship_status': 'SHIPPED',
                'ship_date': datetime.now() - timedelta(days=2),
                'delivery_estimate': datetime.now() + timedelta(days=2),
                'email_label': 'AMZ-SHIPPED'
            },
            # Orders for TK003 (split into 3)
            {
                'amazon_order_id': 'AMZ004',
                'product': 'Widget C - Part 1',
                'qty': 1,
                'price': 11.67,
                'city': 'Chicago',
                'state': 'IL',
                'ship_status': 'DELIVERED',
                'ship_date': datetime.now() - timedelta(days=4),
                'delivery_estimate': datetime.now() - timedelta(days=2),
                'email_label': 'AMZ-DELIVERED'
            },
            {
                'amazon_order_id': 'AMZ005',
                'product': 'Widget C - Part 2',
                'qty': 1,
                'price': 11.67,
                'city': 'Chicago',
                'state': 'IL',
                'ship_status': 'DELIVERED',
                'ship_date': datetime.now() - timedelta(days=4),
                'delivery_estimate': datetime.now() - timedelta(days=2),
                'email_label': 'AMZ-DELIVERED'
            },
            {
                'amazon_order_id': 'AMZ006',
                'product': 'Widget C - Part 3',
                'qty': 1,
                'price': 11.66,
                'city': 'Chicago',
                'state': 'IL',
                'ship_status': 'SHIPPED',
                'ship_date': datetime.now() - timedelta(days=1),
                'delivery_estimate': datetime.now() + timedelta(days=3),
                'email_label': 'AMZ-SHIPPED'
            },
            # Order for TK004
            {
                'amazon_order_id': 'AMZ007',
                'product': 'Widget D',
                'qty': 1,
                'price': 15.00,
                'city': 'Houston',
                'state': 'TX',
                'ship_status': 'DELIVERED',
                'ship_date': datetime.now() - timedelta(days=3),
                'delivery_estimate': datetime.now() - timedelta(days=1),
                'email_label': 'AMZ-DELIVERED'
            },
            # One cancelled order to demonstrate REFUND_OR_RETURN flag
            {
                'amazon_order_id': 'AMZ008',
                'product': 'Widget E',
                'qty': 1,
                'price': 25.00,
                'city': 'Phoenix',
                'state': 'AZ',
                'ship_status': 'CANCELLED',
                'ship_date': None,
                'delivery_estimate': None,
                'email_label': 'AMZ-CANCELLED'
            }
        ]
        
        imported_count = 0
        for email_data in mock_emails:
            # Check if already exists
            existing = db.query(AmazonEmail).filter(
                AmazonEmail.amazon_order_id == email_data['amazon_order_id']
            ).first()
            
            if not existing:
                email_data['email_date'] = datetime.now()
                email_data['raw_content'] = {
                    'subject': f"Amazon Order {email_data['amazon_order_id']}",
                    'from': 'auto-confirm@amazon.com',
                    'body_snippet': f"Your order {email_data['amazon_order_id']} has been {email_data['ship_status'].lower()}"
                }
                
                amazon_email = AmazonEmail(**email_data)
                db.add(amazon_email)
                imported_count += 1
        
        db.commit()
        
        # Update import log
        import_log = db.query(ImportLog).filter(ImportLog.id == import_log_id).first()
        import_log.status = "completed"
        import_log.completed_at = datetime.now()
        import_log.row_count = imported_count
        db.commit()
        
        logger.info(f"Mock Amazon sync completed: {imported_count} emails created")
        
    except Exception as e:
        logger.error(f"Mock sync failed: {str(e)}")
        import_log = db.query(ImportLog).filter(ImportLog.id == import_log_id).first()
        import_log.status = "failed"
        import_log.errors = [str(e)]
        db.commit()