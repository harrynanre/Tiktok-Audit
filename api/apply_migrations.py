#!/usr/bin/env python3
"""
Apply database migrations for TikTok Audit App
"""

import logging
from sqlalchemy import text
from database import engine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def apply_migrations():
    """Apply necessary database migrations"""
    
    migrations = [
        # Add new columns to orders table
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS va_order_id INTEGER",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS buy_total FLOAT DEFAULT 0",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS sourcing_price FLOAT DEFAULT 0",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS net_margin FLOAT",
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS is_split_shipment BOOLEAN DEFAULT FALSE",
        
        # Add new columns to va_sheet_data table
        "ALTER TABLE va_sheet_data ADD COLUMN IF NOT EXISTS customer_name VARCHAR",
        "ALTER TABLE va_sheet_data ADD COLUMN IF NOT EXISTS city VARCHAR",
        "ALTER TABLE va_sheet_data ADD COLUMN IF NOT EXISTS state VARCHAR",
        
        # Create amazon_data table if not exists (or rename from amazon_emails)
        """
        DO $$ 
        BEGIN
            IF EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'amazon_emails') THEN
                ALTER TABLE amazon_emails RENAME TO amazon_data;
            END IF;
        END $$
        """,
        
        # Add columns to amazon_data
        "ALTER TABLE amazon_data ADD COLUMN IF NOT EXISTS unit_price FLOAT",
        "ALTER TABLE amazon_data ADD COLUMN IF NOT EXISTS total_price FLOAT",
        
        # Rename column if exists
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM information_schema.columns 
                      WHERE table_name = 'amazon_data' AND column_name = 'price') THEN
                ALTER TABLE amazon_data RENAME COLUMN price TO unit_price;
            END IF;
        END $$
        """,
        
        # Add new columns to discrepancy_flags
        "ALTER TABLE discrepancy_flags ADD COLUMN IF NOT EXISTS tiktok_order_id VARCHAR",
        "ALTER TABLE discrepancy_flags ADD COLUMN IF NOT EXISTS reason_code VARCHAR",
        "ALTER TABLE discrepancy_flags ADD COLUMN IF NOT EXISTS description TEXT",
        
        # Add new columns to audit_runs
        "ALTER TABLE audit_runs ADD COLUMN IF NOT EXISTS started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
        "ALTER TABLE audit_runs ADD COLUMN IF NOT EXISTS completed_at TIMESTAMP",
        "ALTER TABLE audit_runs ADD COLUMN IF NOT EXISTS orders_audited INTEGER",
        "ALTER TABLE audit_runs ADD COLUMN IF NOT EXISTS discrepancies_found INTEGER",
        "ALTER TABLE audit_runs ADD COLUMN IF NOT EXISTS rules_applied INTEGER",
        "ALTER TABLE audit_runs ADD COLUMN IF NOT EXISTS errors JSONB",
        "ALTER TABLE audit_runs ADD COLUMN IF NOT EXISTS error_message TEXT",
        
        # Add foreign key constraint if not exists
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM information_schema.table_constraints 
                          WHERE constraint_name = 'fk_order_va') THEN
                ALTER TABLE orders 
                ADD CONSTRAINT fk_order_va 
                FOREIGN KEY (va_order_id) REFERENCES va_sheet_data(id);
            END IF;
        END $$
        """,
    ]
    
    with engine.connect() as conn:
        for migration in migrations:
            try:
                logger.info(f"Applying migration: {migration[:50]}...")
                conn.execute(text(migration))
                conn.commit()
                logger.info("✓ Migration applied successfully")
            except Exception as e:
                logger.warning(f"Migration skipped or failed: {str(e)}")
                conn.rollback()
    
    logger.info("All migrations completed!")

if __name__ == "__main__":
    apply_migrations()