-- =============================================================================
-- WORKZONE - Seed Data (Demo / Development)
-- Run via Supabase SQL editor or the /auth/provision-demo endpoint.
-- =============================================================================

-- 1. Default company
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

-- 2. Departments
insert into departments (id, company_id, name, description, is_active) values
('22222222-2222-2222-2222-222222222222', '11111111-1111-1111-1111-111111111111', 'Engineering', 'Software and site engineering', true),
('33333333-3333-3333-3333-333333333333', '11111111-1111-1111-1111-111111111111', 'Operations', 'Field operations and logistics', true),
('44444444-4444-4444-4444-444444444444', '11111111-1111-1111-1111-111111111111', 'HR', 'Human resources', true)
on conflict do nothing;

-- 3. Shifts
insert into shifts (id, company_id, name, start_time, end_time, break_minutes, allows_overnight, is_active) values
('55555555-5555-5555-5555-555555555555', '11111111-1111-1111-1111-111111111111', 'Day Shift', '09:00', '18:00', 60, false, true),
('66666666-6666-6666-6666-666666666666', '11111111-1111-1111-1111-111111111111', 'Night Shift', '21:00', '06:00', 30, true, true)
on conflict do nothing;

-- Note: Supabase Auth users (admin@123.com, super@123.com) and profiles
-- are created via the /auth/provision-demo endpoint (service role) because
-- passwords must never be stored in plain text.

-- 4. Sample supervisor (will be linked to auth user via provision-demo)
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

-- 5. Sample employees
insert into employees (id, company_id, employee_id, full_name, date_of_birth, gender, mobile_number, email, address, city, state, pin_code, joining_date, department, designation, employee_type, assigned_supervisor, employment_status, emergency_contact, emergency_phone, remarks) values
('88888888-8888-8888-8888-888888888888', '11111111-1111-1111-1111-111111111111', 'EMP001', 'Ramesh Kumar', '1990-05-15', 'Male', '+91 90000 00101', 'ramesh@example.com', '123 Main Road', 'Hyderabad', 'Telangana', '500032', '2023-01-10', 'Engineering', 'Site Engineer', 'Full-time', '77777777-7777-7777-7777-777777777777', 'active', 'Sita Kumar', '+91 90000 00201', 'Reliable worker'),
('99999999-9999-9999-9999-999999999999', '11111111-1111-1111-1111-111111111111', 'EMP002', 'Priya Sharma', '1992-08-22', 'Female', '+91 90000 00102', 'priya@example.com', '456 Park Avenue', 'Hyderabad', 'Telangana', '500032', '2023-03-15', 'Operations', 'Coordinator', 'Full-time', '77777777-7777-7777-7777-777777777777', 'active', 'Rohan Sharma', '+91 90000 00202', 'Detail oriented')
on conflict (employee_id) do nothing;

-- 6. Company settings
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

-- 7. Sample work assignment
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

-- 8. Sample salary rate
insert into salary_rates (id, employee_id, salary_type, rate, effective_from)
values (
    'cccccccc-cccc-cccc-cccc-cccccccccccc',
    '88888888-8888-8888-8888-888888888888',
    'hourly',
    100.00,
    current_date
) on conflict do nothing;

-- Done
select 'Seed data inserted' as status;
