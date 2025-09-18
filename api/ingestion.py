import pandas as pd
import re
import json
from datetime import datetime
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from models import Order, VASheetData, AmazonData, ImportLog
import logging

logger = logging.getLogger(__name__)

def parse_shipping_info(shipping_info: str) -> dict:
    """Parse shipping information to extract city, state, name"""
    result = {
        'name': '',
        'phone': '',
        'city': '',
        'state': '',
        'first_name': ''
    }
    
    if not shipping_info:
        return result
    
    lines = shipping_info.split('\n')
    if lines:
        name = lines[0].strip()
        result['name'] = name
        result['first_name'] = extract_first_name(name)
    
    phone_pattern = r'(\d{3}[-.]?\d{3}[-.]?\d{4})'
    phone_match = re.search(phone_pattern, shipping_info)
    if phone_match:
        result['phone'] = phone_match.group(1)
    
    # Look for city, state pattern
    city_state_pattern = r'([A-Za-z\s]+),\s*([A-Z]{2})'
    city_state_match = re.search(city_state_pattern, shipping_info)
    if city_state_match:
        result['city'] = city_state_match.group(1).strip()
        result['state'] = city_state_match.group(2).strip()
    
    return result

def extract_first_name(full_name: str) -> str:
    """Extract first name from full name"""
    if not full_name:
        return ''
    # Clean and normalize
    name = full_name.strip().upper()
    parts = name.split()
    return parts[0] if parts else ''

def ingest_tiktok_data(df: pd.DataFrame, db: Session, import_log_id: int):
    try:
        imported_count = 0
        errors = []
        
        for idx, row in df.iterrows():
            try:
                shipping_parsed = parse_shipping_info(row.get('shipping_information', ''))
                
                order = Order(
                    tiktok_order_id=str(row.get('order_id', '')),
                    customer_name=row.get('shipping_name', ''),
                    shipping_first_name=extract_first_name(row.get('shipping_name', '')),
                    city=row.get('city') or shipping_parsed['city'],
                    state=row.get('state') or shipping_parsed['state'],
                    qty=int(row.get('qty', 0)),
                    sale_price=float(row.get('sale_price', 0)),
                    tiktok_fee=float(row.get('tiktok_fee', 0)),
                    order_date=pd.to_datetime(row.get('order_date')),
                    package_id=row.get('package_id'),
                    shipping_info_raw=row.get('shipping_information')
                )
                
                existing = db.query(Order).filter(
                    Order.tiktok_order_id == order.tiktok_order_id
                ).first()
                
                if existing:
                    for key, value in order.__dict__.items():
                        if not key.startswith('_'):
                            setattr(existing, key, value)
                else:
                    db.add(order)
                
                imported_count += 1
                
            except Exception as e:
                errors.append(f"Row {idx}: {str(e)}")
                logger.error(f"Error processing TikTok row {idx}: {str(e)}")
        
        db.commit()
        
        import_log = db.query(ImportLog).filter(ImportLog.id == import_log_id).first()
        import_log.status = "completed"
        import_log.completed_at = datetime.utcnow()
        import_log.row_count = imported_count
        if errors:
            import_log.errors = errors[:100]
        db.commit()
        
        logger.info(f"TikTok import completed: {imported_count} rows imported")
        
    except Exception as e:
        logger.error(f"TikTok ingestion failed: {str(e)}")
        import_log = db.query(ImportLog).filter(ImportLog.id == import_log_id).first()
        import_log.status = "failed"
        import_log.errors = [str(e)]
        db.commit()

def ingest_va_data(xl: pd.ExcelFile, db: Session, import_log_id: int):
    try:
        imported_count = 0
        errors = []
        
        for sheet_name in xl.sheet_names:
            df = xl.parse(sheet_name)
            
            ads_total = None
            tracking_total = None
            
            if 'R' in df.columns and len(df) > 0:
                ads_total = df.iloc[0].get('R')
            if 'T' in df.columns and len(df) > 0:
                tracking_total = df.iloc[0].get('T')
            
            for idx, row in df.iterrows():
                try:
                    amazon_ids_str = str(row.get('amazon_order_ids', ''))
                    amazon_ids = [aid.strip() for aid in re.split('[,\\s]+', amazon_ids_str) if aid.strip()]
                    
                    va_data = VASheetData(
                        month=sheet_name,
                        date=pd.to_datetime(row.get('date')),
                        order_id=str(row.get('order_id', '')),
                        product=row.get('product'),
                        qty=int(row.get('qty', 0)),
                        sourcing_price=float(row.get('sourcing_price', 0)),
                        selling_price=float(row.get('selling_price', 0)),
                        tiktok_fee=float(row.get('tiktok_fee', 0)),
                        net_proceed=float(row.get('net_proceed', 0)),
                        net_profit=float(row.get('net_profit', 0)),
                        net_margin=float(row.get('net_margin', 0)),
                        amazon_order_ids=amazon_ids,
                        tracking_no=row.get('tracking_no'),
                        carrier=row.get('carrier'),
                        ads_date=pd.to_datetime(row.get('Q')) if pd.notna(row.get('Q')) else None,
                        ads_total_month=float(ads_total) if ads_total else 0,
                        tracktaco=float(row.get('S', 0)),
                        tracking_total=float(tracking_total) if tracking_total else 0,
                        prep_cost=float(row.get('prep_cost', 0)) if 'prep_cost' in row else 0
                    )
                    
                    db.add(va_data)
                    imported_count += 1
                    
                except Exception as e:
                    errors.append(f"Sheet {sheet_name}, Row {idx}: {str(e)}")
                    logger.error(f"Error processing VA row {sheet_name}:{idx}: {str(e)}")
        
        db.commit()
        
        import_log = db.query(ImportLog).filter(ImportLog.id == import_log_id).first()
        import_log.status = "completed"
        import_log.completed_at = datetime.utcnow()
        import_log.row_count = imported_count
        if errors:
            import_log.errors = errors[:100]
        db.commit()
        
        logger.info(f"VA import completed: {imported_count} rows imported")
        
    except Exception as e:
        logger.error(f"VA ingestion failed: {str(e)}")
        import_log = db.query(ImportLog).filter(ImportLog.id == import_log_id).first()
        import_log.status = "failed"
        import_log.errors = [str(e)]
        db.commit()

def sync_amazon_emails(db: Session, import_log_id: int, gmail_labels: list):
    try:
        # Use mock sync for demo/testing
        from mock_gmail_sync import sync_mock_amazon_emails
        sync_mock_amazon_emails(db, import_log_id)
        
    except Exception as e:
        logger.error(f"Amazon sync failed: {str(e)}")
        import_log = db.query(ImportLog).filter(ImportLog.id == import_log_id).first()
        import_log.status = "failed"
        import_log.errors = [str(e)]
        db.commit()