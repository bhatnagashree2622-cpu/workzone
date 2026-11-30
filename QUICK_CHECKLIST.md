# Quick Checklist for Chart Issues

## Immediate Checks (Run in browser console)

### 1. Verify Chart.js is loaded
```javascript
typeof Chart !== "undefined"
// Should: true
// If: false → Chart.js CDN not loading
```

### 2. Check if charts are initializing
Look at the canvas elements in the DOM:
```javascript
// Check a specific canvas
document.querySelector('[data-wz-chart="line"]')
// Should show data-wz-labels and data-wz-data attributes

// Check all chart canvases
document.querySelectorAll('[data-wz-chart]')
// Should return 4 canvases (line, doughnut, bar, doughnut)
```

### 3. Look for console errors
Open F12 → Console and look for:
- `"Chart.js failed to load - charts cannot be rendered."`
- Any `SyntaxError` or `ReferenceError`
- `initCharts()` being called

## Database Data Checks

### 4. Verify data exists in Supabase tables

Run these via Supabase SQL editor or app:

```sql
-- Attendance events (for monthly attendance chart)
SELECT count(*) FROM attendance_events;

-- Work assignments (for work status doughnut)
SELECT count(*), status FROM work_assignments GROUP BY status;

-- Employees (for department bar chart)
SELECT count(*), department FROM employees GROUP BY department;

-- Salary bills (for paid vs pending)
SELECT count(*), payment_status FROM salary_bills GROUP BY payment_status;
```

### 5. If tables are empty:
- Add sample data via Supabase dashboard
- Or run demo account setup scripts

## Range Filter Notes

### 6. Monthly attendance chart
- **Always shows 12-month window** regardless of range selector
- Range filter (today/week/month/custom) only affects work status & department charts
- Test: With `range=today`, historical attendance should still show

### 7. Work status chart
- Uses the page's range filter
- Queries `work_assignments` table with date filter
- Shows distribution of: drafted/assigned/accepted/in_progress/completed

## If Nothing Helps

### 7. Check browser compatibility
- Chart.js v4+ requires modern browsers
- Ensure no CSP blocking the CDN
- Try incognito mode to rule out extensions

### 8. Disable browser extensions temporarily
- Ad blockers can block Chart.js CDN
- Privacy extensions may interfere

### 9. Clear browser cache
- Sometimes stale JS files cause issues
- Hard refresh: Ctrl+F5 (Cmd+Shift+R on Mac)