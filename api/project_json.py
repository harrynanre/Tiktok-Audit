"""
Project TikTok Audit JSON Generator
Maintains realtime project state JSON with SSE updates
"""

import json
import os
import hashlib
from datetime import datetime
from typing import Dict, Any, Optional
from pathlib import Path
import asyncio
from sqlalchemy.orm import Session
import logging

logger = logging.getLogger(__name__)

class ProjectJSONManager:
    def __init__(self):
        self.data_dir = Path("/data/exports")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.main_file = self.data_dir / "project_tiktok_audit.json"
        self.latest_link = self.data_dir / "project_tiktok_audit-latest.json"
        self.subscribers = set()
        self.last_etag = None
        
    def generate_project_json(self, db: Session, settings: Any) -> Dict[str, Any]:
        """Generate the complete project JSON from current state"""
        from models import Order, DiscrepancyFlag, ImportLog
        
        # Get all data from database
        orders = db.query(Order).all()
        discrepancies = db.query(DiscrepancyFlag).all()
        import_logs = db.query(ImportLog).order_by(ImportLog.created_at.desc()).limit(10).all()
        
        # Calculate statistics
        total_orders = len(orders)
        total_revenue = sum(o.sale_price or 0 for o in orders)
        total_cost = 0
        total_profit = sum(o.net_profit or 0 for o in orders)
        
        for order in orders:
            if order.profit_details:
                total_cost += order.profit_details.get('net_cost', 0)
        
        avg_roi = sum(o.roi or 0 for o in orders) / total_orders if total_orders > 0 else 0
        profitable_orders = len([o for o in orders if (o.net_profit or 0) > 0])
        negative_orders = len([o for o in orders if (o.net_profit or 0) < 0])
        
        # Count discrepancies by severity
        critical_discrepancies = len([d for d in discrepancies if d.severity == "critical"])
        high_discrepancies = len([d for d in discrepancies if d.severity == "high"])
        medium_discrepancies = len([d for d in discrepancies if d.severity == "medium"])
        
        # Get last file imports
        last_tiktok = None
        last_va = None
        last_amazon = None
        
        for log in import_logs:
            if log.source == "tiktok" and not last_tiktok:
                last_tiktok = {
                    "filename": log.filename,
                    "imported_at": log.created_at.isoformat() if log.created_at else None
                }
            elif log.source == "va" and not last_va:
                last_va = {
                    "filename": log.filename,
                    "imported_at": log.created_at.isoformat() if log.created_at else None
                }
            elif log.source == "amazon" and not last_amazon:
                last_amazon = {
                    "sync_type": "gmail",
                    "synced_at": log.created_at.isoformat() if log.created_at else None
                }
        
        # Build the project JSON
        project_json = {
            "project": {
                "name": "tiktok-audit",
                "version": "v1",
                "updated_at": datetime.utcnow().isoformat(),
                "ui": {
                    "port": 5001,  # Current UI port
                    "health": True
                },
                "api": {
                    "port": 5056,  # Current API port
                    "health": True
                }
            },
            "settings": {
                "roi_threshold": settings.roi_threshold,
                "ads_allocation_mode": settings.ads_allocation_mode,
                "tracking_allocation_mode": settings.tracking_allocation_mode
            },
            "stats": {
                "total_orders": total_orders,
                "total_revenue": float(total_revenue),
                "total_cost": float(total_cost),
                "total_profit": float(total_profit),
                "average_roi": float(avg_roi),
                "profitable_orders": profitable_orders,
                "negative_orders": negative_orders,
                "total_discrepancies": len(discrepancies),
                "critical_discrepancies": critical_discrepancies,
                "high_discrepancies": high_discrepancies,
                "medium_discrepancies": medium_discrepancies
            },
            "orders": [
                {
                    "id": o.id,
                    "tiktok_order_id": o.tiktok_order_id,
                    "qty": o.qty,
                    "sale_price": float(o.sale_price) if o.sale_price else None,
                    "buy_total": float(o.profit_details.get('buy_price_total', 0)) if o.profit_details else 0,
                    "roi": float(o.roi) if o.roi else 0,
                    "flags": [d.flag_type for d in discrepancies if d.order_id == o.id]
                }
                for o in orders[:100]  # Limit to 100 orders in JSON
            ],
            "discrepancies": [
                {
                    "id": d.id,
                    "order_id": d.order.tiktok_order_id if d.order else None,
                    "flag_type": d.flag_type,
                    "severity": d.severity,
                    "reason_code": self._get_reason_code(d.flag_type),
                    "created_at": d.created_at.isoformat() if d.created_at else None
                }
                for d in discrepancies[:50]  # Limit to 50 discrepancies
            ],
            "imports": [
                {
                    "type": log.source,
                    "filename": log.filename,
                    "status": log.status,
                    "row_count": log.row_count,
                    "at": log.created_at.isoformat() if log.created_at else None
                }
                for log in import_logs
            ],
            "files": {
                "last_tiktok_file": last_tiktok,
                "last_va_file": last_va,
                "last_amazon_sync_at": last_amazon["synced_at"] if last_amazon else None
            }
        }
        
        return project_json
    
    def _get_reason_code(self, flag_type: str) -> str:
        """Convert flag type to reason code"""
        reason_codes = {
            "MISSING_AMAZON": "MISSING_AMAZON",
            "PRICE_MISMATCH": "PRICE_MISMATCH_SALE",
            "QTY_MISMATCH": "QTY_MISMATCH",
            "MISSING_VA": "MISSING_VA_DATA",
            "DUPLICATE_ORDER": "DUPLICATE_ORDER",
            "NAME_MISMATCH": "NAME_MISMATCH",
            "ADDRESS_MISMATCH": "ADDRESS_MISMATCH",
            "SHIP_STATUS_ISSUE": "SHIP_STATUS_ISSUE",
            "LOW_ROI": "LOW_ROI",
            "NEGATIVE_PROFIT": "NEGATIVE_PROFIT",
            "COST_ALLOCATION_ERROR": "COST_ALLOCATION_ERROR"
        }
        return reason_codes.get(flag_type, flag_type)
    
    def calculate_etag(self, data: Dict) -> str:
        """Calculate ETag hash for the JSON data"""
        json_str = json.dumps(data, sort_keys=True)
        return hashlib.md5(json_str.encode()).hexdigest()
    
    async def save_project_json(self, db: Session, settings: Any) -> Dict[str, Any]:
        """
        Save project JSON to disk and emit SSE update
        Returns: {"etag": str, "updated_at": str, "path": str}
        """
        try:
            # Generate the JSON
            project_data = self.generate_project_json(db, settings)
            
            # Calculate ETag
            etag = self.calculate_etag(project_data)
            
            # Write main file
            with open(self.main_file, 'w') as f:
                json.dump(project_data, f, indent=2)
            
            # Write timestamped snapshot
            timestamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
            snapshot_file = self.data_dir / f"project_tiktok_audit-{timestamp}.json"
            with open(snapshot_file, 'w') as f:
                json.dump(project_data, f, indent=2)
            
            # Update symlink to latest
            if self.latest_link.exists():
                self.latest_link.unlink()
            self.latest_link.symlink_to(self.main_file)
            
            # Store last ETag
            self.last_etag = etag
            
            # Emit SSE event to all subscribers
            event_data = {
                "type": "project_json_updated",
                "updated_at": project_data["project"]["updated_at"],
                "etag": etag
            }
            
            await self.broadcast_update(event_data)
            
            logger.info(f"Project JSON saved: {self.main_file}, ETag: {etag}")
            
            return {
                "etag": etag,
                "updated_at": project_data["project"]["updated_at"],
                "path": str(self.main_file)
            }
            
        except Exception as e:
            logger.error(f"Error saving project JSON: {str(e)}")
            raise
    
    def load_project_json(self) -> Optional[Dict[str, Any]]:
        """Load the current project JSON from disk"""
        if self.main_file.exists():
            with open(self.main_file, 'r') as f:
                return json.load(f)
        return None
    
    def get_etag(self) -> Optional[str]:
        """Get ETag of current project JSON"""
        if self.last_etag:
            return self.last_etag
        
        data = self.load_project_json()
        if data:
            self.last_etag = self.calculate_etag(data)
            return self.last_etag
        return None
    
    async def broadcast_update(self, event_data: Dict):
        """Broadcast SSE update to all subscribers"""
        dead_subscribers = set()
        
        for queue in self.subscribers:
            try:
                await queue.put(event_data)
            except:
                dead_subscribers.add(queue)
        
        # Clean up dead subscribers
        self.subscribers -= dead_subscribers
    
    def add_subscriber(self, queue: asyncio.Queue):
        """Add a new SSE subscriber"""
        self.subscribers.add(queue)
    
    def remove_subscriber(self, queue: asyncio.Queue):
        """Remove an SSE subscriber"""
        self.subscribers.discard(queue)
    
    def update_project_json(self, db: Session) -> None:
        """Synchronous update method for background tasks"""
        from config import settings as app_settings
        asyncio.create_task(self.save_project_json(db, app_settings))
    
    async def update_and_notify(self, db: Session) -> None:
        """Async update method with notification"""
        from config import settings as app_settings
        await self.save_project_json(db, app_settings)

# Global instance
project_manager = ProjectJSONManager()