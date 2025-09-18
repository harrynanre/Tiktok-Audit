from sqlalchemy.orm import Session
from models import Order, VASheetData, AmazonEmail
from typing import Dict, Any, List
import logging

logger = logging.getLogger(__name__)

class MatchingEngine:
    def __init__(self, db: Session):
        self.db = db
    
    def match_order(self, order: Order) -> Dict[str, Any]:
        matched_data = {
            'va': None,
            'amazon': []
        }
        
        va_match = self.db.query(VASheetData).filter(
            VASheetData.order_id == order.tiktok_order_id
        ).first()
        
        if not va_match and order.shipping_first_name and order.city and order.state:
            va_matches = self.db.query(VASheetData).all()
            for va in va_matches:
                va_order = self.db.query(Order).filter(
                    Order.tiktok_order_id == va.order_id
                ).first()
                
                if va_order and self._fuzzy_match(order, va_order):
                    va_match = va
                    break
        
        if va_match:
            matched_data['va'] = {
                'order_id': va_match.order_id,
                'product': va_match.product,
                'qty': va_match.qty,
                'sourcing_price': va_match.sourcing_price,
                'selling_price': va_match.selling_price,
                'tiktok_fee': va_match.tiktok_fee,
                'net_profit': va_match.net_profit,
                'amazon_order_ids': va_match.amazon_order_ids,
                'tracking_no': va_match.tracking_no,
                'ads_total': va_match.ads_total_month,
                'tracking_total': va_match.tracking_total
            }
            
            if va_match.amazon_order_ids:
                for amazon_id in va_match.amazon_order_ids:
                    amazon_orders = self.db.query(AmazonEmail).filter(
                        AmazonEmail.amazon_order_id == amazon_id
                    ).all()
                    
                    for amazon_order in amazon_orders:
                        matched_data['amazon'].append({
                            'amazon_order_id': amazon_order.amazon_order_id,
                            'product': amazon_order.product,
                            'qty': amazon_order.qty,
                            'price': amazon_order.price,
                            'city': amazon_order.city,
                            'state': amazon_order.state,
                            'ship_status': amazon_order.ship_status
                        })
        
        return matched_data
    
    def _fuzzy_match(self, order1: Order, order2: Order) -> bool:
        if not order1.shipping_first_name or not order2.shipping_first_name:
            return False
        
        name_match = order1.shipping_first_name.lower() == order2.shipping_first_name.lower()
        city_match = (order1.city or '').lower() == (order2.city or '').lower()
        state_match = (order1.state or '').upper() == (order2.state or '').upper()
        
        return name_match and city_match and state_match