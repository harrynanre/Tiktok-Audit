from sqlalchemy.orm import Session
from models import Order, VASheetData
from config import Settings
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)

class ProfitCalculator:
    def __init__(self, db: Session, settings: Settings):
        self.db = db
        self.settings = settings
    
    def calculate_profit(self, order: Order, matched_data: Dict[str, Any]) -> Dict[str, Any]:
        va_data = matched_data.get('va')
        amazon_data = matched_data.get('amazon', [])
        
        if not va_data:
            return {
                'net_cost': 0,
                'net_profit': 0,
                'roi': 0,
                'breakdown': {}
            }
        
        buy_price_total = sum(a.get('price', 0) for a in amazon_data)
        if not buy_price_total and va_data.get('sourcing_price'):
            buy_price_total = va_data['sourcing_price']
        
        tiktok_fee = order.tiktok_fee or va_data.get('tiktok_fee', 0)
        
        ads_share = self._calculate_ads_share(order, va_data)
        tracking_share = self._calculate_tracking_share(order, va_data)
        
        prep_cost = va_data.get('prep_cost', 0) if isinstance(va_data, dict) else 0
        
        net_cost = (
            buy_price_total +
            tiktok_fee +
            ads_share +
            tracking_share +
            prep_cost
        )
        
        sale_price = order.sale_price or va_data.get('selling_price', 0)
        net_profit = sale_price - net_cost
        
        investment = buy_price_total + ads_share + tracking_share + prep_cost
        roi = (net_profit / investment) if investment > 0 else 0
        
        return {
            'sale_price': sale_price,
            'buy_price_total': buy_price_total,
            'tiktok_fee': tiktok_fee,
            'ads_share': ads_share,
            'tracking_share': tracking_share,
            'prep_cost': prep_cost,
            'net_cost': net_cost,
            'net_profit': net_profit,
            'roi': roi,
            'breakdown': {
                'revenue': sale_price,
                'costs': {
                    'sourcing': buy_price_total,
                    'tiktok_fee': tiktok_fee,
                    'advertising': ads_share,
                    'tracking': tracking_share,
                    'prep': prep_cost
                }
            }
        }
    
    def _calculate_ads_share(self, order: Order, va_data: Dict[str, Any]) -> float:
        ads_total = va_data.get('ads_total', 0)
        
        if not ads_total:
            return 0
        
        if self.settings.ads_allocation_mode == 'revenue_share':
            month_orders = self.db.query(Order).filter(
                Order.order_date.between(
                    order.order_date.replace(day=1) if order.order_date else None,
                    order.order_date.replace(day=28) if order.order_date else None
                )
            ).all() if order.order_date else []
            
            total_revenue = sum(o.sale_price or 0 for o in month_orders)
            
            if total_revenue > 0:
                return (order.sale_price / total_revenue) * ads_total
            else:
                return ads_total / len(month_orders) if month_orders else 0
        else:
            month_order_count = self.db.query(VASheetData).filter(
                VASheetData.month == va_data.get('month', '')
            ).count()
            
            return ads_total / month_order_count if month_order_count > 0 else 0
    
    def _calculate_tracking_share(self, order: Order, va_data: Dict[str, Any]) -> float:
        if self.settings.tracking_allocation_mode == 'per_label':
            return va_data.get('tracktaco', 0)
        else:
            tracking_total = va_data.get('tracking_total', 0)
            
            if not tracking_total:
                return 0
            
            month_order_count = self.db.query(VASheetData).filter(
                VASheetData.month == va_data.get('month', '')
            ).count()
            
            return tracking_total / month_order_count if month_order_count > 0 else 0