from sqlalchemy import Column, Integer, String, Float, DateTime, JSON, Text, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base

class Order(Base):
    __tablename__ = "orders"
    
    id = Column(Integer, primary_key=True, index=True)
    tiktok_order_id = Column(String, unique=True, index=True)
    customer_name = Column(String)
    shipping_first_name = Column(String, index=True)
    city = Column(String, index=True)
    state = Column(String, index=True)
    qty = Column(Integer)
    sale_price = Column(Float)
    tiktok_fee = Column(Float)
    order_date = Column(DateTime)
    package_id = Column(String)
    shipping_info_raw = Column(Text)
    
    # Matching fields
    va_order_id = Column(Integer, ForeignKey("va_sheet_data.id"))
    matched_va_data = Column(JSON)
    matched_amazon_data = Column(JSON)
    
    # Cost fields
    buy_total = Column(Float, default=0)
    sourcing_price = Column(Float, default=0)
    
    # Profit fields
    net_profit = Column(Float)
    net_margin = Column(Float)
    roi = Column(Float)
    profit_details = Column(JSON)
    
    # Status fields
    is_split_shipment = Column(Boolean, default=False)
    
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    discrepancies = relationship("DiscrepancyFlag", back_populates="order")

class VASheetData(Base):
    __tablename__ = "va_sheet_data"
    
    id = Column(Integer, primary_key=True, index=True)
    month = Column(String)
    date = Column(DateTime)
    order_id = Column(String, index=True)
    customer_name = Column(String)
    city = Column(String)
    state = Column(String)
    product = Column(String)
    qty = Column(Integer)
    sourcing_price = Column(Float)
    selling_price = Column(Float)
    tiktok_fee = Column(Float)
    net_proceed = Column(Float)
    net_profit = Column(Float)
    net_margin = Column(Float)
    amazon_order_ids = Column(JSON)
    tracking_no = Column(String)
    carrier = Column(String)
    ads_date = Column(DateTime)
    ads_total_month = Column(Float)
    tracktaco = Column(Float)
    tracking_total = Column(Float)
    prep_cost = Column(Float)
    
    created_at = Column(DateTime, default=func.now())

class AmazonData(Base):
    __tablename__ = "amazon_data"
    
    id = Column(Integer, primary_key=True, index=True)
    amazon_order_id = Column(String, index=True)
    product = Column(String)
    qty = Column(Integer)
    unit_price = Column(Float)
    total_price = Column(Float)
    city = Column(String)
    state = Column(String)
    ship_status = Column(String)
    ship_date = Column(DateTime)
    delivery_estimate = Column(DateTime)
    email_label = Column(String)
    email_date = Column(DateTime)
    raw_content = Column(JSON)
    
    created_at = Column(DateTime, default=func.now())

class DiscrepancyFlag(Base):
    __tablename__ = "discrepancy_flags"
    
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"))
    tiktok_order_id = Column(String)
    audit_run_id = Column(Integer, ForeignKey("audit_runs.id"))
    flag_type = Column(String)
    severity = Column(String)
    reason_code = Column(String)
    description = Column(Text)
    details = Column(JSON)
    resolved = Column(Boolean, default=False)
    
    created_at = Column(DateTime, default=func.now())
    
    order = relationship("Order", back_populates="discrepancies")
    audit_run = relationship("AuditRun", back_populates="discrepancies")

class AuditRun(Base):
    __tablename__ = "audit_runs"
    
    id = Column(Integer, primary_key=True, index=True)
    status = Column(String)
    parameters = Column(JSON)
    started_at = Column(DateTime, default=func.now())
    completed_at = Column(DateTime)
    orders_audited = Column(Integer)
    discrepancies_found = Column(Integer)
    rules_applied = Column(Integer)
    errors = Column(JSON)
    error_message = Column(Text)
    
    discrepancies = relationship("DiscrepancyFlag", back_populates="audit_run")

class ImportLog(Base):
    __tablename__ = "import_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    source = Column(String)
    filename = Column(String)
    status = Column(String)
    row_count = Column(Integer)
    errors = Column(JSON)
    
    created_at = Column(DateTime, default=func.now())
    completed_at = Column(DateTime)