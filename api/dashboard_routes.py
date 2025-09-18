from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
from typing import Optional
import logging

from database import get_db
from models import Order, DiscrepancyFlag, AuditRun, ImportLog

logger = logging.getLogger(__name__)
router = APIRouter()

@router.get("/project.json")
async def get_project_json():
    """Get project metadata"""
    return {
        "project": {
            "name": "TikTok Audit App",
            "version": "1.0.0",
            "updated_at": datetime.now().isoformat()
        }
    }

@router.get("/dashboard")
async def get_dashboard(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """Get dashboard data"""
    try:
        # Parse dates if provided
        date_from = datetime.fromisoformat(start_date) if start_date else datetime.now() - timedelta(days=30)
        date_to = datetime.fromisoformat(end_date) if end_date else datetime.now()
        
        # Get orders in date range
        query = db.query(Order)
        query = query.filter(Order.order_date >= date_from)
        query = query.filter(Order.order_date <= date_to)
        orders = query.all()
        
        # Calculate metrics
        total_orders = len(orders)
        total_revenue = sum(o.sale_price or 0 for o in orders)
        total_cost = sum((o.buy_total or 0) + (o.tiktok_fee or 0) for o in orders)
        total_profit = sum(o.net_profit or 0 for o in orders)
        avg_roi = (total_profit / total_cost * 100) if total_cost > 0 else 0
        
        # Get discrepancies
        discrepancies = db.query(DiscrepancyFlag).filter(
            DiscrepancyFlag.order_id.in_([o.id for o in orders])
        ).all() if orders else []
        
        # Group discrepancies by type
        discrepancy_summary = {}
        for disc in discrepancies:
            if disc.flag_type not in discrepancy_summary:
                discrepancy_summary[disc.flag_type] = 0
            discrepancy_summary[disc.flag_type] += 1
        
        # Get recent imports
        recent_imports = db.query(ImportLog).order_by(
            ImportLog.created_at.desc()
        ).limit(5).all()
        
        # Build response
        return {
            "metrics": {
                "total_orders": total_orders,
                "total_revenue": round(total_revenue, 2),
                "total_cost": round(total_cost, 2),
                "total_profit": round(total_profit, 2),
                "average_roi": round(avg_roi, 2),
                "profitable_orders": len([o for o in orders if (o.net_profit or 0) > 0]),
                "negative_orders": len([o for o in orders if (o.net_profit or 0) < 0])
            },
            "discrepancies": discrepancy_summary,
            "recent_imports": [
                {
                    "id": imp.id,
                    "source_type": imp.source if hasattr(imp, 'source') else 'unknown',
                    "file_name": imp.filename if hasattr(imp, 'filename') else '',
                    "status": imp.status if hasattr(imp, 'status') else 'unknown',
                    "records_processed": imp.row_count if hasattr(imp, 'row_count') else 0,
                    "created_at": imp.created_at.isoformat() if hasattr(imp, 'created_at') and imp.created_at else None
                }
                for imp in recent_imports
            ],
            "chart_data": {
                "daily_revenue": [],  # Would need more complex query
                "profit_by_source": {},  # Would need more complex query
                "roi_distribution": []  # Would need more complex query
            },
            "date_range": {
                "from": date_from.isoformat(),
                "to": date_to.isoformat()
            }
        }
    except Exception as e:
        logger.error(f"Dashboard error: {str(e)}")
        # Return empty dashboard data on error
        return {
            "metrics": {
                "total_orders": 0,
                "total_revenue": 0,
                "total_cost": 0,
                "total_profit": 0,
                "average_roi": 0,
                "profitable_orders": 0,
                "negative_orders": 0
            },
            "discrepancies": {},
            "recent_imports": [],
            "chart_data": {
                "daily_revenue": [],
                "profit_by_source": {},
                "roi_distribution": []
            },
            "date_range": {
                "from": (datetime.now() - timedelta(days=30)).isoformat(),
                "to": datetime.now().isoformat()
            }
        }