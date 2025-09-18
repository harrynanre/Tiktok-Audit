from sqlalchemy.orm import Session
from models import Order
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)

class DiscrepancyEngine:
    def __init__(self, db: Session, roi_threshold: float = 0.15):
        self.db = db
        self.roi_threshold = roi_threshold
    
    def check_order(self, order: Order, matched_data: Dict[str, Any]) -> Dict[str, Any]:
        discrepancies = {}
        
        va_data = matched_data.get('va')
        amazon_data = matched_data.get('amazon', [])
        
        if not va_data:
            discrepancies['DATA_GAP'] = {
                'severity': 'high',
                'details': {'message': 'No VA sheet match found for TikTok order'}
            }
            return discrepancies
        
        if order.sale_price and va_data['selling_price']:
            if abs(order.sale_price - va_data['selling_price']) > 0.01:
                discrepancies['PRICE_MISMATCH_SALE'] = {
                    'severity': 'medium',
                    'details': {
                        'tiktok_price': order.sale_price,
                        'va_price': va_data['selling_price'],
                        'difference': abs(order.sale_price - va_data['selling_price'])
                    }
                }
        
        if amazon_data:
            total_amazon_price = sum(a['price'] for a in amazon_data if a.get('price'))
            if va_data['sourcing_price'] and total_amazon_price:
                if abs(total_amazon_price - va_data['sourcing_price']) > 0.01:
                    discrepancies['PRICE_MISMATCH_BUY'] = {
                        'severity': 'medium',
                        'details': {
                            'amazon_total': total_amazon_price,
                            'va_sourcing': va_data['sourcing_price'],
                            'difference': abs(total_amazon_price - va_data['sourcing_price'])
                        }
                    }
            
            total_amazon_qty = sum(a['qty'] for a in amazon_data if a.get('qty'))
            if order.qty and total_amazon_qty:
                if order.qty != total_amazon_qty:
                    discrepancies['QTY_MISMATCH'] = {
                        'severity': 'high',
                        'details': {
                            'tiktok_qty': order.qty,
                            'amazon_qty': total_amazon_qty,
                            'difference': abs(order.qty - total_amazon_qty)
                        }
                    }
            
            for amazon in amazon_data:
                if amazon.get('city') and amazon.get('state'):
                    if (order.city and order.city.lower() != amazon['city'].lower()) or \
                       (order.state and order.state.upper() != amazon['state'].upper()):
                        discrepancies['ADDRESS_MISMATCH'] = {
                            'severity': 'medium',
                            'details': {
                                'tiktok_address': f"{order.city}, {order.state}",
                                'amazon_address': f"{amazon['city']}, {amazon['state']}"
                            }
                        }
                        break
            
            expected_packages = len(va_data.get('amazon_order_ids', []))
            actual_packages = len(amazon_data)
            if expected_packages > actual_packages:
                discrepancies['SPLIT_SHIP_OPEN'] = {
                    'severity': 'high',
                    'details': {
                        'expected_packages': expected_packages,
                        'received_packages': actual_packages,
                        'missing': expected_packages - actual_packages
                    }
                }
        
        if not va_data.get('tracking_no'):
            discrepancies['MISSING_TRACKING'] = {
                'severity': 'low',
                'details': {'message': 'No tracking number provided'}
            }
        
        if not va_data.get('amazon_order_ids'):
            discrepancies['MISSING_AMAZON_ID'] = {
                'severity': 'high',
                'details': {'message': 'No Amazon order IDs linked'}
            }
        
        if va_data.get('net_profit') is not None:
            if va_data['net_profit'] < 0:
                discrepancies['NEGATIVE_PROFIT'] = {
                    'severity': 'high',
                    'details': {
                        'net_profit': va_data['net_profit'],
                        'message': 'Order resulted in loss'
                    }
                }
        
        if order.roi is not None and order.roi < self.roi_threshold:
            discrepancies['LOW_MARGIN'] = {
                'severity': 'medium',
                'details': {
                    'roi': order.roi,
                    'threshold': self.roi_threshold,
                    'message': f'ROI below {self.roi_threshold * 100}% threshold'
                }
            }
        
        for amazon in amazon_data:
            if amazon.get('ship_status') in ['CANCELLED', 'REFUNDED', 'RETURNED']:
                discrepancies['REFUND_OR_RETURN'] = {
                    'severity': 'high',
                    'details': {
                        'amazon_order_id': amazon['amazon_order_id'],
                        'status': amazon['ship_status']
                    }
                }
                break
        
        return discrepancies