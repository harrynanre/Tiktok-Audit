import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, func
from models import Order, VASheetData, AmazonData, DiscrepancyFlag, AuditRun
import pandas as pd

logger = logging.getLogger(__name__)

class AuditPipeline:
    """Complete audit pipeline for TikTok orders"""
    
    def __init__(self, db: Session):
        self.db = db
        self.critical_flags = ['MISSING_AMAZON', 'QTY_ZERO', 'COST_ZERO']
        self.high_flags = ['PRICE_MISMATCH', 'NO_TRACKING', 'DUPLICATE_ORDER']
        self.medium_flags = ['NEGATIVE_PROFIT', 'LOW_ROI', 'SPLIT_SHIPMENT']
        
    def run_full_audit(self, date_from: Optional[datetime] = None, 
                       date_to: Optional[datetime] = None) -> Dict[str, Any]:
        """Run complete audit pipeline"""
        try:
            # Create audit run record
            audit_run = AuditRun(
                started_at=datetime.utcnow(),
                status="running"
            )
            self.db.add(audit_run)
            self.db.commit()
            
            # Step 1: Match TikTok orders with VA data
            matched_count = self._match_tiktok_va()
            
            # Step 2: Match with Amazon data
            amazon_matched = self._match_amazon_data()
            
            # Step 3: Calculate costs and profits
            profit_calculated = self._calculate_profits()
            
            # Step 4: Run discrepancy detection
            discrepancies = self._detect_discrepancies(date_from, date_to)
            
            # Step 5: Handle split shipments
            splits_processed = self._process_split_shipments()
            
            # Update audit run
            audit_run.completed_at = datetime.utcnow()
            audit_run.status = "completed"
            audit_run.orders_audited = matched_count
            audit_run.discrepancies_found = len(discrepancies)
            audit_run.rules_applied = 11
            self.db.commit()
            
            # Trigger project JSON update
            from project_json import project_manager
            project_manager.update_project_json(self.db)
            
            return {
                "audit_run_id": audit_run.id,
                "status": "completed",
                "orders_audited": matched_count,
                "va_matched": matched_count,
                "amazon_matched": amazon_matched,
                "profits_calculated": profit_calculated,
                "discrepancies_found": len(discrepancies),
                "split_shipments": splits_processed,
                "started_at": audit_run.started_at.isoformat(),
                "completed_at": audit_run.completed_at.isoformat()
            }
            
        except Exception as e:
            logger.error(f"Audit pipeline failed: {str(e)}")
            if audit_run:
                audit_run.status = "failed"
                audit_run.errors = [str(e)]
                self.db.commit()
            raise
    
    def _match_tiktok_va(self) -> int:
        """Match TikTok orders with VA sheet data"""
        matched = 0
        
        # Get unmatched TikTok orders
        tiktok_orders = self.db.query(Order).filter(
            Order.va_order_id == None
        ).all()
        
        for order in tiktok_orders:
            # Try exact match on order_id
            va_match = self.db.query(VASheetData).filter(
                VASheetData.order_id == order.tiktok_order_id
            ).first()
            
            if va_match:
                order.va_order_id = va_match.id
                order.sourcing_price = va_match.sourcing_price
                order.net_profit = va_match.net_profit
                order.net_margin = va_match.net_margin
                matched += 1
            else:
                # Fallback match on name + city + state
                if order.shipping_first_name and order.city and order.state:
                    va_fallback = self.db.query(VASheetData).filter(
                        and_(
                            func.upper(VASheetData.customer_name).like(f"%{order.shipping_first_name.upper()}%"),
                            func.upper(VASheetData.city) == order.city.upper(),
                            func.upper(VASheetData.state) == order.state.upper()
                        )
                    ).first()
                    
                    if va_fallback:
                        order.va_order_id = va_fallback.id
                        order.sourcing_price = va_fallback.sourcing_price
                        order.net_profit = va_fallback.net_profit
                        order.net_margin = va_fallback.net_margin
                        matched += 1
        
        self.db.commit()
        logger.info(f"Matched {matched} TikTok orders with VA data")
        return matched
    
    def _match_amazon_data(self) -> int:
        """Match orders with Amazon data"""
        matched = 0
        
        # Get VA records with Amazon order IDs
        va_records = self.db.query(VASheetData).filter(
            VASheetData.amazon_order_ids != None
        ).all()
        
        for va_record in va_records:
            if not va_record.amazon_order_ids:
                continue
                
            # Update associated TikTok order
            order = self.db.query(Order).filter(
                Order.va_order_id == va_record.id
            ).first()
            
            if order:
                # Get Amazon data
                amazon_orders = self.db.query(AmazonData).filter(
                    AmazonData.amazon_order_id.in_(va_record.amazon_order_ids)
                ).all()
                
                if amazon_orders:
                    # Calculate total buy cost
                    total_cost = sum(a.unit_price * a.qty for a in amazon_orders)
                    order.buy_total = total_cost
                    matched += 1
        
        self.db.commit()
        logger.info(f"Matched {matched} orders with Amazon data")
        return matched
    
    def _calculate_profits(self) -> int:
        """Calculate profits and ROI for all orders"""
        calculated = 0
        
        orders = self.db.query(Order).all()
        
        for order in orders:
            if order.sale_price and order.sale_price > 0:
                # Get costs
                total_cost = (order.buy_total or 0) + (order.tiktok_fee or 0)
                
                # Add allocated costs if available
                if order.va_order_id:
                    va_data = self.db.query(VASheetData).filter(
                        VASheetData.id == order.va_order_id
                    ).first()
                    
                    if va_data:
                        # Add prep cost
                        total_cost += va_data.prep_cost or 0
                        
                        # Add tracking cost (TracTaco)
                        total_cost += va_data.tracktaco or 0
                
                # Calculate profit and ROI
                order.net_profit = order.sale_price - total_cost
                
                if total_cost > 0:
                    order.roi = (order.sale_price - total_cost) / total_cost
                else:
                    order.roi = 0
                
                calculated += 1
        
        self.db.commit()
        logger.info(f"Calculated profits for {calculated} orders")
        return calculated
    
    def _detect_discrepancies(self, date_from: Optional[datetime] = None,
                             date_to: Optional[datetime] = None) -> List[DiscrepancyFlag]:
        """Detect all discrepancies based on 11 rules"""
        discrepancies = []
        
        # Build query
        query = self.db.query(Order)
        if date_from:
            query = query.filter(Order.order_date >= date_from)
        if date_to:
            query = query.filter(Order.order_date <= date_to)
        
        orders = query.all()
        
        for order in orders:
            flags = []
            
            # Rule 1: Missing Amazon data
            if order.va_order_id:
                va_data = self.db.query(VASheetData).filter(
                    VASheetData.id == order.va_order_id
                ).first()
                
                if va_data and va_data.amazon_order_ids:
                    amazon_exists = self.db.query(AmazonData).filter(
                        AmazonData.amazon_order_id.in_(va_data.amazon_order_ids)
                    ).count() > 0
                    
                    if not amazon_exists:
                        flags.append(self._create_flag(order, "MISSING_AMAZON", "critical"))
            
            # Rule 2: Quantity is zero
            if order.qty == 0:
                flags.append(self._create_flag(order, "QTY_ZERO", "critical"))
            
            # Rule 3: Cost is zero
            if order.buy_total == 0 and order.sourcing_price == 0:
                flags.append(self._create_flag(order, "COST_ZERO", "critical"))
            
            # Rule 4: Price mismatch
            if order.va_order_id:
                va_data = self.db.query(VASheetData).filter(
                    VASheetData.id == order.va_order_id
                ).first()
                
                if va_data and va_data.selling_price:
                    if abs(order.sale_price - va_data.selling_price) > 0.01:
                        flags.append(self._create_flag(order, "PRICE_MISMATCH", "high"))
            
            # Rule 5: No tracking
            if order.va_order_id:
                va_data = self.db.query(VASheetData).filter(
                    VASheetData.id == order.va_order_id
                ).first()
                
                if va_data and not va_data.tracking_no:
                    flags.append(self._create_flag(order, "NO_TRACKING", "high"))
            
            # Rule 6: Duplicate order
            duplicates = self.db.query(Order).filter(
                and_(
                    Order.tiktok_order_id == order.tiktok_order_id,
                    Order.id != order.id
                )
            ).count()
            
            if duplicates > 0:
                flags.append(self._create_flag(order, "DUPLICATE_ORDER", "high"))
            
            # Rule 7: Negative profit
            if order.net_profit and order.net_profit < 0:
                flags.append(self._create_flag(order, "NEGATIVE_PROFIT", "medium"))
            
            # Rule 8: Low ROI (< 15%)
            if order.roi and order.roi < 0.15:
                flags.append(self._create_flag(order, "LOW_ROI", "medium"))
            
            # Rule 9: Split shipment detected
            if order.va_order_id:
                va_data = self.db.query(VASheetData).filter(
                    VASheetData.id == order.va_order_id
                ).first()
                
                if va_data and va_data.amazon_order_ids and len(va_data.amazon_order_ids) > 1:
                    flags.append(self._create_flag(order, "SPLIT_SHIPMENT", "medium"))
            
            # Rule 10: Missing VA data
            if not order.va_order_id:
                flags.append(self._create_flag(order, "MISSING_VA", "high"))
            
            # Rule 11: Data completeness check
            if not order.customer_name or not order.city or not order.state:
                flags.append(self._create_flag(order, "INCOMPLETE_DATA", "medium"))
            
            # Add all flags to database
            for flag in flags:
                self.db.add(flag)
                discrepancies.append(flag)
        
        self.db.commit()
        logger.info(f"Detected {len(discrepancies)} discrepancies")
        return discrepancies
    
    def _create_flag(self, order: Order, flag_type: str, severity: str) -> DiscrepancyFlag:
        """Create a discrepancy flag"""
        return DiscrepancyFlag(
            order_id=order.id,
            tiktok_order_id=order.tiktok_order_id,
            flag_type=flag_type,
            severity=severity,
            reason_code=flag_type,
            description=f"{flag_type}: {severity.upper()} severity issue detected",
            created_at=datetime.utcnow()
        )
    
    def _process_split_shipments(self) -> int:
        """Handle split shipments (1 TikTok → multiple Amazon)"""
        processed = 0
        
        # Find VA records with multiple Amazon orders
        va_splits = self.db.query(VASheetData).filter(
            func.array_length(VASheetData.amazon_order_ids, 1) > 1
        ).all()
        
        for va_record in va_splits:
            # Find associated TikTok order
            order = self.db.query(Order).filter(
                Order.va_order_id == va_record.id
            ).first()
            
            if order:
                # Get all Amazon orders
                amazon_orders = self.db.query(AmazonData).filter(
                    AmazonData.amazon_order_id.in_(va_record.amazon_order_ids)
                ).all()
                
                if amazon_orders:
                    # Calculate combined cost
                    total_cost = sum(a.unit_price * a.qty for a in amazon_orders)
                    order.buy_total = total_cost
                    order.is_split_shipment = True
                    processed += 1
        
        self.db.commit()
        logger.info(f"Processed {processed} split shipments")
        return processed

def run_audit(db: Session, date_from: Optional[datetime] = None, 
              date_to: Optional[datetime] = None) -> Dict[str, Any]:
    """Entry point for running audit"""
    pipeline = AuditPipeline(db)
    return pipeline.run_full_audit(date_from, date_to)