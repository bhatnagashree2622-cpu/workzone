# WORKZONE - Supervisor Guide (Mobile App)

## Login

Demo credentials:
- Email: `super@123.com`
- Password: `super123`

## Screens

1. **Login** — Supervisor authentication via Supabase Auth.
2. **Home Dashboard** — Supervisor name/ID, today's date, assigned employee count, today's work count, completed/pending works, attendance summary, recent notifications, today's assigned work cards.
3. **Today's Work** — List of work assignments for today (read-only; supervisors cannot edit admin's original work info).
4. **Work Details** — Full work information: ID, name, description, location, map link, date, reporting time, assigned employees, documents, instructions. Option to submit progress updates.
5. **Employee Selection** — Searchable list of assigned employees.
6. **Login Attendance** — Select date/work/employee, open live camera, capture fresh photo, preview/retake, biometric verification, submit. Photo uploaded to private Supabase Storage.
7. **Logout Attendance** — Same flow as login; requires matching login session.
8. **Attendance History** — Filter by employee/date/work; view photos full-screen.
9. **Daily Working Conditions** — Submit daily work condition report with live camera photos.
10. **Working Condition History** — List of submitted condition reports.
11. **Notifications** — Receive work assignment and attendance alerts.
12. **Profile** — Supervisor profile details.
13. **Settings** — Biometric, location, notifications, logout.

## Attendance Flow

1. Select date.
2. Select assigned work.
3. Select employee.
4. Display employee information.
5. Select LOGIN or LOGOUT.
6. Open live camera (gallery not allowed).
7. Capture fresh photograph.
8. Preview and retake if required.
9. Complete biometric verification (Android BiometricPrompt).
10. Submit attendance — saved to Supabase with server timestamp.
11. Synchronizes with admin website in realtime.

## Photo Watermark

Each attendance photo is watermarked with: company name, employee name, employee ID, work ID, attendance type, date, time, supervisor ID. Watermark is not treated as proof of authenticity.

## Biometric Verification

Uses Android biometric authentication. Raw fingerprint images are never stored. Only verification metadata is kept. A fallback exception workflow requires authorized review when biometrics are unavailable or fail.

## Restrictions (Supervisors MUST NOT)

- Edit employee personal details.
- Change assigned work information.
- Modify attendance timestamps.
- Change salary details.
- Generate salary bills.
- Access unauthorized employee records.
- Delete attendance events.

All permissions enforced via Supabase RLS.
