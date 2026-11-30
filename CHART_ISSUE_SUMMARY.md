# Chart Issue Summary - Attendance & Work Assignment Analytics

## Problem
Attendance analytics and work assignment analytics charts are not showing data. The display shows "big show small and user friendly" - which describes the user-friendly fallback messages that appear when charts cannot render.

## Root Cause Analysis

The dashboard charts follow this data flow:

1. **Backend** (`backend/routes/dashboard.py:_build_charts()`):
   - Queries Supabase: `attendance_events`, `work_assignments`, `employees`, `salary_bills`
   - Returns chart data as JSON arrays via `charts` dict
   - Monthly attendance: 12-month fixed window (not affected by range filter)
   - Work status/department: use the page's range filter (today/week/month/custom)

2. **Template** (`templates/dashboard.html`):
   - Renders `<canvas>` elements with `data-wz-chart`, `data-wz-labels`, `data-wz-data` attributes
   - Uses **single quotes** around `| tojson` (correct - see test `test_no_template_puts_tojson_in_double_quoted_attribute`)
   - Shows fallback `div.canvas-placeholder` when `charts.labels | length == 0`

3. **Frontend** (`static/js/workzone.js:initCharts()`):
   - Reads `data-wz-*` attributes and parses with `JSON.parse()`
   - Each canvas initialized in its own `try/catch` (one failure won't kill others)
   - If `typeof Chart === "undefined"` → shows "Chart unavailable" for all charts
   - On error → `showChartLoadError()` creates placeholder with "Chart unavailable" text

## User-Visible Symptoms

The phrase "big show small and user friendly" describes these fallback states:

| Situation | Message Shown | Cause |
|---|---|---|
| No attendance events | `"No attendance data yet"` | `charts.monthly_attendance.labels` is empty |
| No work assignments | `"No work data yet"` | `charts.work_status.labels` is empty |
| Chart.js CDN failure | `"Chart unavailable"` | `typeof Chart === "undefined"` |
| Empty data (any chart) | `"No attendance data yet"` / `"No work data yet"` | Backend returned empty arrays |

## All Code Tests Pass

✅ All 9 dashboard chart tests pass, including:
- Double-quoted `tojson` regression test (attributes use single quotes ✓)
- 12-month attendance chart with `range=today` ✓
- Work status doughnut has data ✓
- `tojson` not in double-quoted attributes ✓
- Per-canvas try/catch independence ✓

## Troubleshooting Steps

### 1. Check Browser Console (F12)
Look for these key messages:
- `"Chart.js failed to load - charts cannot be rendered."` → Chart.js CDN issue
- No errors but charts empty → Database has no data

### 2. Verify Chart.js Loading
In the browser console, run:
```javascript
typeof Chart !== "undefined"  // Should return true
```
If `false`, the Chart.js CDN is blocked or not loading.

### 3. Check Database Data
The charts need data in these Supabase tables:
- `attendance_events` - for the monthly attendance line chart
- `work_assignments` - for the work status doughnut chart
- `employees` - for department distribution bar chart
- `salary_bills` - for salary paid vs pending doughnut

Run these Supabase queries to check:
```sql
-- Check attendance events count
SELECT count(*) FROM attendance_events;

-- Check work assignments count  
SELECT count(*), status FROM work_assignments GROUP BY status;

-- Check employees count
SELECT count(*), department FROM employees GROUP BY department;

-- Check salary bills
SELECT count(*), payment_status FROM salary_bills GROUP BY payment_status;
```

### 4. Verify Range Filter Impact
Note: The **monthly attendance** chart always shows 12-month data (ignores the range filter).
The **work status** and **department** charts use the selected range (today/week/month/custom).

If using `range=today` and there's no today's data, the 12-month attendance chart should still show historical data (verified by test `test_attendance_chart_spans_12_months_not_just_today`).

### 5. Check for JavaScript Errors
Any unhandled error on the page could prevent `initCharts()` from running. Check the full console output for:
- Syntax errors in other scripts
- Failed fetches
- CSP blocking Chart.js CDN

## Quick Fixes

### If database is empty:
Insert sample data into the relevant Supabase tables, or use the demo account setup.

### If Chart.js CDN is blocked:
- Check network restrictions / firewall
- Consider hosting Chart.js locally as a fallback
- Add Chart.js CDN to allowed list

### If specific chart is empty:
- The template shows `{% if charts.labels | length == 0 %}No data yet{% endif %}` 
- This is correct behavior - add data to the database

## Code Integrity

The single-quote attribute pattern is correct (regression tested):
```html
<!-- Correct: single quotes - tojson escapes both ' and " -->
data-wz-labels='{{ charts.monthly_attendance.labels | tojson }}'

<!-- Would break: double quotes - JSON delimiters terminate attribute early -->
<!-- data-wz-labels="[[ charts.monthly_attendance.labels | tojson ]]" --> (NOT USED)