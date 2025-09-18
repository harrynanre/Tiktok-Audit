from fastapi import APIRouter, Depends, Query, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from datetime import datetime, timedelta
from typing import Optional, List
import logging

from database import get_db
from models import Order, DiscrepancyFlag, AuditRun

logger = logging.getLogger(__name__)
router = APIRouter()

@router.get("/discrepancies")
async def get_discrepancies(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """Get all discrepancies with optional filters"""
    try:
        query = db.query(DiscrepancyFlag).join(Order)
        
        if start_date:
            query = query.filter(Order.order_date >= datetime.fromisoformat(start_date))
        if end_date:
            query = query.filter(Order.order_date <= datetime.fromisoformat(end_date))
        if severity:
            query = query.filter(DiscrepancyFlag.severity == severity)
        
        discrepancies = query.order_by(desc(DiscrepancyFlag.created_at)).all()
        
        # Group by type for summary
        summary = {}
        for disc in discrepancies:
            if disc.flag_type not in summary:
                summary[disc.flag_type] = {
                    'count': 0,
                    'severity_breakdown': {'critical': 0, 'high': 0, 'medium': 0, 'low': 0}
                }
            summary[disc.flag_type]['count'] += 1
            if disc.severity:
                summary[disc.flag_type]['severity_breakdown'][disc.severity] += 1
        
        return {
            'total': len(discrepancies),
            'summary': summary,
            'discrepancies': [
                {
                    'id': d.id,
                    'order_id': d.order_id,
                    'flag_type': d.flag_type,
                    'severity': d.severity,
                    'description': d.description,
                    'created_at': d.created_at.isoformat() if d.created_at else None,
                    'order': {
                        'tiktok_order_id': d.order.tiktok_order_id if d.order else None,
                        'customer_name': d.order.customer_name if d.order else None,
                        'order_date': d.order.order_date.isoformat() if d.order and d.order.order_date else None
                    }
                }
                for d in discrepancies[:100]  # Limit to 100 for performance
            ]
        }
    except Exception as e:
        logger.error(f"Error fetching discrepancies: {e}")
        return {
            'total': 0,
            'summary': {},
            'discrepancies': []
        }

@router.get("/profit")
async def get_profit_analysis(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    group_by: Optional[str] = Query('day'),  # day, week, month
    db: Session = Depends(get_db)
):
    """Get profit analysis data"""
    try:
        query = db.query(Order)
        
        # Apply date filters
        if start_date:
            query = query.filter(Order.order_date >= datetime.fromisoformat(start_date))
        if end_date:
            query = query.filter(Order.order_date <= datetime.fromisoformat(end_date))
        else:
            # Default to last 30 days if no dates specified
            query = query.filter(Order.order_date >= datetime.now() - timedelta(days=30))
        
        orders = query.all()
        
        # Calculate metrics
        total_revenue = sum(o.sale_price or 0 for o in orders)
        total_cost = sum((o.buy_total or 0) + (o.tiktok_fee or 0) for o in orders)
        total_profit = sum(o.net_profit or 0 for o in orders)
        
        # Group profit by date
        profit_by_date = {}
        for order in orders:
            if order.order_date:
                date_key = order.order_date.date().isoformat()
                if date_key not in profit_by_date:
                    profit_by_date[date_key] = {
                        'revenue': 0,
                        'cost': 0,
                        'profit': 0,
                        'orders': 0
                    }
                profit_by_date[date_key]['revenue'] += order.sale_price or 0
                profit_by_date[date_key]['cost'] += (order.buy_total or 0) + (order.tiktok_fee or 0)
                profit_by_date[date_key]['profit'] += order.net_profit or 0
                profit_by_date[date_key]['orders'] += 1
        
        # Top profitable items
        profitable_orders = sorted(
            [o for o in orders if (o.net_profit or 0) > 0],
            key=lambda x: x.net_profit or 0,
            reverse=True
        )[:10]
        
        # Top loss items
        loss_orders = sorted(
            [o for o in orders if (o.net_profit or 0) < 0],
            key=lambda x: x.net_profit or 0
        )[:10]
        
        return {
            'summary': {
                'total_revenue': round(total_revenue, 2),
                'total_cost': round(total_cost, 2),
                'total_profit': round(total_profit, 2),
                'profit_margin': round((total_profit / total_revenue * 100) if total_revenue > 0 else 0, 2),
                'average_roi': round((total_profit / total_cost * 100) if total_cost > 0 else 0, 2),
                'total_orders': len(orders)
            },
            'profit_by_date': profit_by_date,
            'top_profitable': [
                {
                    'order_id': o.tiktok_order_id,
                    'customer': o.customer_name,
                    'profit': round(o.net_profit or 0, 2),
                    'roi': round(o.roi or 0, 2)
                }
                for o in profitable_orders
            ],
            'top_losses': [
                {
                    'order_id': o.tiktok_order_id,
                    'customer': o.customer_name,
                    'loss': round(o.net_profit or 0, 2),
                    'roi': round(o.roi or 0, 2)
                }
                for o in loss_orders
            ]
        }
    except Exception as e:
        logger.error(f"Error in profit analysis: {e}")
        return {
            'summary': {
                'total_revenue': 0,
                'total_cost': 0,
                'total_profit': 0,
                'profit_margin': 0,
                'average_roi': 0,
                'total_orders': 0
            },
            'profit_by_date': {},
            'top_profitable': [],
            'top_losses': []
        }

@router.post("/run")
async def run_audit(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Start a new audit run"""
    try:
        # Create audit run record
        audit_run = AuditRun(
            status="running",
            started_at=datetime.utcnow()
        )
        db.add(audit_run)
        db.commit()
        
        # Run audit in background
        from audit import run_audit as run_audit_pipeline
        background_tasks.add_task(run_audit_pipeline, db, audit_run.id)
        
        return {
            'audit_id': audit_run.id,
            'status': 'started',
            'message': 'Audit started in background'
        }
    except Exception as e:
        logger.error(f"Error starting audit: {e}")
        raise HTTPException(status_code=500, detail=str(e))