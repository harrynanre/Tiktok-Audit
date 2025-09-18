from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List, Dict, Any

class HealthResponse(BaseModel):
    ok: bool

class ImportResponse(BaseModel):
    status: str
    import_id: int = None
    row_count: int = None
    message: str

class AuditRequest(BaseModel):
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    roi_threshold: float = 0.15

class OrderResponse(BaseModel):
    tiktok_order_id: str
    customer_name: Optional[str]
    city: Optional[str]
    state: Optional[str]
    qty: Optional[int]
    sale_price: Optional[float]
    tiktok_fee: Optional[float]
    order_date: Optional[datetime]
    va_data: Optional[Dict[str, Any]]
    amazon_data: Optional[Dict[str, Any]]
    net_profit: Optional[float]
    roi: Optional[float]
    discrepancies: List[Dict[str, Any]]

class DiscrepancyResponse(BaseModel):
    id: int
    order_id: str
    flag_type: str
    severity: str
    details: Dict[str, Any]
    created_at: datetime

class ProfitResponse(BaseModel):
    total_revenue: float
    total_cost: float
    total_profit: float
    average_roi: float
    order_count: int
    profitable_count: int
    negative_count: int
    orders: List[Dict[str, Any]]

class ExportFormat(BaseModel):
    format: str = "csv"

class SettingsUpdate(BaseModel):
    roi_threshold: Optional[float] = None
    ads_allocation_mode: Optional[str] = None
    tracking_allocation_mode: Optional[str] = None
    gmail_labels: Optional[List[str]] = None

class SettingsResponse(BaseModel):
    roi_threshold: float
    ads_allocation_mode: str
    tracking_allocation_mode: str
    gmail_labels: List[str]