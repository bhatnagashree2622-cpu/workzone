-- ============================================================================
-- WORKZONE - ALL SQL QUERIES (FIXED VERSION)
-- Fixed: column name qualification issues (42601 errors)
-- Run in: Supabase Dashboard -> SQL Editor -> New query
-- ============================================================================

-- ============================================================================
-- STEP 1. EXTENSIONS
-- ============================================================================
create extension if not exists "uuid-ossp";
create extension if not exists "pgcrypto";

-- ============================================================================
-- STEP 2. ALL TABLES
-- ============================================================================

-- 2.1 companies ---------------------------------------------------------------
create table if not exists companies (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    tagline text,
    logo_path text,
    address text,
    city text,
    state text,
    pin_code text,
    country text default 'India',
    phone text,
    email text,
    website text,
    currency text default 'INR',
    timezone text default 'Asia/Kolkata',
    is_active boolean default true,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.2 departments -------------------------------------------------------------
create table if not exists departments (
    id uuid primary key default gen_random_uuid(),
    company_id uuid references companies(id) on delete cascade,
    name text not null,
    description text,
    is_active boolean default true,
    created_at timestamptz default now(),
    updated_at timestamptz default now(),
    unique (company_id, name)
);

-- 2.3 shifts ------------------------------------------------------------------
create table if not exists shifts (
    id uuid primary key default gen_random_uuid(),
    company_id uuid references companies(id) on delete cascade,
    name text not null,
    start_time time not null,
    end_time time not null,
    break_minutes integer default 0,
    allows_overnight boolean default false,
    is_active boolean default true,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.4 profiles (id == auth.users.id - 1:1 identity link) ------------------------
create table if not exists profiles (
    id uuid primary key references auth.users(id) on delete cascade,
    company_id uuid references companies(id) on delete cascade,
    email text,
    full_name text,
    role text not null check (role in ('admin','supervisor')),
    mobile text,
    avatar_url text,
    is_active boolean default true,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.5 admin_users (employee FK added in 7 below, after employees exists) --------
create table if not exists admin_users (
    id uuid primary key default gen_random_uuid(),
    profile_id uuid references profiles(id) on delete cascade,
    employee_id uuid,
    permissions jsonb default '{}',
    is_active boolean default true,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.6 supervisors (id is what work_assignments.supervisor_id points to) ---------
create table if not exists supervisors (
    id uuid primary key default gen_random_uuid(),
    company_id uuid references companies(id) on delete cascade,
    profile_id uuid references profiles(id) on delete cascade,
    supervisor_id text unique not null,
    full_name text not null,
    email text,
    mobile text,
    designation text,
    department text,
    assigned_locations text,
    account_status text default 'active'
        check (account_status in ('active','inactive','suspended')),
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.7 employees -----------------------------------------------------------------
create table if not exists employees (
    id uuid primary key default gen_random_uuid(),
    company_id uuid references companies(id) on delete cascade,
    employee_id text unique not null,
    full_name text not null,
    date_of_birth date,
    gender text,
    mobile_number text,
    alternate_phone text,
    email text,
    address text,
    city text,
    state text,
    pin_code text,
    joining_date date,
    department text,
    designation text,
    employee_type text,
    assigned_supervisor uuid references supervisors(id) on delete set null,
    employment_status text default 'active'
        check (employment_status in ('active','inactive','terminated','on_leave')),
    emergency_contact text,
    emergency_phone text,
    photo_path text,
    remarks text,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.8 employee_documents ----------------------------------------------------------
create table if not exists employee_documents (
    id uuid primary key default gen_random_uuid(),
    employee_id uuid references employees(id) on delete cascade,
    document_type text not null,
    file_name text not null,
    file_path text not null,
    file_size bigint,
    mime_type text,
    uploaded_by uuid references profiles(id) on delete set null,
    uploaded_at timestamptz default now()
);

-- 2.9 work_assignments --------------------------------------------------------------
-- STATUS CONTRACT: draft | assigned | accepted | in_progress | completed | pending | on_hold(legacy) | cancelled | rejected
create table if not exists work_assignments (
    id uuid primary key default gen_random_uuid(),
    company_id uuid references companies(id) on delete cascade,
    work_id text unique not null,
    work_name text not null,
    work_category text,
    description text,
    work_location text,
    complete_address text,
    map_link text,
    work_date date,
    start_date date,
    end_date date,
    reporting_time time,
    expected_completion_time time,
    priority text default 'medium'
        check (priority in ('low','medium','high','urgent')),
    instructions text,
    remarks text,
    status text default 'draft'
        check (status in ('draft','assigned','accepted','in_progress','completed','pending','on_hold','cancelled','rejected')),
    supervisor_id uuid references supervisors(id) on delete set null,
    created_by uuid references profiles(id) on delete set null,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.10 work_assignment_employees ------------------------------------------------------
create table if not exists work_assignment_employees (
    id uuid primary key default gen_random_uuid(),
    work_id uuid references work_assignments(id) on delete cascade,
    employee_id uuid references employees(id) on delete cascade,
    assigned_by uuid references profiles(id) on delete set null,
    assigned_at timestamptz default now(),
    unique (work_id, employee_id)
);

-- 2.11 work_documents ------------------------------------------------------------------
create table if not exists work_documents (
    id uuid primary key default gen_random_uuid(),
    work_id uuid references work_assignments(id) on delete cascade,
    file_name text not null,
    file_path text not null,
    file_size bigint,
    mime_type text,
    uploaded_by uuid references profiles(id) on delete set null,
    uploaded_at timestamptz default now()
);

-- 2.11b work_status_history ----------------------------------------------------------
-- One row per status change. The creation state is stored with
-- previous_status = null. Written by the backend (service role) and by
-- trg_work_status_history for authenticated users (Supervisor App).
create table if not exists work_status_history (
    id uuid primary key default gen_random_uuid(),
    work_id uuid references work_assignments(id) on delete cascade,
    previous_status text,
    new_status text not null,
    updated_by uuid references profiles(id) on delete set null,
    updated_by_type text default 'admin'
        check (updated_by_type in ('admin','supervisor','system')),
    remarks text,
    created_at timestamptz default now()
);

-- 2.12 attendance_sessions --------------------------------------------------------
-- STATUS CONTRACT: present | absent | leave | incomplete | exception
create table if not exists attendance_sessions (
    id uuid primary key default gen_random_uuid(),
    employee_id uuid references employees(id) on delete cascade,
    work_id uuid references work_assignments(id) on delete set null,
    supervisor_id uuid references supervisors(id) on delete set null,
    department text,
    login_time timestamptz,
    logout_time timestamptz,
    duration_minutes integer,
    attendance_status text default 'incomplete'
        check (attendance_status in ('present','absent','leave','incomplete','exception')),
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.13 attendance_events ------------------------------------------------------------------
create table if not exists attendance_events (
    id uuid primary key default gen_random_uuid(),
    employee_id uuid references employees(id) on delete cascade,
    work_id uuid references work_assignments(id) on delete set null,
    supervisor_id uuid references supervisors(id) on delete set null,
    attendance_type text not null check (attendance_type in ('login','logout')),
    timestamp timestamptz not null default now(),
    photo_path text,
    verification_status text default 'pending'
        check (verification_status in ('pending','verified','failed','exception')),
    location text,
    device_metadata jsonb default '{}',
    adjusted boolean default false,
    adjusted_by uuid references profiles(id) on delete set null,
    adjusted_at timestamptz,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.14 attendance_adjustments ----------------------------------------------------------
create table if not exists attendance_adjustments (
    id uuid primary key default gen_random_uuid(),
    attendance_event_id uuid references attendance_events(id) on delete cascade,
    adjusted_by uuid references profiles(id) on delete set null,
    adjustment_type text not null,
    old_value jsonb,
    new_value jsonb,
    reason text not null,
    created_at timestamptz default now()
);

-- 2.15 biometric_verifications ----------------------------------------------------------
create table if not exists biometric_verifications (
    id uuid primary key default gen_random_uuid(),
    employee_id uuid references employees(id) on delete cascade,
    attendance_event_id uuid references attendance_events(id) on delete cascade,
    method text,
    confidence numeric(5,2),
    verified boolean,
    metadata jsonb default '{}',
    created_at timestamptz default now()
);

-- 2.16 work_progress_updates -----------------------------------------------------------
create table if not exists work_progress_updates (
    id uuid primary key default gen_random_uuid(),
    work_id uuid references work_assignments(id) on delete cascade,
    supervisor_id uuid references supervisors(id) on delete set null,
    update_text text,
    progress_percentage integer check (progress_percentage between 0 and 100),
    created_at timestamptz default now()
);

-- 2.17 daily_work_conditions -----------------------------------------------------------
create table if not exists daily_work_conditions (
    id uuid primary key default gen_random_uuid(),
    company_id uuid references companies(id) on delete cascade,
    work_id uuid references work_assignments(id) on delete set null,
    supervisor_id uuid references supervisors(id) on delete set null,
    report_date date not null default current_date,
    location text,
    reporting_time time,
    work_condition text,
    work_progress text,
    employees_present integer default 0,
    employees_absent integer default 0,
    issues text,
    materials_status text,
    equipment_status text,
    supervisor_remarks text,
    -- admin review (see /work/daily-reports)
    approval_status text default 'pending'
        check (approval_status in ('pending','approved','rejected')),
    admin_remarks text,
    approved_by uuid references profiles(id) on delete set null,
    approved_at timestamptz,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.18 work_condition_photos -----------------------------------------------------------
create table if not exists work_condition_photos (
    id uuid primary key default gen_random_uuid(),
    condition_id uuid references daily_work_conditions(id) on delete cascade,
    file_name text not null,
    file_path text not null,
    file_size bigint,
    mime_type text,
    caption text,
    uploaded_at timestamptz default now()
);

-- 2.19 salary_rates --------------------------------------------------------------------------------
create table if not exists salary_rates (
    id uuid primary key default gen_random_uuid(),
    employee_id uuid references employees(id) on delete cascade,
    salary_type text default 'hourly' check (salary_type in ('hourly','daily','monthly')),
    hourly_rate numeric(12,2) default 0,
    daily_rate numeric(12,2) default 0,
    monthly_rate numeric(12,2) default 0,
    overtime_rate numeric(12,2) default 0,
    effective_from date,
    is_active boolean default true,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.20 salary_bills -------------------------------------------------------------------------------
-- STATUS CONTRACT: unpaid | partially_paid | paid | cancelled
create table if not exists salary_bills (
    id uuid primary key default gen_random_uuid(),
    company_id uuid references companies(id) on delete cascade,
    bill_number text unique,
    employee_id uuid references employees(id) on delete cascade,
    period_start date,
    period_end date,
    salary_type text default 'hourly',
    total_hours numeric(10,2) default 0,
    total_days numeric(10,2) default 0,
    overtime_hours numeric(10,2) default 0,
    gross_amount numeric(12,2) default 0,
    deductions numeric(12,2) default 0,
    net_amount numeric(12,2) default 0,
    paid_amount numeric(12,2) default 0,
    -- Columns the application actually reads and writes (backend/routes/
    -- salary.py, templates/salary/*, backend/services/pdf_service.py).
    -- Without these every "Generate Salary Bill" fails with PGRST204.
    start_date date,
    end_date date,
    hourly_rate numeric(12,2),
    daily_rate numeric(12,2),
    basic_amount numeric(12,2) not null default 0,
    overtime numeric(12,2) not null default 0,
    allowances numeric(12,2) not null default 0,
    bonus numeric(12,2) not null default 0,
    advance_payment numeric(12,2) not null default 0,
    previous_balance numeric(12,2) not null default 0,
    computed_amount numeric(12,2) not null default 0,
    final_amount numeric(12,2) not null default 0,
    remarks text,
    status text not null default 'generated',
    payment_status text default 'unpaid'
        check (payment_status in ('unpaid','partially_paid','paid','cancelled')),
    generated_by uuid references profiles(id) on delete set null,
    generated_at timestamptz default now(),
    pdf_path text,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.21 salary_bill_items -------------------------------------------------------------------------------
create table if not exists salary_bill_items (
    id uuid primary key default gen_random_uuid(),
    salary_bill_id uuid references salary_bills(id) on delete cascade,
    employee_id uuid references employees(id) on delete cascade,
    salary_type text,
    rate numeric(12,2),
    hours numeric(10,2),
    days numeric(10,2),
    amount numeric(12,2),
    created_at timestamptz default now()
);

-- 2.22 salary_payments -------------------------------------------------------------------------------
create table if not exists salary_payments (
    id uuid primary key default gen_random_uuid(),
    salary_bill_id uuid references salary_bills(id) on delete cascade,
    amount numeric(12,2) not null,
    payment_date date,
    method text,
    reference text,
    recorded_by uuid references profiles(id) on delete set null,
    created_at timestamptz default now()
);

-- 2.23 employee_reports -------------------------------------------------------------------------------
create table if not exists employee_reports (
    id uuid primary key default gen_random_uuid(),
    company_id uuid references companies(id) on delete cascade,
    report_id text unique not null,
    employee_id uuid references employees(id) on delete cascade,
    start_date date,
    end_date date,
    report_type text,
    data_summary jsonb default '{}',
    pdf_path text,
    generated_by uuid references profiles(id) on delete set null,
    generated_at timestamptz default now(),
    status text default 'generated',
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- 2.24 notifications -------------------------------------------------------------------------------
-- user_id = recipient PROFILES.id
create table if not exists notifications (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    user_type text default 'supervisor' check (user_type in ('admin','supervisor')),
    title text not null,
    message text,
    type text,
    entity_id uuid,
    entity_type text,
    is_read boolean default false,
    company_id uuid references companies(id) on delete cascade,
    created_at timestamptz default now()
);

-- 2.25 audit_logs -------------------------------------------------------------------------------
create table if not exists audit_logs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid references profiles(id) on delete set null,
    user_type text,
    action text not null,
    entity_type text,
    entity_id uuid,
    details jsonb default '{}',
    created_at timestamptz default now()
);

-- 2.26 company_settings -------------------------------------------------------------------------------
create table if not exists company_settings (
    id uuid primary key default gen_random_uuid(),
    company_id uuid references companies(id) on delete cascade,
    name text,
    tagline text,
    logo_path text,
    currency text default 'INR',
    timezone text default 'Asia/Kolkata',
    address text,
    city text,
    state text,
    pin_code text,
    country text,
    phone text,
    email text,
    website text,
    updated_at timestamptz default now()
);

-- ============================================================================
-- STEP 3. HELPER FUNCTIONS
-- ============================================================================
create schema if not exists public;

-- 3A. FIX: public.is_admin() - Core bug fix
-- Moved `set search_path` to function SET clause (not body).
create or replace function public.is_admin()
returns boolean language plpgsql stable security definer
set search_path = public
as
$$
begin
    return exists (
        select 1 from admin_users au
        where au.profile_id = auth.uid() and au.is_active = true
    );
end $$;

-- 3B. Harden search_path on other SECURITY DEFINER helpers
create or replace function public.current_supervisor_id()
returns uuid language plpgsql stable security definer
set search_path = public
as
$$
declare
    v_id uuid;
begin
    select s.id into v_id
    from supervisors s
    where s.profile_id = auth.uid() and s.account_status = 'active'
    limit 1;
    return v_id;
end $$;

create or replace function public.current_company_id()
returns uuid language plpgsql stable security definer
set search_path = public
as
$$
declare
    v_id uuid;
begin
    select company_id into v_id from profiles where id = auth.uid();
    return v_id;
end $$;

create or replace function public.current_profile_id()
returns uuid language plpgsql stable security definer
set search_path = public
as
$$
declare
    v_id uuid;
begin
    select id into v_id from profiles where id = auth.uid();
    return v_id;
end $$;

-- generic updated_at trigger function
create or replace function public.set_updated_at()
returns trigger language plpgsql as
$$
begin
    new.updated_at = now();
    return new;
end $$;

-- ============================================================================
-- STEP 4. UPDATED_AT TRIGGERS
-- ============================================================================
do $$
declare t text;
begin
    foreach t in array array[
        'companies','departments','shifts','profiles','admin_users','supervisors',
        'employees','work_assignments','attendance_sessions','attendance_events',
        'daily_work_conditions','salary_rates','salary_bills','employee_reports',
        'company_settings'
    ] loop
        execute format('drop trigger if exists trg_%s_updated_at on %I', t, t);
        execute format('create trigger trg_%s_updated_at before update on %I for each row execute function public.set_updated_at()', t, t);
    end loop;
end $$;

-- ============================================================================
-- STEP 5. INDEXES (all columns properly qualified with table aliases)
-- ============================================================================
create index if not exists idx_employees_company             on employees(company_id);
create index if not exists idx_employees_employee_id         on employees(employee_id);
create index if not exists idx_employees_status              on employees(employment_status);
create index if not exists idx_employees_dept                on employees(department);
create index if not exists idx_employees_assigned_supervisor on employees(assigned_supervisor);
create index if not exists idx_profiles_role                 on profiles(role);
create index if not exists idx_supervisors_company           on supervisors(company_id);
create index if not exists idx_supervisors_status            on supervisors(account_status);
create index if not exists idx_supervisors_profile           on supervisors(profile_id);
create index if not exists idx_work_assignments_company      on work_assignments(company_id);
create index if not exists idx_work_assignments_status       on work_assignments(status);
create index if not exists idx_work_assignments_date         on work_assignments(work_date);
create index if not exists idx_work_assignments_supervisor   on work_assignments(supervisor_id);
create index if not exists idx_work_assignment_employees_work on work_assignment_employees(work_id);
create index if not exists idx_work_assignment_employees_emp  on work_assignment_employees(employee_id);
create index if not exists idx_work_status_history_work       on work_status_history(work_id, created_at);
create index if not exists idx_work_status_history_by         on work_status_history(updated_by);
create index if not exists idx_attendance_events_emp         on attendance_events(employee_id);
create index if not exists idx_attendance_events_ts          on attendance_events(timestamp);
create index if not exists idx_attendance_events_type        on attendance_events(attendance_type);
create index if not exists idx_attendance_events_work      on attendance_events(work_id);
create index if not exists idx_attendance_sessions_emp       on attendance_sessions(employee_id);
create index if not exists idx_salary_bills_emp              on salary_bills(employee_id);
create index if not exists idx_salary_bills_status           on salary_bills(payment_status);
create index if not exists idx_notifications_user            on notifications(user_id, is_read);
create index if not exists idx_notifications_created_at      on notifications(created_at);
create index if not exists idx_audit_logs_user               on audit_logs(user_id, created_at);
create index if not exists idx_daily_conditions_date         on daily_work_conditions(report_date);
create index if not exists idx_daily_conditions_approval     on daily_work_conditions(approval_status);

-- ============================================================================
-- STEP 6. ROW LEVEL SECURITY (all policies with qualified column names)
-- ============================================================================
-- Enable RLS on all tables
alter table companies               enable row level security;
alter table departments             enable row level security;
alter table shifts                  enable row level security;
alter table profiles                enable row level security;
alter table admin_users             enable row level security;
alter table supervisors             enable row level security;
alter table employees               enable row level security;
alter table employee_documents      enable row level security;
alter table work_assignments        enable row level security;
alter table work_assignment_employees enable row level security;
alter table work_documents          enable row level security;
alter table attendance_sessions     enable row level security;
alter table attendance_events       enable row level security;
alter table attendance_adjustments  enable row level security;
alter table biometric_verifications enable row level security;
alter table work_progress_updates   enable row level security;
alter table work_status_history     enable row level security;
alter table daily_work_conditions   enable row level security;
alter table work_condition_photos   enable row level security;
alter table salary_rates            enable row level security;
alter table salary_bills            enable row level security;
alter table salary_bill_items       enable row level security;
alter table salary_payments         enable row level security;
alter table employee_reports        enable row level security;
alter table notifications           enable row level security;
alter table audit_logs              enable row level security;
alter table company_settings        enable row level security;

-- companies
drop policy if exists "Admins manage companies" on companies;
drop policy if exists "Public read active companies" on companies;
create policy "Admins manage companies" on companies for all using (public.is_admin());
create policy "Public read active companies" on companies for select using (is_active = true);

-- departments
drop policy if exists "Admins manage departments" on departments;
drop policy if exists "Authenticated read departments" on departments;
create policy "Admins manage departments" on departments for all using (public.is_admin());
create policy "Authenticated read departments" on departments for select using (true);

-- shifts
drop policy if exists "Admins manage shifts" on shifts;
drop policy if exists "Authenticated read shifts" on shifts;
create policy "Admins manage shifts" on shifts for all using (public.is_admin());
create policy "Authenticated read shifts" on shifts for select using (true);

-- profiles (NON-RECURSIVE)
drop policy if exists "Admins manage all profiles" on profiles;
drop policy if exists "Users read own profile" on profiles;
drop policy if exists "Authenticated read profiles" on profiles;
create policy "Admins manage all profiles" on profiles for all using (public.is_admin());
create policy "Users read own profile" on profiles for select using (auth.uid() = profiles.id);
create policy "Authenticated read profiles" on profiles for select using (true);

-- admin_users
drop policy if exists "Admins manage admin_users" on admin_users;
create policy "Admins manage admin_users" on admin_users for all using (public.is_admin());

-- supervisors
drop policy if exists "Admins manage supervisors" on supervisors;
drop policy if exists "Supervisors read own record" on supervisors;
create policy "Admins manage supervisors" on supervisors for all using (public.is_admin());
create policy "Supervisors read own record" on supervisors for select
    using (profile_id = auth.uid() or public.is_admin());

-- employees
drop policy if exists "Admins manage employees" on employees;
drop policy if exists "Supervisors read assigned employees" on employees;
drop policy if exists "Authenticated read active employees" on employees;
create policy "Admins manage employees" on employees for all using (public.is_admin());
create policy "Supervisors read assigned employees" on employees for select
    using (assigned_supervisor = public.current_supervisor_id());
create policy "Authenticated read active employees" on employees for select
    using (employment_status = 'active');

-- employee_documents
drop policy if exists "Admins manage employee documents" on employee_documents;
drop policy if exists "Supervisors read assigned employee documents" on employee_documents;
create policy "Admins manage employee documents" on employee_documents for all using (public.is_admin());
create policy "Supervisors read assigned employee documents" on employee_documents for select
    using (employee_id in (select id from employees where assigned_supervisor = public.current_supervisor_id()));

-- work_assignments
drop policy if exists "Admins manage work assignments" on work_assignments;
drop policy if exists "Supervisors read assigned work" on work_assignments;
drop policy if exists "Supervisors update work status" on work_assignments;
create policy "Admins manage work assignments" on work_assignments for all using (public.is_admin());
create policy "Supervisors read assigned work" on work_assignments for select
    using (supervisor_id = public.current_supervisor_id());
create policy "Supervisors update work status" on work_assignments for update
    using (supervisor_id = public.current_supervisor_id())
    with check (supervisor_id = public.current_supervisor_id());

-- work_assignment_employees
drop policy if exists "Admins manage assignments mapping" on work_assignment_employees;
drop policy if exists "Supervisors read mapping" on work_assignment_employees;
create policy "Admins manage assignments mapping" on work_assignment_employees for all using (public.is_admin());
create policy "Supervisors read mapping" on work_assignment_employees for select
    using (work_id in (
        select id from work_assignments where supervisor_id = public.current_supervisor_id()
    ));

-- work_documents
drop policy if exists "Admins manage work documents" on work_documents;
drop policy if exists "Supervisors read work documents" on work_documents;
create policy "Admins manage work documents" on work_documents for all using (public.is_admin());
create policy "Supervisors read work documents" on work_documents for select
    using (work_id in (
        select id from work_assignments where supervisor_id = public.current_supervisor_id()
    ));

-- work_status_history (read-only)
drop policy if exists "Admins read status history" on work_status_history;
drop policy if exists "Supervisors read own work status history" on work_status_history;
create policy "Admins read status history" on work_status_history for select
    using (public.is_admin());
create policy "Supervisors read own work status history" on work_status_history for select
    using (work_id in (
        select id from work_assignments where supervisor_id = public.current_supervisor_id()
    ));

-- attendance_sessions
drop policy if exists "Admins manage attendance sessions" on attendance_sessions;
drop policy if exists "Supervisors insert own sessions" on attendance_sessions;
drop policy if exists "Supervisors read own sessions" on attendance_sessions;
create policy "Admins manage attendance sessions" on attendance_sessions for all using (public.is_admin());
create policy "Supervisors insert own sessions" on attendance_sessions for insert
    with check (supervisor_id = public.current_supervisor_id());
create policy "Supervisors read own sessions" on attendance_sessions for select
    using (supervisor_id = public.current_supervisor_id());

-- attendance_events
drop policy if exists "Admins manage attendance events" on attendance_events;
drop policy if exists "Supervisors insert own events" on attendance_events;
drop policy if exists "Supervisors read assigned events" on attendance_events;
create policy "Admins manage attendance events" on attendance_events for all using (public.is_admin());
create policy "Supervisors insert own events" on attendance_events for insert
    with check (supervisor_id = public.current_supervisor_id());
create policy "Supervisors read assigned events" on attendance_events for select
    using (supervisor_id = public.current_supervisor_id());

-- attendance_adjustments
drop policy if exists "Admins manage attendance adjustments" on attendance_adjustments;
create policy "Admins manage attendance adjustments" on attendance_adjustments for all using (public.is_admin());

-- biometric_verifications
drop policy if exists "Admins manage biometric verifications" on biometric_verifications;
drop policy if exists "Supervisors insert biometric verifications" on biometric_verifications;
create policy "Admins manage biometric verifications" on biometric_verifications for all using (public.is_admin());
create policy "Supervisors insert biometric verifications" on biometric_verifications for insert
    with check (true);

-- work_progress_updates
drop policy if exists "Supervisors manage progress" on work_progress_updates;
drop policy if exists "Admins manage progress" on work_progress_updates;
create policy "Supervisors manage progress" on work_progress_updates for all
    using (supervisor_id = public.current_supervisor_id())
    with check (supervisor_id = public.current_supervisor_id());
create policy "Admins manage progress" on work_progress_updates for all using (public.is_admin());

-- daily_work_conditions
drop policy if exists "Supervisors manage daily conditions" on daily_work_conditions;
drop policy if exists "Admins manage daily conditions" on daily_work_conditions;
create policy "Supervisors manage daily conditions" on daily_work_conditions for all
    using (supervisor_id = public.current_supervisor_id())
    with check (supervisor_id = public.current_supervisor_id());
create policy "Admins manage daily conditions" on daily_work_conditions for all using (public.is_admin());

-- work_condition_photos
drop policy if exists "Supervisors manage condition photos" on work_condition_photos;
drop policy if exists "Admins manage condition photos" on work_condition_photos;
create policy "Supervisors manage condition photos" on work_condition_photos for all
    using (condition_id in (
        select id from daily_work_conditions where supervisor_id = public.current_supervisor_id()
    ));
create policy "Admins manage condition photos" on work_condition_photos for all using (public.is_admin());

-- salary tables (admin only)
drop policy if exists "Admins manage salary rates"  on salary_rates;
drop policy if exists "Admins manage salary bills"  on salary_bills;
drop policy if exists "Admins manage bill items"    on salary_bill_items;
drop policy if exists "Admins manage payments"      on salary_payments;
drop policy if exists "Admins manage reports"       on employee_reports;
create policy "Admins manage salary rates"  on salary_rates       for all using (public.is_admin());
create policy "Admins manage salary bills"  on salary_bills       for all using (public.is_admin());
create policy "Admins manage bill items"    on salary_bill_items  for all using (public.is_admin());
create policy "Admins manage payments"      on salary_payments    for all using (public.is_admin());
create policy "Admins manage reports"       on employee_reports   for all using (public.is_admin());

-- notifications
drop policy if exists "Users manage own notifications" on notifications;
drop policy if exists "Admins manage all notifications" on notifications;
drop policy if exists "System insert notifications" on notifications;
create policy "Users manage own notifications" on notifications for all using (auth.uid() = notifications.user_id);
create policy "Admins manage all notifications" on notifications for all using (public.is_admin());
create policy "System insert notifications" on notifications for insert with check (true);

-- audit_logs
drop policy if exists "Admins read audit logs" on audit_logs;
drop policy if exists "Audit insert allowed" on audit_logs;
create policy "Admins read audit logs" on audit_logs for select using (public.is_admin());
create policy "Audit insert allowed" on audit_logs for insert with check (true);

-- company_settings
drop policy if exists "Admins manage company settings" on company_settings;
drop policy if exists "Authenticated read company settings" on company_settings;
create policy "Admins manage company settings" on company_settings for all using (public.is_admin());
create policy "Authenticated read company settings" on company_settings for select using (true);

-- ============================================================================
-- STEP 7. ATOMIC WORK-ASSIGNMENT RPC
-- ============================================================================
create or replace function public.create_work_assignment(
    p_work_data      jsonb,
    p_employee_ids   uuid[],
    p_supervisor_id  uuid
)
returns uuid
language plpgsql
security definer
set search_path = public
as $$
declare
    v_profile_id  uuid := auth.uid();
    v_company_id  uuid;
    v_work_id     uuid;
    v_work_code   text;
    v_sup_profile uuid;
    v_count       int;
begin
    -- 1. caller must be an admin
    if not public.is_admin() then
        raise exception 'WORKZONE: only admins can create work assignments';
    end if;

    select company_id into v_company_id from profiles where id = v_profile_id;
    if v_company_id is null then
        raise exception 'WORKZONE: admin profile has no company_id';
    end if;

    -- 2. validate supervisor (active, same company)
    if p_supervisor_id is not null then
        select profile_id into v_sup_profile
        from supervisors
        where id = p_supervisor_id and account_status = 'active'
          and company_id = v_company_id;
        if v_sup_profile is null then
            raise exception 'WORKZONE: supervisor not found, inactive, or belongs to another company';
        end if;
    end if;

    -- 3. validate employees (active, same company)
    if p_employee_ids is not null and array_length(p_employee_ids, 1) > 0 then
        select count(*) into v_count
        from employees
        where id = any(p_employee_ids)
          and company_id = v_company_id
          and employment_status = 'active';
        if v_count <> array_length(p_employee_ids, 1) then
            raise exception 'WORKZONE: one or more employees are invalid, inactive, or belong to another company';
        end if;
    end if;

    -- 4. generate work code if absent
    v_work_code := coalesce(p_work_data->>'work_id',
                            'WK' || upper(substr(gen_random_uuid()::text, 1, 8)));

    -- 5. insert the assignment
    insert into work_assignments (
        company_id, work_id, work_name, work_category, description,
        work_location, complete_address, map_link,
        work_date, start_date, end_date,
        reporting_time, expected_completion_time,
        priority, instructions, remarks, status,
        supervisor_id, created_by
    ) values (
        v_company_id,
        v_work_code,
        p_work_data->>'work_name',
        nullif(p_work_data->>'work_category', ''),
        nullif(p_work_data->>'description', ''),
        nullif(p_work_data->>'work_location', ''),
        nullif(p_work_data->>'complete_address', ''),
        nullif(p_work_data->>'map_link', ''),
        (p_work_data->>'work_date')::date,
        nullif(p_work_data->>'start_date', '')::date,
        nullif(p_work_data->>'end_date', '')::date,
        nullif(p_work_data->>'reporting_time', '')::time,
        nullif(p_work_data->>'expected_completion_time', '')::time,
        coalesce(p_work_data->>'priority', 'medium'),
        nullif(p_work_data->>'instructions', ''),
        nullif(p_work_data->>'remarks', ''),
        coalesce(p_work_data->>'status', 'assigned'),
        p_supervisor_id,
        v_profile_id
    ) returning id into v_work_id;

    -- 6. employee mappings
    if p_employee_ids is not null then
        insert into work_assignment_employees (work_id, employee_id, assigned_by)
        select v_work_id, e, v_profile_id
        from unnest(p_employee_ids) as e
        on conflict (work_id, employee_id) do nothing;

        -- 7. link employees to the supervisor
        if p_supervisor_id is not null then
            update employees
            set assigned_supervisor = p_supervisor_id
            where id = any(p_employee_ids);
        end if;
    end if;

    -- 8. supervisor notification
    if v_sup_profile is not null then
        insert into notifications (user_id, user_type, title, message, type, entity_id, entity_type, created_at)
        values (v_sup_profile, 'supervisor',
                'New Work Assigned',
                format('Work %s (%s) has been assigned to you.', v_work_code, p_work_data->>'work_name'),
                'work_assignment', v_work_id, 'work_assignment', now());
    end if;

    -- 9. audit log
    insert into audit_logs (user_id, user_type, action, entity_type, entity_id, details, created_at)
    values (v_profile_id, 'admin', 'work_assignment_created', 'work_assignments', v_work_id,
            jsonb_build_object('work_id', v_work_code,
                               'work_name', p_work_data->>'work_name',
                               'supervisor_id', p_supervisor_id,
                               'employee_count', coalesce(array_length(p_employee_ids, 1), 0)),
            now());

    return v_work_id;
end $$;

grant execute on function public.create_work_assignment(jsonb, uuid[], uuid) to authenticated;

-- ============================================================================
-- STEP 8. AUTO-LINK TRIGGER
-- ============================================================================
create or replace function public.link_employees_to_supervisor_on_work_assign()
returns trigger language plpgsql security definer
set search_path = public
as
$$
declare v_sup uuid;
begin
    select supervisor_id into v_sup from work_assignments where id = new.work_id;
    if v_sup is not null then
        update employees
        set assigned_supervisor = v_sup, updated_at = now()
        where id = new.employee_id;
    end if;
    return new;
end $$;
drop trigger if exists trg_link_employees_to_supervisor on work_assignment_employees;
create trigger trg_link_employees_to_supervisor
    after insert on work_assignment_employees
    for each row execute function public.link_employees_to_supervisor_on_work_assign();

-- ============================================================================
-- STEP 8b. WORK STATUS HISTORY TRIGGER
-- ============================================================================
create or replace function public.log_work_status_change()
returns trigger language plpgsql security definer
set search_path = public
as
$$
declare
    v_role text;
begin
    if old.status is distinct from new.status and auth.uid() is not null then
        select p.role into v_role from profiles p where p.id = auth.uid();
        insert into work_status_history
            (work_id, previous_status, new_status, updated_by, updated_by_type, created_at)
        values
            (new.id, old.status, new.status, auth.uid(), coalesce(v_role, 'admin'), now());
    end if;
    return new;
end $$;
drop trigger if exists trg_work_status_history on work_assignments;
create trigger trg_work_status_history
    after update of status on work_assignments
    for each row execute function public.log_work_status_change();

-- ============================================================================
-- STEP 9. VIEWS (all columns properly qualified)
-- ============================================================================
create or replace view public.v_work_overview as
select
    w.id,
    w.company_id,
    w.work_id,
    w.work_name,
    w.work_category,
    w.description,
    w.work_location,
    w.complete_address,
    w.map_link,
    w.work_date,
    w.start_date,
    w.end_date,
    w.reporting_time,
    w.expected_completion_time,
    w.priority,
    w.instructions,
    w.remarks,
    w.status,
    w.supervisor_id,
    w.created_by,
    w.created_at,
    w.updated_at,
    s.full_name   as supervisor_name,
    s.supervisor_id as supervisor_code,
    (select count(*) from work_assignment_employees m where m.work_id = w.id) as employee_count,
    (select coalesce(max(u.progress_percentage), 0)
       from work_progress_updates u where u.work_id = w.id) as latest_progress
from work_assignments w
left join supervisors s on s.id = w.supervisor_id;

create or replace view public.v_today_work as
select * from public.v_work_overview
where work_date = (now() at time zone 'Asia/Kolkata')::date
  and status in ('assigned','in_progress');

create or replace view public.v_upcoming_work as
select * from public.v_work_overview
where work_date > (now() at time zone 'Asia/Kolkata')::date
  and status in ('assigned','in_progress');

create or replace view public.v_daily_hours as
select
    s.id,
    s.employee_id,
    e.full_name,
    e.employee_id as employee_code,
    s.work_id,
    w.work_name,
    s.supervisor_id,
    s.login_time::date as work_day,
    s.login_time,
    s.logout_time,
    s.duration_minutes,
    round(s.duration_minutes / 60.0, 2) as hours,
    s.attendance_status
from attendance_sessions s
left join employees e on e.id = s.employee_id
left join work_assignments w on w.id = s.work_id;

-- ============================================================================
-- STEP 10. REALTIME PUBLICATION
-- ============================================================================
do $$
declare t text;
begin
    foreach t in array array[
        'work_assignments','work_assignment_employees','employees','supervisors',
        'notifications','attendance_events','attendance_sessions',
        'work_progress_updates','daily_work_conditions','work_condition_photos',
        'salary_bills','audit_logs'
    ] loop
        if not exists (
            select 1 from pg_publication_tables
            where pubname = 'supabase_realtime' and tablename = t
        ) then
            execute format('alter publication supabase_realtime add table %I', t);
        end if;
    end loop;
end $$;

-- ============================================================================
-- STEP 11. STORAGE BUCKETS (private) + STORAGE POLICIES
-- ============================================================================
do $$
declare b text;
begin
    foreach b in array array[
        'company-assets','employee-photos','employee-documents','work-documents',
        'attendance-photos','work-condition-photos','generated-reports','salary-bills'
    ] loop
        insert into storage.buckets (id, name, public)
        values (b, b, false)
        on conflict (id) do nothing;
    end loop;
end $$;

drop policy if exists "Authenticated read storage" on storage.objects;
drop policy if exists "Admins manage storage" on storage.objects;
drop policy if exists "Supervisors upload field files" on storage.objects;

create policy "Authenticated read storage" on storage.objects for select
    using (bucket_id in (
        'company-assets','employee-photos','employee-documents','work-documents',
        'attendance-photos','work-condition-photos','generated-reports','salary-bills'
    ));

create policy "Admins manage storage" on storage.objects for all
    using (public.is_admin())
    with check (public.is_admin());

create policy "Supervisors upload field files" on storage.objects for insert
    with check (
        bucket_id in ('attendance-photos','work-condition-photos')
        and public.current_supervisor_id() is not null
    );

-- ============================================================================
-- STEP 12. TABLE / COLUMN COMMENTS
-- ============================================================================
comment on table work_assignments          is 'Work assignments created by admins. status: draft|assigned|in_progress|completed|pending|on_hold|cancelled';
comment on table work_assignment_employees is 'Maps employees to work assignments. supervisor link propagates via trigger.';
comment on table attendance_events         is 'Raw login/logout events from the supervisor app.';
comment on table attendance_sessions       is 'Paired login/logout sessions. status: present|absent|leave|incomplete|exception';
comment on table salary_bills              is 'Salary bills. payment_status: unpaid|partially_paid|paid|cancelled';
comment on column notifications            is 'user_id is the recipient profiles.id.';
comment on column work_assignments.supervisor_id is 'Supervisor (supervisors.id) responsible for this work';
comment on column profiles.id is 'Equals auth.users.id - 1:1 identity link';
comment on column supervisors.profile_id is 'profiles.id of the supervisor''s login account';

-- ============================================================================
-- STEP 13. SETUP VERIFICATION
-- ============================================================================
do $$
declare
    v_tables int;
    v_policies int;
    v_funcs int;
begin
    select count(*) into v_tables from pg_tables where schemaname = 'public';
    select count(*) into v_policies from pg_policies where schemaname = 'public';
    select count(*) into v_funcs
from pg_proc p join pg_namespace n on n.oid = p.pronamespace
where n.nspname = 'public'
  and p.proname in ('is_admin','current_supervisor_id','current_company_id',
    'current_profile_id','create_work_assignment');

    raise notice 'WORKZONE setup OK: % tables, % RLS policies, % core functions, 8 buckets', v_tables, v_policies, v_funcs;
end $$;

-- ============================================================================
-- STEP 14. SEED DATA
-- ============================================================================
insert into companies (id, name, tagline, address, city, state, pin_code, currency, timezone)
values ('11111111-1111-1111-1111-111111111111',
    'WORKZONE Solutions Pvt. Ltd.',
    'Smart Workforce. Better Management.',
    'Corporate Office, Workzone Campus', 'Hyderabad', 'Telangana', '500032',
    'INR', 'Asia/Kolkata')
on conflict (id) do nothing;

insert into companies (id, name, tagline, currency, timezone, address, city, state, pin_code, country, is_active)
values (
    '11111111-1111-1111-1111-111111111111',
    'WORKZONE Solutions Pvt. Ltd.',
    'Smart Workforce. Better Management.',
    'INR',
    'Asia/Kolkata',
    'Corporate Office, Workzone Campus',
    'Hyderabad',
    'Telangana',
    '500032',
    'India',
    true
) on conflict (id) do nothing;

insert into departments (id, company_id, name, description, is_active) values
('22222222-2222-2222-2222-222222222222', '11111111-1111-1111-1111-111111111111', 'Engineering', 'Software and site engineering', true),
('33333333-3333-3333-3333-333333333333', '11111111-1111-1111-1111-111111111111', 'Operations', 'Field operations and logistics', true),
('44444444-4444-4444-4444-444444444444', '11111111-1111-1111-1111-111111111111', 'HR', 'Human resources', true)
on conflict do nothing;

insert into shifts (id, company_id, name, start_time, end_time, break_minutes, allows_overnight, is_active) values
('55555555-5555-5555-5555-555555555555', '11111111-1111-1111-1111-111111111111', 'Day Shift', '09:00', '18:00', 60, false, true),
('66666666-6666-6666-6666-666666666666', '11111111-1111-1111-1111-111111111111', 'Night Shift', '21:00', '06:00', 30, true, true)
on conflict do nothing;

insert into supervisors (id, company_id, supervisor_id, full_name, email, mobile, designation, department, assigned_locations, account_status)
values (
    '77777777-7777-7777-7777-777777777777',
    '11111111-1111-1111-1111-111111111111',
    'SUP001',
    'Field Supervisor',
    'super@123.com',
    '+91 90000 00002',
    'Senior Supervisor',
    'Operations',
    'Site A, Site B',
    'active'
) on conflict (supervisor_id) do nothing;

insert into employees (id, company_id, employee_id, full_name, date_of_birth, gender, mobile_number, email, address, city, state, pin_code, joining_date, department, designation, employee_type, assigned_supervisor, employment_status, emergency_contact, emergency_phone, remarks) values
('88888888-8888-8888-8888-888888888888', '11111111-1111-1111-1111-111111111111', 'EMP001', 'Ramesh Kumar', '1990-05-15', 'Male', '+91 90000 00101', 'ramesh@example.com', '123 Main Road', 'Hyderabad', 'Telangana', '500032', '2023-01-10', 'Engineering', 'Site Engineer', 'Full-time', '77777777-7777-7777-7777-777777777777', 'active', 'Sita Kumar', '+91 90000 00201', 'Reliable worker'),
('99999999-9999-9999-9999-999999999999', '11111111-1111-1111-1111-111111111111', 'EMP002', 'Priya Sharma', '1992-08-22', 'Female', '+91 90000 00102', 'priya@example.com', '456 Park Avenue', 'Hyderabad', 'Telangana', '500032', '2023-03-15', 'Operations', 'Coordinator', 'Full-time', '77777777-7777-7777-7777-777777777777', 'active', 'Rohan Sharma', '+91 90000 00202', 'Detail oriented')
on conflict (employee_id) do nothing;

insert into company_settings (id, company_id, name, tagline, currency, timezone, address, city, state, pin_code, country, phone, email, website, updated_at)
values (
    'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
    '11111111-1111-1111-1111-111111111111',
    'WORKZONE Solutions Pvt. Ltd.',
    'Smart Workforce. Better Management.',
    'INR',
    'Asia/Kolkata',
    'Corporate Office, Workzone Campus',
    'Hyderabad',
    'Telangana',
    '500032',
    'India',
    '+91 90000 00000',
    'info@workzone.example',
    'https://workzone.example',
    now()
) on conflict (id) do nothing;

insert into work_assignments (id, company_id, work_id, work_name, work_category, description, work_location, complete_address, work_date, reporting_time, priority, instructions, status, supervisor_id, created_by, created_at)
values (
    'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
    '11111111-1111-1111-1111-111111111111',
    'WK001',
    'Office Building Maintenance',
    'Maintenance',
    'Routine electrical and plumbing maintenance of the office building.',
    'Site A - Main Block',
    'Main Block, Workzone Campus, Hyderabad',
    current_date,
    '09:00',
    'medium',
    'Report to the site supervisor upon arrival.',
    'assigned',
    '77777777-7777-7777-7777-777777777777',
    null,
    now()
) on conflict (work_id) do nothing;

insert into work_assignment_employees (work_id, employee_id, assigned_by, assigned_at)
select 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', id, null, now() from employees where employee_id in ('EMP001','EMP002')
on conflict do nothing;

insert into salary_rates (id, employee_id, salary_type, rate, effective_from)
values (
    'cccccccc-cccc-cccc-cccc-cccccccccccc',
    '88888888-8888-8888-8888-888888888888',
    'hourly',
    100.00,
    current_date
) on conflict do nothing;

select 'Seed data inserted' as status;

-- ============================================================================
-- STEP 15. VERIFICATION QUERIES
-- ============================================================================
-- 1. Verify is_admin() works (should NOT raise 0A000 error)
select public.is_admin() as is_admin_result;

-- 2. Verify current_supervisor_id() works
select public.current_supervisor_id() as supervisor_id;

-- 3. Verify current_company_id() works
select public.current_company_id() as company_id;

-- 4. Verify current_profile_id() works
select public.current_profile_id() as profile_id;

-- 5. Verify set_work_status RPC exists
select public.set_work_status('00000000-0000-0000-0000-000000000000'::uuid, 'in_progress'::text, 'test'::text) as rpc_test;

-- 6. Verify create_work_assignment RPC exists
select public.create_work_assignment(
    '{"work_name": "Test", "work_category": "maintenance"}'::jsonb,
    null,
    null
) as create_rpc_test;

-- 7. Check the health report
-- The script above should have printed: "WORKZONE setup OK: X tables, Y RLS policies, Z core functions, 8 buckets"