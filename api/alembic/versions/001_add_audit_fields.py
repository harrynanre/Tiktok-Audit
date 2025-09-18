"""Add audit fields to models

Revision ID: 001_add_audit_fields
Revises: 
Create Date: 2025-09-18 10:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '001_add_audit_fields'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # Add new columns to orders table
    op.add_column('orders', sa.Column('va_order_id', sa.Integer(), nullable=True))
    op.add_column('orders', sa.Column('buy_total', sa.Float(), nullable=True))
    op.add_column('orders', sa.Column('sourcing_price', sa.Float(), nullable=True))
    op.add_column('orders', sa.Column('net_margin', sa.Float(), nullable=True))
    op.add_column('orders', sa.Column('is_split_shipment', sa.Boolean(), nullable=True, server_default='false'))
    
    # Add foreign key constraint
    op.create_foreign_key('fk_order_va', 'orders', 'va_sheet_data', ['va_order_id'], ['id'])
    
    # Add new columns to va_sheet_data table
    op.add_column('va_sheet_data', sa.Column('customer_name', sa.String(), nullable=True))
    op.add_column('va_sheet_data', sa.Column('city', sa.String(), nullable=True))
    op.add_column('va_sheet_data', sa.Column('state', sa.String(), nullable=True))
    
    # Rename amazon_emails to amazon_data
    op.rename_table('amazon_emails', 'amazon_data')
    op.add_column('amazon_data', sa.Column('unit_price', sa.Float(), nullable=True))
    op.add_column('amazon_data', sa.Column('total_price', sa.Float(), nullable=True))
    
    # Update column name
    op.alter_column('amazon_data', 'price', new_column_name='unit_price')
    
    # Add new columns to discrepancy_flags
    op.add_column('discrepancy_flags', sa.Column('tiktok_order_id', sa.String(), nullable=True))
    op.add_column('discrepancy_flags', sa.Column('reason_code', sa.String(), nullable=True))
    op.add_column('discrepancy_flags', sa.Column('description', sa.Text(), nullable=True))
    
    # Add new columns to audit_runs
    op.add_column('audit_runs', sa.Column('started_at', sa.DateTime(), nullable=True))
    op.add_column('audit_runs', sa.Column('completed_at', sa.DateTime(), nullable=True))
    op.add_column('audit_runs', sa.Column('orders_audited', sa.Integer(), nullable=True))
    op.add_column('audit_runs', sa.Column('discrepancies_found', sa.Integer(), nullable=True))
    op.add_column('audit_runs', sa.Column('rules_applied', sa.Integer(), nullable=True))
    op.add_column('audit_runs', sa.Column('errors', postgresql.JSON(astext_type=sa.Text()), nullable=True))
    op.add_column('audit_runs', sa.Column('error_message', sa.Text(), nullable=True))


def downgrade():
    # Remove columns from audit_runs
    op.drop_column('audit_runs', 'error_message')
    op.drop_column('audit_runs', 'errors')
    op.drop_column('audit_runs', 'rules_applied')
    op.drop_column('audit_runs', 'discrepancies_found')
    op.drop_column('audit_runs', 'orders_audited')
    op.drop_column('audit_runs', 'completed_at')
    op.drop_column('audit_runs', 'started_at')
    
    # Remove columns from discrepancy_flags
    op.drop_column('discrepancy_flags', 'description')
    op.drop_column('discrepancy_flags', 'reason_code')
    op.drop_column('discrepancy_flags', 'tiktok_order_id')
    
    # Rename amazon_data back to amazon_emails
    op.alter_column('amazon_data', 'unit_price', new_column_name='price')
    op.drop_column('amazon_data', 'total_price')
    op.drop_column('amazon_data', 'unit_price')
    op.rename_table('amazon_data', 'amazon_emails')
    
    # Remove columns from va_sheet_data
    op.drop_column('va_sheet_data', 'state')
    op.drop_column('va_sheet_data', 'city')
    op.drop_column('va_sheet_data', 'customer_name')
    
    # Remove foreign key and columns from orders
    op.drop_constraint('fk_order_va', 'orders', type_='foreignkey')
    op.drop_column('orders', 'is_split_shipment')
    op.drop_column('orders', 'net_margin')
    op.drop_column('orders', 'sourcing_price')
    op.drop_column('orders', 'buy_total')
    op.drop_column('orders', 'va_order_id')