"""initial schema

Revision ID: 0001
Revises: 
Create Date: 2026-11-30 09:31:46.239273

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('offices',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('phone', sa.String(length=50), nullable=True),
    sa.Column('address', sa.String(length=300), nullable=True),
    sa.Column('status', sa.Enum('active', 'suspended', name='officestatus', native_enum=False, length=30), server_default='active', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_offices'))
    )
    op.create_table('users',
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('phone', sa.String(length=50), nullable=True),
    sa.Column('role', sa.Enum('admin', 'lawyer', 'secretary', name='userrole', native_enum=False, length=30), nullable=False),
    sa.Column('license_no', sa.String(length=50), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('must_change_password', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('failed_login_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_users_created_by_users')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_users_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_users_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    op.create_index(op.f('ix_users_office_id'), 'users', ['office_id'], unique=False)
    op.create_table('audit',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=True),
    sa.Column('at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('table_name', sa.String(length=63), nullable=False),
    sa.Column('record_id', sa.Uuid(), nullable=False),
    sa.Column('action', sa.Enum('create', 'update', 'delete', 'archive', 'login_success', 'login_failure', name='auditaction', native_enum=False, length=30), nullable=False),
    sa.Column('before', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('after', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_audit_office_id_offices')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_audit_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit'))
    )
    op.create_index(op.f('ix_audit_office_id'), 'audit', ['office_id'], unique=False)
    op.create_index('ix_audit_record', 'audit', ['office_id', 'table_name', 'record_id'], unique=False)
    op.create_table('auth_sessions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('refresh_token_hash', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('user_agent', sa.String(length=500), nullable=True),
    sa.Column('ip_address', sa.String(length=45), nullable=True),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_auth_sessions_office_id_offices')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_auth_sessions_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_auth_sessions'))
    )
    op.create_index(op.f('ix_auth_sessions_office_id'), 'auth_sessions', ['office_id'], unique=False)
    op.create_index(op.f('ix_auth_sessions_refresh_token_hash'), 'auth_sessions', ['refresh_token_hash'], unique=False)
    op.create_index(op.f('ix_auth_sessions_user_id'), 'auth_sessions', ['user_id'], unique=False)
    op.create_table('clients',
    sa.Column('type', sa.Enum('individual', 'company', name='clienttype', native_enum=False, length=20), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('national_id', sa.String(length=50), nullable=True),
    sa.Column('phone', sa.String(length=50), nullable=True),
    sa.Column('email', sa.String(length=200), nullable=True),
    sa.Column('address', sa.String(length=300), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_clients_created_by_users')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_clients_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_clients_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_clients'))
    )
    op.create_index(op.f('ix_clients_office_id'), 'clients', ['office_id'], unique=False)
    op.create_index('ix_clients_office_name', 'clients', ['office_id', 'name'], unique=False)
    op.create_table('lists',
    sa.Column('kind', sa.Enum('attachment_category', 'expense_category', name='listkind', native_enum=False, length=30), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_lists_created_by_users')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_lists_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_lists_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_lists'))
    )
    op.create_index(op.f('ix_lists_office_id'), 'lists', ['office_id'], unique=False)
    op.create_table('matters',
    sa.Column('type', sa.Enum('case', 'enforcement', 'office', name='mattertype', native_enum=False, length=20), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('internal_no', sa.String(length=50), nullable=False),
    sa.Column('status', sa.Enum('open', 'on_hold', 'closed', name='matterstatus', native_enum=False, length=20), server_default='open', nullable=False),
    sa.Column('opened_on', sa.Date(), nullable=True),
    sa.Column('closed_on', sa.Date(), nullable=True),
    sa.Column('close_reason', sa.Text(), nullable=True),
    sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('agreed_fee', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.Column('currency', sa.String(length=3), server_default='ILS', nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_matters_created_by_users')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_matters_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_matters_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_matters')),
    sa.UniqueConstraint('id', 'type', name=op.f('uq_matters_id_type')),
    sa.UniqueConstraint('office_id', 'internal_no', name=op.f('uq_matters_office_id_internal_no'))
    )
    op.create_index(op.f('ix_matters_office_id'), 'matters', ['office_id'], unique=False)
    op.create_table('cases',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('matter_type', sa.Enum('case', 'enforcement', 'office', name='mattertype', native_enum=False, length=20), server_default='case', nullable=False),
    sa.Column('case_type', sa.Enum('personal_status', 'real_estate', 'labour', 'commercial', name='casetype', native_enum=False, length=40), nullable=True),
    sa.Column('filed_on', sa.Date(), nullable=True),
    sa.Column('claim_value', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('estimated_fees', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('fees_payer', sa.Enum('office', 'client', name='feespayer', native_enum=False, length=20), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.CheckConstraint("matter_type = 'case'", name=op.f('ck_cases_matter_type_is_case')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_cases_created_by_users')),
    sa.ForeignKeyConstraint(['id', 'matter_type'], ['matters.id', 'matters.type'], name=op.f('fk_cases_id_matter_type_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_cases_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_cases_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cases'))
    )
    op.create_index(op.f('ix_cases_office_id'), 'cases', ['office_id'], unique=False)
    op.create_table('invoices',
    sa.Column('matter_id', sa.Uuid(), nullable=False),
    sa.Column('client_id', sa.Uuid(), nullable=False),
    sa.Column('number', sa.String(length=50), nullable=False),
    sa.Column('issued_on', sa.Date(), nullable=True),
    sa.Column('due_on', sa.Date(), nullable=True),
    sa.Column('status', sa.Enum('draft', 'issued', 'cancelled', name='invoicestatus', native_enum=False, length=20), server_default='draft', nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.Column('currency', sa.String(length=3), server_default='ILS', nullable=False),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], name=op.f('fk_invoices_client_id_clients')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_invoices_created_by_users')),
    sa.ForeignKeyConstraint(['matter_id'], ['matters.id'], name=op.f('fk_invoices_matter_id_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_invoices_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_invoices_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_invoices')),
    sa.UniqueConstraint('office_id', 'number', name=op.f('uq_invoices_office_id_number'))
    )
    op.create_index(op.f('ix_invoices_client_id'), 'invoices', ['client_id'], unique=False)
    op.create_index(op.f('ix_invoices_matter_id'), 'invoices', ['matter_id'], unique=False)
    op.create_index(op.f('ix_invoices_office_id'), 'invoices', ['office_id'], unique=False)
    op.create_table('ofiles',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('matter_type', sa.Enum('case', 'enforcement', 'office', name='mattertype', native_enum=False, length=20), server_default='office', nullable=False),
    sa.Column('kind', sa.Enum('general', 'company', 'land', name='officefilekind', native_enum=False, length=20), nullable=False),
    sa.Column('classification', sa.String(length=100), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.CheckConstraint("matter_type = 'office'", name=op.f('ck_ofiles_matter_type_is_office')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_ofiles_created_by_users')),
    sa.ForeignKeyConstraint(['id', 'matter_type'], ['matters.id', 'matters.type'], name=op.f('fk_ofiles_id_matter_type_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_ofiles_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_ofiles_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ofiles')),
    sa.UniqueConstraint('id', 'kind', name=op.f('uq_ofiles_id_kind'))
    )
    op.create_index(op.f('ix_ofiles_office_id'), 'ofiles', ['office_id'], unique=False)
    op.create_table('s_attach',
    sa.Column('matter_id', sa.Uuid(), nullable=True),
    sa.Column('client_id', sa.Uuid(), nullable=True),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('mime_type', sa.String(length=127), nullable=False),
    sa.Column('size_bytes', sa.BigInteger(), nullable=False),
    sa.Column('storage_key', sa.String(length=500), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('category_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.CheckConstraint('matter_id IS NULL OR client_id IS NULL', name=op.f('ck_s_attach_one_owner')),
    sa.ForeignKeyConstraint(['category_id'], ['lists.id'], name=op.f('fk_s_attach_category_id_lists')),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], name=op.f('fk_s_attach_client_id_clients')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_s_attach_created_by_users')),
    sa.ForeignKeyConstraint(['matter_id'], ['matters.id'], name=op.f('fk_s_attach_matter_id_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_s_attach_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_s_attach_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_s_attach'))
    )
    op.create_index(op.f('ix_s_attach_client_id'), 's_attach', ['client_id'], unique=False)
    op.create_index(op.f('ix_s_attach_matter_id'), 's_attach', ['matter_id'], unique=False)
    op.create_index(op.f('ix_s_attach_office_id'), 's_attach', ['office_id'], unique=False)
    op.create_table('s_clients',
    sa.Column('matter_id', sa.Uuid(), nullable=False),
    sa.Column('client_id', sa.Uuid(), nullable=False),
    sa.Column('is_principal', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], name=op.f('fk_s_clients_client_id_clients')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_s_clients_created_by_users')),
    sa.ForeignKeyConstraint(['matter_id'], ['matters.id'], name=op.f('fk_s_clients_matter_id_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_s_clients_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_s_clients_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_s_clients')),
    sa.UniqueConstraint('matter_id', 'client_id', name=op.f('uq_s_clients_matter_id_client_id'))
    )
    op.create_index(op.f('ix_s_clients_client_id'), 's_clients', ['client_id'], unique=False)
    op.create_index(op.f('ix_s_clients_matter_id'), 's_clients', ['matter_id'], unique=False)
    op.create_index(op.f('ix_s_clients_office_id'), 's_clients', ['office_id'], unique=False)
    op.create_index('uq_s_clients_one_principal', 's_clients', ['matter_id'], unique=True, postgresql_where=sa.text('is_principal AND deleted_at IS NULL'), sqlite_where=sa.text('is_principal AND deleted_at IS NULL'))
    op.create_table('s_lawyers',
    sa.Column('matter_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('role', sa.Enum('principal', 'assistant', name='lawyerrole', native_enum=False, length=20), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_s_lawyers_created_by_users')),
    sa.ForeignKeyConstraint(['matter_id'], ['matters.id'], name=op.f('fk_s_lawyers_matter_id_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_s_lawyers_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_s_lawyers_updated_by_users')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_s_lawyers_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_s_lawyers')),
    sa.UniqueConstraint('matter_id', 'user_id', name=op.f('uq_s_lawyers_matter_id_user_id'))
    )
    op.create_index(op.f('ix_s_lawyers_matter_id'), 's_lawyers', ['matter_id'], unique=False)
    op.create_index(op.f('ix_s_lawyers_office_id'), 's_lawyers', ['office_id'], unique=False)
    op.create_index(op.f('ix_s_lawyers_user_id'), 's_lawyers', ['user_id'], unique=False)
    op.create_table('case_opps',
    sa.Column('case_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('address', sa.String(length=300), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['case_id'], ['cases.id'], name=op.f('fk_case_opps_case_id_cases')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_case_opps_created_by_users')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_case_opps_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_case_opps_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_case_opps'))
    )
    op.create_index(op.f('ix_case_opps_case_id'), 'case_opps', ['case_id'], unique=False)
    op.create_index(op.f('ix_case_opps_office_id'), 'case_opps', ['office_id'], unique=False)
    op.create_table('comp_details',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.Enum('general', 'company', 'land', name='officefilekind', native_enum=False, length=20), server_default='company', nullable=False),
    sa.Column('company_name', sa.String(length=200), nullable=False),
    sa.Column('registration_no', sa.String(length=50), nullable=True),
    sa.Column('company_type', sa.String(length=100), nullable=True),
    sa.Column('registered_on', sa.Date(), nullable=True),
    sa.Column('registrar', sa.String(length=200), nullable=True),
    sa.Column('legal_status', sa.Enum('being_formed', 'registered', 'in_liquidation', name='companylegalstatus', native_enum=False, length=20), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.CheckConstraint("kind = 'company'", name=op.f('ck_comp_details_kind_is_company')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_comp_details_created_by_users')),
    sa.ForeignKeyConstraint(['id', 'kind'], ['ofiles.id', 'ofiles.kind'], name=op.f('fk_comp_details_id_kind_ofiles')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_comp_details_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_comp_details_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_comp_details'))
    )
    op.create_index(op.f('ix_comp_details_office_id'), 'comp_details', ['office_id'], unique=False)
    op.create_table('execs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('matter_type', sa.Enum('case', 'enforcement', 'office', name='mattertype', native_enum=False, length=20), server_default='enforcement', nullable=False),
    sa.Column('exec_no', sa.String(length=50), nullable=True),
    sa.Column('department', sa.String(length=200), nullable=True),
    sa.Column('bond', sa.Text(), nullable=True),
    sa.Column('original_case_id', sa.Uuid(), nullable=True),
    sa.Column('value', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.CheckConstraint("matter_type = 'enforcement'", name=op.f('ck_execs_matter_type_is_enforcement')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_execs_created_by_users')),
    sa.ForeignKeyConstraint(['id', 'matter_type'], ['matters.id', 'matters.type'], name=op.f('fk_execs_id_matter_type_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_execs_office_id_offices')),
    sa.ForeignKeyConstraint(['original_case_id'], ['cases.id'], name=op.f('fk_execs_original_case_id_cases')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_execs_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_execs'))
    )
    op.create_index(op.f('ix_execs_office_id'), 'execs', ['office_id'], unique=False)
    op.create_table('inv_lines',
    sa.Column('invoice_id', sa.Uuid(), nullable=False),
    sa.Column('description', sa.String(length=300), nullable=False),
    sa.Column('kind', sa.Enum('fees', 'court_fees', 'expenses', name='invoicelinekind', native_enum=False, length=20), nullable=False),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_inv_lines_created_by_users')),
    sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], name=op.f('fk_inv_lines_invoice_id_invoices')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_inv_lines_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_inv_lines_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_inv_lines'))
    )
    op.create_index(op.f('ix_inv_lines_invoice_id'), 'inv_lines', ['invoice_id'], unique=False)
    op.create_index(op.f('ix_inv_lines_office_id'), 'inv_lines', ['office_id'], unique=False)
    op.create_table('land_details',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.Enum('general', 'company', 'land', name='officefilekind', native_enum=False, length=20), server_default='land', nullable=False),
    sa.Column('parcel_no', sa.String(length=50), nullable=True),
    sa.Column('basin_no', sa.String(length=50), nullable=True),
    sa.Column('area_name', sa.String(length=200), nullable=True),
    sa.Column('size', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('procedure_type', sa.String(length=100), nullable=True),
    sa.Column('registry_office', sa.String(length=200), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.CheckConstraint("kind = 'land'", name=op.f('ck_land_details_kind_is_land')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_land_details_created_by_users')),
    sa.ForeignKeyConstraint(['id', 'kind'], ['ofiles.id', 'ofiles.kind'], name=op.f('fk_land_details_id_kind_ofiles')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_land_details_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_land_details_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_land_details'))
    )
    op.create_index(op.f('ix_land_details_office_id'), 'land_details', ['office_id'], unique=False)
    op.create_table('receipts',
    sa.Column('client_id', sa.Uuid(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('received_on', sa.Date(), nullable=False),
    sa.Column('method', sa.Enum('cash', 'cheque', 'transfer', name='paymentmethod', native_enum=False, length=20), nullable=False),
    sa.Column('reference', sa.String(length=100), nullable=True),
    sa.Column('receipt_attachment_id', sa.Uuid(), nullable=True),
    sa.Column('received_by_id', sa.Uuid(), nullable=True),
    sa.Column('entry_status', sa.Enum('posted', 'voided', name='receiptentrystatus', native_enum=False, length=20), server_default='posted', nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.Column('currency', sa.String(length=3), server_default='ILS', nullable=False),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], name=op.f('fk_receipts_client_id_clients')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_receipts_created_by_users')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_receipts_office_id_offices')),
    sa.ForeignKeyConstraint(['receipt_attachment_id'], ['s_attach.id'], name=op.f('fk_receipts_receipt_attachment_id_s_attach')),
    sa.ForeignKeyConstraint(['received_by_id'], ['users.id'], name=op.f('fk_receipts_received_by_id_users')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_receipts_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_receipts'))
    )
    op.create_index(op.f('ix_receipts_client_id'), 'receipts', ['client_id'], unique=False)
    op.create_index(op.f('ix_receipts_office_id'), 'receipts', ['office_id'], unique=False)
    op.create_table('s_exp',
    sa.Column('matter_id', sa.Uuid(), nullable=True),
    sa.Column('kind', sa.Enum('expense', 'paid_fee', name='expensekind', native_enum=False, length=20), nullable=False),
    sa.Column('category_id', sa.Uuid(), nullable=True),
    sa.Column('description', sa.String(length=300), nullable=False),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('spent_on', sa.Date(), nullable=False),
    sa.Column('voucher_attachment_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.Column('currency', sa.String(length=3), server_default='ILS', nullable=False),
    sa.ForeignKeyConstraint(['category_id'], ['lists.id'], name=op.f('fk_s_exp_category_id_lists')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_s_exp_created_by_users')),
    sa.ForeignKeyConstraint(['matter_id'], ['matters.id'], name=op.f('fk_s_exp_matter_id_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_s_exp_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_s_exp_updated_by_users')),
    sa.ForeignKeyConstraint(['voucher_attachment_id'], ['s_attach.id'], name=op.f('fk_s_exp_voucher_attachment_id_s_attach')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_s_exp'))
    )
    op.create_index(op.f('ix_s_exp_matter_id'), 's_exp', ['matter_id'], unique=False)
    op.create_index(op.f('ix_s_exp_office_id'), 's_exp', ['office_id'], unique=False)
    op.create_table('s_req',
    sa.Column('matter_id', sa.Uuid(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('due_on', sa.Date(), nullable=True),
    sa.Column('status', sa.Enum('pending', 'received', name='requireditemstatus', native_enum=False, length=20), server_default='pending', nullable=False),
    sa.Column('received_on', sa.Date(), nullable=True),
    sa.Column('attachment_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['attachment_id'], ['s_attach.id'], name=op.f('fk_s_req_attachment_id_s_attach')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_s_req_created_by_users')),
    sa.ForeignKeyConstraint(['matter_id'], ['matters.id'], name=op.f('fk_s_req_matter_id_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_s_req_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_s_req_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_s_req'))
    )
    op.create_index(op.f('ix_s_req_matter_id'), 's_req', ['matter_id'], unique=False)
    op.create_index(op.f('ix_s_req_office_id'), 's_req', ['office_id'], unique=False)
    op.create_table('s_tasks',
    sa.Column('matter_id', sa.Uuid(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('kind', sa.Enum('work', 'request', 'upcoming_procedure', name='taskkind', native_enum=False, length=30), server_default='work', nullable=False),
    sa.Column('assignee_id', sa.Uuid(), nullable=True),
    sa.Column('due_on', sa.Date(), nullable=True),
    sa.Column('status', sa.Enum('pending', 'done', name='taskstatus', native_enum=False, length=20), server_default='pending', nullable=False),
    sa.Column('done_on', sa.Date(), nullable=True),
    sa.Column('attachment_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['assignee_id'], ['users.id'], name=op.f('fk_s_tasks_assignee_id_users')),
    sa.ForeignKeyConstraint(['attachment_id'], ['s_attach.id'], name=op.f('fk_s_tasks_attachment_id_s_attach')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_s_tasks_created_by_users')),
    sa.ForeignKeyConstraint(['matter_id'], ['matters.id'], name=op.f('fk_s_tasks_matter_id_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_s_tasks_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_s_tasks_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_s_tasks'))
    )
    op.create_index(op.f('ix_s_tasks_assignee_id'), 's_tasks', ['assignee_id'], unique=False)
    op.create_index(op.f('ix_s_tasks_matter_id'), 's_tasks', ['matter_id'], unique=False)
    op.create_index(op.f('ix_s_tasks_office_id'), 's_tasks', ['office_id'], unique=False)
    op.create_table('stages',
    sa.Column('case_id', sa.Uuid(), nullable=False),
    sa.Column('previous_stage_id', sa.Uuid(), nullable=True),
    sa.Column('level', sa.Enum('first_instance', 'appeal', 'cassation', name='stagelevel', native_enum=False, length=30), nullable=False),
    sa.Column('court', sa.Enum('nablus_first_instance', 'court_of_appeal', 'labour_court', 'nablus_commercial', name='court', native_enum=False, length=50), nullable=True),
    sa.Column('case_no', sa.String(length=50), nullable=True),
    sa.Column('started_on', sa.Date(), nullable=True),
    sa.Column('ended_on', sa.Date(), nullable=True),
    sa.Column('status', sa.Enum('ongoing', 'ended', name='stagestatus', native_enum=False, length=20), server_default='ongoing', nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['case_id'], ['cases.id'], name=op.f('fk_stages_case_id_cases')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_stages_created_by_users')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_stages_office_id_offices')),
    sa.ForeignKeyConstraint(['previous_stage_id'], ['stages.id'], name=op.f('fk_stages_previous_stage_id_stages')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_stages_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_stages'))
    )
    op.create_index(op.f('ix_stages_case_id'), 'stages', ['case_id'], unique=False)
    op.create_index(op.f('ix_stages_office_id'), 'stages', ['office_id'], unique=False)
    op.create_table('exec_debtors',
    sa.Column('exec_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('address', sa.String(length=300), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_exec_debtors_created_by_users')),
    sa.ForeignKeyConstraint(['exec_id'], ['execs.id'], name=op.f('fk_exec_debtors_exec_id_execs')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_exec_debtors_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_exec_debtors_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_exec_debtors'))
    )
    op.create_index(op.f('ix_exec_debtors_exec_id'), 'exec_debtors', ['exec_id'], unique=False)
    op.create_index(op.f('ix_exec_debtors_office_id'), 'exec_debtors', ['office_id'], unique=False)
    op.create_table('exec_disbursements',
    sa.Column('exec_id', sa.Uuid(), nullable=False),
    sa.Column('client_id', sa.Uuid(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('handed_on', sa.Date(), nullable=False),
    sa.Column('method', sa.Enum('cash', 'cheque', 'transfer', name='paymentmethod', native_enum=False, length=20), nullable=True),
    sa.Column('receipt_attachment_id', sa.Uuid(), nullable=True),
    sa.Column('handled_by_id', sa.Uuid(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.Column('currency', sa.String(length=3), server_default='ILS', nullable=False),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], name=op.f('fk_exec_disbursements_client_id_clients')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_exec_disbursements_created_by_users')),
    sa.ForeignKeyConstraint(['exec_id'], ['execs.id'], name=op.f('fk_exec_disbursements_exec_id_execs')),
    sa.ForeignKeyConstraint(['handled_by_id'], ['users.id'], name=op.f('fk_exec_disbursements_handled_by_id_users')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_exec_disbursements_office_id_offices')),
    sa.ForeignKeyConstraint(['receipt_attachment_id'], ['s_attach.id'], name=op.f('fk_exec_disbursements_receipt_attachment_id_s_attach')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_exec_disbursements_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_exec_disbursements'))
    )
    op.create_index(op.f('ix_exec_disbursements_client_id'), 'exec_disbursements', ['client_id'], unique=False)
    op.create_index(op.f('ix_exec_disbursements_exec_id'), 'exec_disbursements', ['exec_id'], unique=False)
    op.create_index(op.f('ix_exec_disbursements_office_id'), 'exec_disbursements', ['office_id'], unique=False)
    op.create_table('exec_pay',
    sa.Column('exec_id', sa.Uuid(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('paid_on', sa.Date(), nullable=False),
    sa.Column('receipt_attachment_id', sa.Uuid(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.Column('currency', sa.String(length=3), server_default='ILS', nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_exec_pay_created_by_users')),
    sa.ForeignKeyConstraint(['exec_id'], ['execs.id'], name=op.f('fk_exec_pay_exec_id_execs')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_exec_pay_office_id_offices')),
    sa.ForeignKeyConstraint(['receipt_attachment_id'], ['s_attach.id'], name=op.f('fk_exec_pay_receipt_attachment_id_s_attach')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_exec_pay_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_exec_pay'))
    )
    op.create_index(op.f('ix_exec_pay_exec_id'), 'exec_pay', ['exec_id'], unique=False)
    op.create_index(op.f('ix_exec_pay_office_id'), 'exec_pay', ['office_id'], unique=False)
    op.create_table('fee_inst',
    sa.Column('matter_id', sa.Uuid(), nullable=False),
    sa.Column('invoice_line_id', sa.Uuid(), nullable=True),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('due_on', sa.Date(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.Column('currency', sa.String(length=3), server_default='ILS', nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_fee_inst_created_by_users')),
    sa.ForeignKeyConstraint(['invoice_line_id'], ['inv_lines.id'], name=op.f('fk_fee_inst_invoice_line_id_inv_lines')),
    sa.ForeignKeyConstraint(['matter_id'], ['matters.id'], name=op.f('fk_fee_inst_matter_id_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_fee_inst_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_fee_inst_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_fee_inst')),
    sa.UniqueConstraint('invoice_line_id', name=op.f('uq_fee_inst_invoice_line_id'))
    )
    op.create_index(op.f('ix_fee_inst_matter_id'), 'fee_inst', ['matter_id'], unique=False)
    op.create_index(op.f('ix_fee_inst_office_id'), 'fee_inst', ['office_id'], unique=False)
    op.create_table('judgments',
    sa.Column('stage_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.Enum('judgment', 'decision', name='judgmentkind', native_enum=False, length=20), nullable=False),
    sa.Column('issued_on', sa.Date(), nullable=False),
    sa.Column('result', sa.Text(), nullable=True),
    sa.Column('notified_on', sa.Date(), nullable=True),
    sa.Column('copy_attachment_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['copy_attachment_id'], ['s_attach.id'], name=op.f('fk_judgments_copy_attachment_id_s_attach')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_judgments_created_by_users')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_judgments_office_id_offices')),
    sa.ForeignKeyConstraint(['stage_id'], ['stages.id'], name=op.f('fk_judgments_stage_id_stages')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_judgments_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_judgments'))
    )
    op.create_index(op.f('ix_judgments_office_id'), 'judgments', ['office_id'], unique=False)
    op.create_index(op.f('ix_judgments_stage_id'), 'judgments', ['stage_id'], unique=False)
    op.create_table('s_proc',
    sa.Column('matter_id', sa.Uuid(), nullable=False),
    sa.Column('stage_id', sa.Uuid(), nullable=True),
    sa.Column('done_on', sa.Date(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_s_proc_created_by_users')),
    sa.ForeignKeyConstraint(['matter_id'], ['matters.id'], name=op.f('fk_s_proc_matter_id_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_s_proc_office_id_offices')),
    sa.ForeignKeyConstraint(['stage_id'], ['stages.id'], name=op.f('fk_s_proc_stage_id_stages')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_s_proc_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_s_proc'))
    )
    op.create_index(op.f('ix_s_proc_matter_id'), 's_proc', ['matter_id'], unique=False)
    op.create_index(op.f('ix_s_proc_office_id'), 's_proc', ['office_id'], unique=False)
    op.create_table('sessions',
    sa.Column('stage_id', sa.Uuid(), nullable=False),
    sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.Enum('scheduled', 'held', 'postponed', 'cancelled', name='sessionstatus', native_enum=False, length=20), server_default='scheduled', nullable=False),
    sa.Column('attending_lawyer_id', sa.Uuid(), nullable=True),
    sa.Column('substituting_for_id', sa.Uuid(), nullable=True),
    sa.Column('previous_session_id', sa.Uuid(), nullable=True),
    sa.Column('minutes_attachment_id', sa.Uuid(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('postponement_reason', sa.Text(), nullable=True),
    sa.Column('decision', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['attending_lawyer_id'], ['users.id'], name=op.f('fk_sessions_attending_lawyer_id_users')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_sessions_created_by_users')),
    sa.ForeignKeyConstraint(['minutes_attachment_id'], ['s_attach.id'], name=op.f('fk_sessions_minutes_attachment_id_s_attach')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_sessions_office_id_offices')),
    sa.ForeignKeyConstraint(['previous_session_id'], ['sessions.id'], name=op.f('fk_sessions_previous_session_id_sessions')),
    sa.ForeignKeyConstraint(['stage_id'], ['stages.id'], name=op.f('fk_sessions_stage_id_stages')),
    sa.ForeignKeyConstraint(['substituting_for_id'], ['users.id'], name=op.f('fk_sessions_substituting_for_id_users')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_sessions_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sessions'))
    )
    op.create_index(op.f('ix_sessions_office_id'), 'sessions', ['office_id'], unique=False)
    op.create_index(op.f('ix_sessions_stage_id'), 'sessions', ['stage_id'], unique=False)
    op.create_table('deadlines',
    sa.Column('matter_id', sa.Uuid(), nullable=False),
    sa.Column('judgment_id', sa.Uuid(), nullable=True),
    sa.Column('kind', sa.Enum('challenge', 'appeal', 'cassation', 'other', name='deadlinekind', native_enum=False, length=20), nullable=False),
    sa.Column('affected_party', sa.String(length=200), nullable=True),
    sa.Column('trigger_event', sa.String(length=300), nullable=True),
    sa.Column('starts_on', sa.Date(), nullable=True),
    sa.Column('duration_days', sa.Integer(), nullable=True),
    sa.Column('legal_basis', sa.Text(), nullable=True),
    sa.Column('calculated_on', sa.Date(), nullable=True),
    sa.Column('approved_on', sa.Date(), nullable=True),
    sa.Column('change_reason', sa.Text(), nullable=True),
    sa.Column('verified_by_id', sa.Uuid(), nullable=True),
    sa.Column('status', sa.Enum('calculated', 'verified', 'closed', name='deadlinestatus', native_enum=False, length=20), server_default='calculated', nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_deadlines_created_by_users')),
    sa.ForeignKeyConstraint(['judgment_id'], ['judgments.id'], name=op.f('fk_deadlines_judgment_id_judgments')),
    sa.ForeignKeyConstraint(['matter_id'], ['matters.id'], name=op.f('fk_deadlines_matter_id_matters')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_deadlines_office_id_offices')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_deadlines_updated_by_users')),
    sa.ForeignKeyConstraint(['verified_by_id'], ['users.id'], name=op.f('fk_deadlines_verified_by_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_deadlines'))
    )
    op.create_index(op.f('ix_deadlines_matter_id'), 'deadlines', ['matter_id'], unique=False)
    op.create_index(op.f('ix_deadlines_office_id'), 'deadlines', ['office_id'], unique=False)
    op.create_table('payment_allocations',
    sa.Column('receipt_id', sa.Uuid(), nullable=False),
    sa.Column('invoice_line_id', sa.Uuid(), nullable=True),
    sa.Column('fee_installment_id', sa.Uuid(), nullable=True),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('office_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=True),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.Column('currency', sa.String(length=3), server_default='ILS', nullable=False),
    sa.CheckConstraint('(invoice_line_id IS NULL) <> (fee_installment_id IS NULL)', name=op.f('ck_payment_allocations_exactly_one_target')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_payment_allocations_created_by_users')),
    sa.ForeignKeyConstraint(['fee_installment_id'], ['fee_inst.id'], name=op.f('fk_payment_allocations_fee_installment_id_fee_inst')),
    sa.ForeignKeyConstraint(['invoice_line_id'], ['inv_lines.id'], name=op.f('fk_payment_allocations_invoice_line_id_inv_lines')),
    sa.ForeignKeyConstraint(['office_id'], ['offices.id'], name=op.f('fk_payment_allocations_office_id_offices')),
    sa.ForeignKeyConstraint(['receipt_id'], ['receipts.id'], name=op.f('fk_payment_allocations_receipt_id_receipts')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_payment_allocations_updated_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_payment_allocations'))
    )
    op.create_index(op.f('ix_payment_allocations_fee_installment_id'), 'payment_allocations', ['fee_installment_id'], unique=False)
    op.create_index(op.f('ix_payment_allocations_invoice_line_id'), 'payment_allocations', ['invoice_line_id'], unique=False)
    op.create_index(op.f('ix_payment_allocations_office_id'), 'payment_allocations', ['office_id'], unique=False)
    op.create_index(op.f('ix_payment_allocations_receipt_id'), 'payment_allocations', ['receipt_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_payment_allocations_receipt_id'), table_name='payment_allocations')
    op.drop_index(op.f('ix_payment_allocations_office_id'), table_name='payment_allocations')
    op.drop_index(op.f('ix_payment_allocations_invoice_line_id'), table_name='payment_allocations')
    op.drop_index(op.f('ix_payment_allocations_fee_installment_id'), table_name='payment_allocations')
    op.drop_table('payment_allocations')
    op.drop_index(op.f('ix_deadlines_office_id'), table_name='deadlines')
    op.drop_index(op.f('ix_deadlines_matter_id'), table_name='deadlines')
    op.drop_table('deadlines')
    op.drop_index(op.f('ix_sessions_stage_id'), table_name='sessions')
    op.drop_index(op.f('ix_sessions_office_id'), table_name='sessions')
    op.drop_table('sessions')
    op.drop_index(op.f('ix_s_proc_office_id'), table_name='s_proc')
    op.drop_index(op.f('ix_s_proc_matter_id'), table_name='s_proc')
    op.drop_table('s_proc')
    op.drop_index(op.f('ix_judgments_stage_id'), table_name='judgments')
    op.drop_index(op.f('ix_judgments_office_id'), table_name='judgments')
    op.drop_table('judgments')
    op.drop_index(op.f('ix_fee_inst_office_id'), table_name='fee_inst')
    op.drop_index(op.f('ix_fee_inst_matter_id'), table_name='fee_inst')
    op.drop_table('fee_inst')
    op.drop_index(op.f('ix_exec_pay_office_id'), table_name='exec_pay')
    op.drop_index(op.f('ix_exec_pay_exec_id'), table_name='exec_pay')
    op.drop_table('exec_pay')
    op.drop_index(op.f('ix_exec_disbursements_office_id'), table_name='exec_disbursements')
    op.drop_index(op.f('ix_exec_disbursements_exec_id'), table_name='exec_disbursements')
    op.drop_index(op.f('ix_exec_disbursements_client_id'), table_name='exec_disbursements')
    op.drop_table('exec_disbursements')
    op.drop_index(op.f('ix_exec_debtors_office_id'), table_name='exec_debtors')
    op.drop_index(op.f('ix_exec_debtors_exec_id'), table_name='exec_debtors')
    op.drop_table('exec_debtors')
    op.drop_index(op.f('ix_stages_office_id'), table_name='stages')
    op.drop_index(op.f('ix_stages_case_id'), table_name='stages')
    op.drop_table('stages')
    op.drop_index(op.f('ix_s_tasks_office_id'), table_name='s_tasks')
    op.drop_index(op.f('ix_s_tasks_matter_id'), table_name='s_tasks')
    op.drop_index(op.f('ix_s_tasks_assignee_id'), table_name='s_tasks')
    op.drop_table('s_tasks')
    op.drop_index(op.f('ix_s_req_office_id'), table_name='s_req')
    op.drop_index(op.f('ix_s_req_matter_id'), table_name='s_req')
    op.drop_table('s_req')
    op.drop_index(op.f('ix_s_exp_office_id'), table_name='s_exp')
    op.drop_index(op.f('ix_s_exp_matter_id'), table_name='s_exp')
    op.drop_table('s_exp')
    op.drop_index(op.f('ix_receipts_office_id'), table_name='receipts')
    op.drop_index(op.f('ix_receipts_client_id'), table_name='receipts')
    op.drop_table('receipts')
    op.drop_index(op.f('ix_land_details_office_id'), table_name='land_details')
    op.drop_table('land_details')
    op.drop_index(op.f('ix_inv_lines_office_id'), table_name='inv_lines')
    op.drop_index(op.f('ix_inv_lines_invoice_id'), table_name='inv_lines')
    op.drop_table('inv_lines')
    op.drop_index(op.f('ix_execs_office_id'), table_name='execs')
    op.drop_table('execs')
    op.drop_index(op.f('ix_comp_details_office_id'), table_name='comp_details')
    op.drop_table('comp_details')
    op.drop_index(op.f('ix_case_opps_office_id'), table_name='case_opps')
    op.drop_index(op.f('ix_case_opps_case_id'), table_name='case_opps')
    op.drop_table('case_opps')
    op.drop_index(op.f('ix_s_lawyers_user_id'), table_name='s_lawyers')
    op.drop_index(op.f('ix_s_lawyers_office_id'), table_name='s_lawyers')
    op.drop_index(op.f('ix_s_lawyers_matter_id'), table_name='s_lawyers')
    op.drop_table('s_lawyers')
    op.drop_index('uq_s_clients_one_principal', table_name='s_clients', postgresql_where=sa.text('is_principal AND deleted_at IS NULL'), sqlite_where=sa.text('is_principal AND deleted_at IS NULL'))
    op.drop_index(op.f('ix_s_clients_office_id'), table_name='s_clients')
    op.drop_index(op.f('ix_s_clients_matter_id'), table_name='s_clients')
    op.drop_index(op.f('ix_s_clients_client_id'), table_name='s_clients')
    op.drop_table('s_clients')
    op.drop_index(op.f('ix_s_attach_office_id'), table_name='s_attach')
    op.drop_index(op.f('ix_s_attach_matter_id'), table_name='s_attach')
    op.drop_index(op.f('ix_s_attach_client_id'), table_name='s_attach')
    op.drop_table('s_attach')
    op.drop_index(op.f('ix_ofiles_office_id'), table_name='ofiles')
    op.drop_table('ofiles')
    op.drop_index(op.f('ix_invoices_office_id'), table_name='invoices')
    op.drop_index(op.f('ix_invoices_matter_id'), table_name='invoices')
    op.drop_index(op.f('ix_invoices_client_id'), table_name='invoices')
    op.drop_table('invoices')
    op.drop_index(op.f('ix_cases_office_id'), table_name='cases')
    op.drop_table('cases')
    op.drop_index(op.f('ix_matters_office_id'), table_name='matters')
    op.drop_table('matters')
    op.drop_index(op.f('ix_lists_office_id'), table_name='lists')
    op.drop_table('lists')
    op.drop_index('ix_clients_office_name', table_name='clients')
    op.drop_index(op.f('ix_clients_office_id'), table_name='clients')
    op.drop_table('clients')
    op.drop_index(op.f('ix_auth_sessions_user_id'), table_name='auth_sessions')
    op.drop_index(op.f('ix_auth_sessions_refresh_token_hash'), table_name='auth_sessions')
    op.drop_index(op.f('ix_auth_sessions_office_id'), table_name='auth_sessions')
    op.drop_table('auth_sessions')
    op.drop_index('ix_audit_record', table_name='audit')
    op.drop_index(op.f('ix_audit_office_id'), table_name='audit')
    op.drop_table('audit')
    op.drop_index(op.f('ix_users_office_id'), table_name='users')
    op.drop_table('users')
    op.drop_table('offices')
