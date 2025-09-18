from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, BackgroundTasks, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from sse_starlette.sse import EventSourceResponse
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
import pandas as pd
import json
import io
from datetime import datetime, timedelta
import asyncio
import logging

from database import get_db, engine, Base
from models import Order, DiscrepancyFlag, AuditRun, ImportLog
from schemas import (
    OrderResponse, DiscrepancyResponse, ProfitResponse,
    AuditRequest, ImportResponse, HealthResponse, ExportFormat,
    SettingsUpdate, SettingsResponse
)
from ingestion import (
    ingest_tiktok_data, ingest_va_data, sync_amazon_emails,
    parse_shipping_info, extract_first_name
)
from audit import run_audit as run_audit_pipeline
from config import settings
from auth_routes import router as auth_router
from scraper_routes import router as scraper_router
from oauth_routes import router as oauth_router
from settings_routes import router as settings_router
from dashboard_routes import router as dashboard_router
from audit_routes import router as audit_router
from project_json import project_manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="TikTok Order Audit API", version="1.0.0")
app.include_router(auth_router, prefix="/auth", tags=["authentication"])
app.include_router(scraper_router, prefix="/scrape", tags=["web_scraping"])
app.include_router(oauth_router, tags=["oauth"])
app.include_router(oauth_router, prefix="/api", tags=["oauth-api"])
app.include_router(settings_router, prefix="/api", tags=["settings"])
app.include_router(dashboard_router, prefix="/api", tags=["dashboard"])
app.include_router(dashboard_router, prefix="/export", tags=["export"])
app.include_router(dashboard_router, prefix="/api/export", tags=["api-export"])
app.include_router(audit_router, prefix="/api/audit", tags=["audit"])

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)

@app.get("/health", response_model=HealthResponse)
async def health_check():
    return {"ok": True}

@app.get("/export/project.json")
async def export_project_json(
    request: Request,
    download: bool = False,
    db: Session = Depends(get_db)
):
    """Export the current project TikTok audit JSON"""
    # Load or generate the project JSON
    project_data = project_manager.load_project_json()
    
    if not project_data:
        # Generate new one if doesn't exist
        project_data = project_manager.generate_project_json(db, settings)
        await project_manager.save_project_json(db, settings)
    
    # Get ETag
    etag = project_manager.get_etag()
    
    # Check if client has the same ETag
    if_none_match = request.headers.get("if-none-match")
    if if_none_match and if_none_match == etag:
        return JSONResponse(content={}, status_code=304)
    
    headers = {
        "ETag": etag,
        "Cache-Control": "no-store",
        "Content-Type": "application/json"
    }
    
    if download:
        headers["Content-Disposition"] = 'attachment; filename="project_tiktok_audit.json"'
    
    return JSONResponse(content=project_data, headers=headers)

@app.get("/events")
async def sse_endpoint():
    """Server-Sent Events endpoint for realtime updates"""
    queue = asyncio.Queue()
    project_manager.add_subscriber(queue)
    
    async def event_generator():
        try:
            while True:
                # Send heartbeat every 30 seconds
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30)
                    yield {
                        "event": event["type"],
                        "data": json.dumps({
                            "updated_at": event["updated_at"],
                            "etag": event["etag"]
                        })
                    }
                except asyncio.TimeoutError:
                    # Send heartbeat
                    yield {"event": "heartbeat", "data": json.dumps({"timestamp": datetime.utcnow().isoformat()})}
        finally:
            project_manager.remove_subscriber(queue)
    
    return EventSourceResponse(event_generator())

@app.post("/import/tiktok", response_model=ImportResponse)
async def import_tiktok(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    try:
        contents = await file.read()
        df = pd.read_csv(io.BytesIO(contents)) if file.filename.endswith('.csv') else pd.read_excel(io.BytesIO(contents))
        
        import_log = ImportLog(
            source="tiktok",
            filename=file.filename,
            status="processing",
            row_count=len(df)
        )
        db.add(import_log)
        db.commit()
        
        background_tasks.add_task(ingest_tiktok_data, df, db, import_log.id)
        background_tasks.add_task(project_manager.save_project_json, db, settings)
        
        return {
            "status": "processing",
            "import_id": import_log.id,
            "row_count": len(df),
            "message": "TikTok data import initiated"
        }
    except Exception as e:
        logger.error(f"TikTok import error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/import/va", response_model=ImportResponse)
async def import_va(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    try:
        contents = await file.read()
        xl = pd.ExcelFile(io.BytesIO(contents))
        
        total_rows = sum(len(xl.parse(sheet)) for sheet in xl.sheet_names)
        
        import_log = ImportLog(
            source="va",
            filename=file.filename,
            status="processing",
            row_count=total_rows
        )
        db.add(import_log)
        db.commit()
        
        background_tasks.add_task(ingest_va_data, xl, db, import_log.id)
        background_tasks.add_task(project_manager.save_project_json, db, settings)
        
        return {
            "status": "processing",
            "import_id": import_log.id,
            "row_count": total_rows,
            "message": "VA sheet import initiated"
        }
    except Exception as e:
        logger.error(f"VA import error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/import/amazon/sync", response_model=ImportResponse)
async def sync_amazon(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    try:
        # Import Gmail client here to avoid circular imports
        from gmail_client import GmailClient
        
        # Check if Gmail is connected
        gmail_client = GmailClient()
        await gmail_client.authenticate()
        
        import_log = ImportLog(
            source="amazon",
            filename="gmail_sync",
            status="processing"
        )
        db.add(import_log)
        db.commit()
        
        background_tasks.add_task(sync_amazon_from_gmail, db, import_log.id, gmail_client)
        background_tasks.add_task(project_manager.save_project_json, db, settings)
        
        return {
            "status": "processing",
            "import_id": import_log.id,
            "message": "Amazon email sync initiated"
        }
    except Exception as e:
        logger.error(f"Amazon sync error: {str(e)}")
        if "No Gmail tokens found" in str(e):
            raise HTTPException(status_code=401, detail="Gmail not connected. Please connect Gmail first.")
        raise HTTPException(status_code=400, detail=str(e))

async def sync_amazon_from_gmail(db: Session, import_id: int, gmail_client):
    """Background task to sync Amazon emails from Gmail"""
    try:
        # Fetch emails from Gmail
        emails = await gmail_client.fetch_amazon_emails()
        logger.info(f"Fetched {len(emails)} Amazon emails from Gmail")
        
        # Save each email as an order
        for email_data in emails:
            # Check if order already exists
            existing = db.query(Order).filter(
                Order.amazon_order_id == email_data.get('amazon_order_id')
            ).first()
            
            if not existing:
                order = Order(
                    amazon_order_id=email_data.get('amazon_order_id'),
                    customer_name=email_data.get('customer_name'),
                    qty=email_data.get('qty', 1),
                    buy_price=email_data.get('price'),
                    city=email_data.get('city'),
                    state=email_data.get('state'),
                    ship_status=email_data.get('ship_status'),
                    source='amazon_email',
                    raw_data=email_data
                )
                db.add(order)
        
        db.commit()
        
        # Update import log
        import_log = db.query(ImportLog).filter(ImportLog.id == import_id).first()
        import_log.status = "completed"
        import_log.completed_at = datetime.utcnow()
        import_log.row_count = len(emails)
        db.commit()
        
        logger.info(f"Successfully synced {len(emails)} Amazon emails")
        
    except Exception as e:
        logger.error(f"Gmail sync error: {str(e)}")
        import_log = db.query(ImportLog).filter(ImportLog.id == import_id).first()
        import_log.status = "failed"
        import_log.error_message = str(e)
        db.commit()

@app.post("/audit/run")
async def run_audit(
    request: AuditRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    try:
        audit_run = AuditRun(
            status="running",
            parameters=request.dict()
        )
        db.add(audit_run)
        db.commit()
        
        background_tasks.add_task(
            perform_audit,
            db,
            audit_run.id,
            request.date_from,
            request.date_to,
            request.roi_threshold
        )
        
        return {
            "audit_id": audit_run.id,
            "status": "running",
            "message": "Audit process initiated"
        }
    except Exception as e:
        logger.error(f"Audit run error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

async def perform_audit(
    db: Session,
    audit_id: int,
    date_from: Optional[datetime],
    date_to: Optional[datetime],
    roi_threshold: float = 0.15
):
    try:
        # Use the new comprehensive audit pipeline
        result = run_audit_pipeline(db, date_from, date_to)
        
        # Update the audit run with results
        audit_run = db.query(AuditRun).filter(AuditRun.id == audit_id).first()
        if audit_run:
            audit_run.status = result.get("status", "completed")
            audit_run.completed_at = datetime.utcnow()
            audit_run.orders_audited = result.get("orders_audited", 0)
            audit_run.discrepancies_found = result.get("discrepancies_found", 0)
            db.commit()
        
        # Trigger project JSON update
        await project_manager.update_and_notify(db)
        
    except Exception as e:
        logger.error(f"Audit processing error: {str(e)}")
        audit_run = db.query(AuditRun).filter(AuditRun.id == audit_id).first()
        if audit_run:
            audit_run.status = "failed"
            audit_run.error_message = str(e)
            db.commit()

@app.get("/audit/discrepancies", response_model=List[DiscrepancyResponse])
async def get_discrepancies(
    audit_id: Optional[int] = None,
    severity: Optional[str] = None,
    flag_type: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    query = db.query(DiscrepancyFlag)
    
    if audit_id:
        query = query.filter(DiscrepancyFlag.audit_run_id == audit_id)
    if severity:
        query = query.filter(DiscrepancyFlag.severity == severity)
    if flag_type:
        query = query.filter(DiscrepancyFlag.flag_type == flag_type)
    
    discrepancies = query.limit(limit).offset(offset).all()
    
    return [
        DiscrepancyResponse(
            id=d.id,
            order_id=d.order.tiktok_order_id,
            flag_type=d.flag_type,
            severity=d.severity,
            details=d.details,
            created_at=d.created_at
        )
        for d in discrepancies
    ]

@app.get("/audit/profit", response_model=ProfitResponse)
async def get_profit_summary(
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    db: Session = Depends(get_db)
):
    query = db.query(Order)
    
    if date_from:
        query = query.filter(Order.order_date >= date_from)
    if date_to:
        query = query.filter(Order.order_date <= date_to)
    
    orders = query.all()
    
    total_revenue = sum(o.sale_price or 0 for o in orders)
    total_cost = sum(o.profit_details.get('net_cost', 0) if o.profit_details else 0 for o in orders)
    total_profit = sum(o.net_profit or 0 for o in orders)
    avg_roi = sum(o.roi or 0 for o in orders) / len(orders) if orders else 0
    
    profitable_orders = [o for o in orders if (o.net_profit or 0) > 0]
    negative_orders = [o for o in orders if (o.net_profit or 0) < 0]
    
    return ProfitResponse(
        total_revenue=total_revenue,
        total_cost=total_cost,
        total_profit=total_profit,
        average_roi=avg_roi,
        order_count=len(orders),
        profitable_count=len(profitable_orders),
        negative_count=len(negative_orders),
        orders=[
            {
                "order_id": o.tiktok_order_id,
                "sale_price": o.sale_price,
                "net_cost": o.profit_details.get('net_cost', 0) if o.profit_details else 0,
                "net_profit": o.net_profit,
                "roi": o.roi
            }
            for o in orders[:100]
        ]
    )

@app.get("/orders/{order_id}", response_model=OrderResponse)
async def get_order(order_id: str, db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.tiktok_order_id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    discrepancies = db.query(DiscrepancyFlag).filter(
        DiscrepancyFlag.order_id == order.id
    ).all()
    
    return OrderResponse(
        tiktok_order_id=order.tiktok_order_id,
        customer_name=order.customer_name,
        city=order.city,
        state=order.state,
        qty=order.qty,
        sale_price=order.sale_price,
        tiktok_fee=order.tiktok_fee,
        order_date=order.order_date,
        va_data=order.matched_va_data,
        amazon_data=order.matched_amazon_data,
        net_profit=order.net_profit,
        roi=order.roi,
        discrepancies=[
            {
                "flag_type": d.flag_type,
                "severity": d.severity,
                "details": d.details
            }
            for d in discrepancies
        ]
    )

@app.get("/export/discrepancies.csv")
async def export_discrepancies_csv(
    audit_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    query = db.query(DiscrepancyFlag).join(Order)
    if audit_id:
        query = query.filter(DiscrepancyFlag.audit_run_id == audit_id)
    
    discrepancies = query.all()
    
    data = []
    for d in discrepancies:
        data.append({
            'Order ID': d.order.tiktok_order_id,
            'Customer': d.order.customer_name,
            'Flag Type': d.flag_type,
            'Severity': d.severity,
            'Details': json.dumps(d.details),
            'Date': d.created_at.isoformat()
        })
    
    df = pd.DataFrame(data)
    output = io.BytesIO()
    df.to_csv(output, index=False)
    output.seek(0)
    
    return StreamingResponse(
        output,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=discrepancies.csv"}
    )

@app.get("/export/profit.csv")
async def export_profit_csv(
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    db: Session = Depends(get_db)
):
    query = db.query(Order)
    if date_from:
        query = query.filter(Order.order_date >= date_from)
    if date_to:
        query = query.filter(Order.order_date <= date_to)
    
    orders = query.all()
    
    data = []
    for o in orders:
        profit_details = o.profit_details or {}
        data.append({
            'Order ID': o.tiktok_order_id,
            'Customer': o.customer_name,
            'Order Date': o.order_date.isoformat() if o.order_date else '',
            'Sale Price': o.sale_price,
            'Buy Price': profit_details.get('buy_price_total', 0),
            'TikTok Fee': o.tiktok_fee,
            'Ads Share': profit_details.get('ads_share', 0),
            'Tracking Share': profit_details.get('tracking_share', 0),
            'Net Cost': profit_details.get('net_cost', 0),
            'Net Profit': o.net_profit,
            'ROI %': f"{(o.roi or 0) * 100:.2f}"
        })
    
    df = pd.DataFrame(data)
    output = io.BytesIO()
    df.to_csv(output, index=False)
    output.seek(0)
    
    return StreamingResponse(
        output,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=profit.csv"}
    )

@app.get("/export/dashboard-report.json")
async def export_dashboard_report(
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    db: Session = Depends(get_db)
):
    """Export dashboard analytics report as JSON"""
    # Get orders
    query = db.query(Order)
    if date_from:
        query = query.filter(Order.order_date >= date_from)
    if date_to:
        query = query.filter(Order.order_date <= date_to)
    
    orders = query.all()
    
    # Get discrepancies
    discrepancies = db.query(DiscrepancyFlag).all()
    
    # Get import logs
    import_logs = db.query(ImportLog).order_by(ImportLog.created_at.desc()).limit(10).all()
    
    # Calculate statistics
    total_orders = len(orders)
    total_revenue = sum(o.sale_price or 0 for o in orders)
    total_cost = sum(o.profit_details.get('net_cost', 0) if o.profit_details else 0 for o in orders)
    total_profit = sum(o.net_profit or 0 for o in orders)
    avg_roi = sum(o.roi or 0 for o in orders) / len(orders) if orders else 0
    
    # Calculate additional metrics
    profitable_orders = [o for o in orders if (o.net_profit or 0) > 0]
    negative_orders = [o for o in orders if (o.net_profit or 0) < 0]
    
    # Group discrepancies by type
    discrepancy_types = {}
    for d in discrepancies:
        if d.flag_type not in discrepancy_types:
            discrepancy_types[d.flag_type] = {"count": 0, "critical": 0, "high": 0, "medium": 0}
        discrepancy_types[d.flag_type]["count"] += 1
        if d.severity == "critical":
            discrepancy_types[d.flag_type]["critical"] += 1
        elif d.severity == "high":
            discrepancy_types[d.flag_type]["high"] += 1
        elif d.severity == "medium":
            discrepancy_types[d.flag_type]["medium"] += 1
    
    # Calculate trends
    if orders:
        sorted_orders = sorted(orders, key=lambda x: x.order_date or datetime.min)
        first_half = sorted_orders[:len(sorted_orders)//2]
        second_half = sorted_orders[len(sorted_orders)//2:]
        
        first_half_profit = sum(o.net_profit or 0 for o in first_half)
        second_half_profit = sum(o.net_profit or 0 for o in second_half)
        profit_trend = "increasing" if second_half_profit > first_half_profit else "decreasing" if second_half_profit < first_half_profit else "stable"
    else:
        profit_trend = "no_data"
    
    # Prepare dashboard report
    dashboard_report = {
        "report_metadata": {
            "generated_at": datetime.utcnow().isoformat(),
            "report_type": "dashboard_analytics",
            "version": "1.0",
            "date_range": {
                "from": date_from.isoformat() if date_from else "all_time",
                "to": date_to.isoformat() if date_to else "current"
            }
        },
        "executive_summary": {
            "total_orders_processed": total_orders,
            "total_revenue": float(total_revenue),
            "total_profit": float(total_profit),
            "profit_margin": float((total_profit / total_revenue * 100) if total_revenue > 0 else 0),
            "average_roi": float(avg_roi * 100),
            "performance_rating": "excellent" if avg_roi > 0.25 else "good" if avg_roi > 0.15 else "needs_improvement" if avg_roi > 0 else "poor"
        },
        "order_analytics": {
            "total_orders": total_orders,
            "profitable_orders": {
                "count": len(profitable_orders),
                "percentage": float((len(profitable_orders) / total_orders * 100) if total_orders > 0 else 0),
                "total_profit": float(sum(o.net_profit or 0 for o in profitable_orders))
            },
            "loss_making_orders": {
                "count": len(negative_orders),
                "percentage": float((len(negative_orders) / total_orders * 100) if total_orders > 0 else 0),
                "total_loss": float(sum(o.net_profit or 0 for o in negative_orders))
            },
            "average_order_value": float(total_revenue / total_orders if total_orders > 0 else 0),
            "average_profit_per_order": float(total_profit / total_orders if total_orders > 0 else 0)
        },
        "financial_metrics": {
            "revenue": {
                "total": float(total_revenue),
                "average_per_order": float(total_revenue / total_orders if total_orders > 0 else 0)
            },
            "costs": {
                "total": float(total_cost),
                "average_per_order": float(total_cost / total_orders if total_orders > 0 else 0),
                "as_percentage_of_revenue": float((total_cost / total_revenue * 100) if total_revenue > 0 else 0)
            },
            "profit": {
                "total": float(total_profit),
                "margin_percentage": float((total_profit / total_revenue * 100) if total_revenue > 0 else 0),
                "trend": profit_trend
            }
        },
        "data_quality_report": {
            "total_discrepancies": len(discrepancies),
            "discrepancies_by_severity": {
                "critical": len([d for d in discrepancies if d.severity == "critical"]),
                "high": len([d for d in discrepancies if d.severity == "high"]),
                "medium": len([d for d in discrepancies if d.severity == "medium"])
            },
            "discrepancies_by_type": discrepancy_types,
            "data_completeness": {
                "orders_with_va_match": len([o for o in orders if o.matched_va_data]),
                "orders_with_amazon_match": len([o for o in orders if o.matched_amazon_data]),
                "unmatched_orders": len([o for o in orders if not o.matched_va_data or not o.matched_amazon_data])
            }
        },
        "import_activity": {
            "recent_imports": len(import_logs),
            "last_import": import_logs[0].created_at.isoformat() if import_logs else None,
            "sources": {
                "tiktok": len([log for log in import_logs if log.source == "tiktok"]),
                "va": len([log for log in import_logs if log.source == "va"]),
                "amazon": len([log for log in import_logs if log.source == "amazon"])
            }
        },
        "recommendations": {
            "action_items": [],
            "optimization_opportunities": []
        }
    }
    
    # Add recommendations based on data
    if avg_roi < 0.15:
        dashboard_report["recommendations"]["action_items"].append({
            "priority": "high",
            "category": "profitability",
            "recommendation": "Review pricing strategy - ROI is below target threshold of 15%"
        })
    
    if len(negative_orders) > total_orders * 0.3:
        dashboard_report["recommendations"]["action_items"].append({
            "priority": "high",
            "category": "loss_prevention",
            "recommendation": f"{len(negative_orders)} orders ({len(negative_orders)/total_orders*100:.1f}%) are making losses. Review cost structure."
        })
    
    if len([d for d in discrepancies if d.severity == "critical"]) > 0:
        dashboard_report["recommendations"]["action_items"].append({
            "priority": "critical",
            "category": "data_quality",
            "recommendation": f"{len([d for d in discrepancies if d.severity == 'critical'])} critical discrepancies require immediate attention"
        })
    
    if total_orders > 0 and len([o for o in orders if not o.matched_amazon_data]) > total_orders * 0.1:
        dashboard_report["recommendations"]["optimization_opportunities"].append({
            "category": "data_matching",
            "opportunity": "Improve Amazon order matching - significant number of unmatched orders"
        })
    
    return dashboard_report

@app.get("/export/dashboard.json")
async def export_dashboard_json(
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    db: Session = Depends(get_db)
):
    """Export complete dashboard data as JSON"""
    # Get orders
    query = db.query(Order)
    if date_from:
        query = query.filter(Order.order_date >= date_from)
    if date_to:
        query = query.filter(Order.order_date <= date_to)
    
    orders = query.all()
    
    # Get discrepancies
    discrepancies = db.query(DiscrepancyFlag).all()
    
    # Get import logs
    import_logs = db.query(ImportLog).order_by(ImportLog.created_at.desc()).limit(10).all()
    
    # Calculate statistics
    total_revenue = sum(o.sale_price or 0 for o in orders)
    total_cost = sum((o.profit_details.get('net_cost', 0) if o.profit_details else (o.buy_total or 0) + (o.tiktok_fee or 0)) for o in orders)
    total_profit = sum(o.net_profit or 0 for o in orders)
    avg_roi = sum(o.roi or 0 for o in orders) / len(orders) if orders else 0
    
    # Prepare dashboard data
    dashboard_data = {
        "export_timestamp": datetime.utcnow().isoformat(),
        "date_range": {
            "from": date_from.isoformat() if date_from else None,
            "to": date_to.isoformat() if date_to else None
        },
        "summary": {
            "total_orders": len(orders),
            "total_revenue": float(total_revenue),
            "total_cost": float(total_cost),
            "total_profit": float(total_profit),
            "average_roi": float(avg_roi),
            "profitable_orders": len([o for o in orders if (o.net_profit or 0) > 0]),
            "negative_orders": len([o for o in orders if (o.net_profit or 0) < 0]),
            "total_discrepancies": len(discrepancies),
            "critical_discrepancies": len([d for d in discrepancies if d.severity == "critical"]),
            "high_discrepancies": len([d for d in discrepancies if d.severity == "high"]),
            "medium_discrepancies": len([d for d in discrepancies if d.severity == "medium"])
        },
        "orders": [
            {
                "tiktok_order_id": o.tiktok_order_id,
                "amazon_order_id": o.amazon_order_id,
                "customer_name": o.customer_name,
                "city": o.city,
                "state": o.state,
                "qty": o.qty,
                "sale_price": float(o.sale_price) if o.sale_price else None,
                "buy_price": float(o.buy_price) if o.buy_price else None,
                "tiktok_fee": float(o.tiktok_fee) if o.tiktok_fee else None,
                "net_profit": float(o.net_profit) if o.net_profit else None,
                "roi": float(o.roi) if o.roi else None,
                "order_date": o.order_date.isoformat() if o.order_date else None,
                "ship_date": o.ship_date.isoformat() if o.ship_date else None,
                "ship_status": o.ship_status,
                "source": o.source,
                "profit_details": o.profit_details
            }
            for o in orders
        ],
        "discrepancies": [
            {
                "id": d.id,
                "order_id": d.order.tiktok_order_id if d.order else None,
                "flag_type": d.flag_type,
                "severity": d.severity,
                "details": d.details,
                "created_at": d.created_at.isoformat() if d.created_at else None
            }
            for d in discrepancies
        ],
        "recent_imports": [
            {
                "id": log.id,
                "source": log.source,
                "filename": log.filename,
                "status": log.status,
                "row_count": log.row_count,
                "created_at": log.created_at.isoformat() if log.created_at else None,
                "completed_at": log.completed_at.isoformat() if log.completed_at else None
            }
            for log in import_logs
        ],
        "settings": {
            "roi_threshold": settings.roi_threshold,
            "ads_allocation_mode": settings.ads_allocation_mode,
            "tracking_allocation_mode": settings.tracking_allocation_mode
        }
    }
    
    return dashboard_data

@app.get("/settings", response_model=SettingsResponse)
async def get_settings():
    return SettingsResponse(
        roi_threshold=settings.roi_threshold,
        ads_allocation_mode=settings.ads_allocation_mode,
        tracking_allocation_mode=settings.tracking_allocation_mode,
        gmail_labels=settings.gmail_labels
    )

@app.post("/settings")
async def update_settings(
    update: SettingsUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    if update.roi_threshold is not None:
        settings.roi_threshold = update.roi_threshold
    if update.ads_allocation_mode:
        settings.ads_allocation_mode = update.ads_allocation_mode
    if update.tracking_allocation_mode:
        settings.tracking_allocation_mode = update.tracking_allocation_mode
    if update.gmail_labels:
        settings.gmail_labels = update.gmail_labels
    
    settings.save()
    
    # Update project JSON
    background_tasks.add_task(project_manager.save_project_json, db, settings)
    
    return {"message": "Settings updated successfully"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5055)