# 🎓 Smart Classroom Attendance System

A complete web-based attendance management system built with Python Flask + SQLite.

## 📁 Folder Structure

```
smart_attendance/
├── app.py                  ← Main Flask application (all routes)
├── database.py             ← DB setup, schema, seed data
├── requirements.txt        ← Python dependencies
├── attendance.db           ← SQLite database (auto-created)
│
├── templates/
│   ├── login.html                  ← Login page (all roles)
│   ├── admin_dashboard.html        ← Admin panel
│   ├── teacher_dashboard.html      ← Teacher panel
│   ├── student_dashboard.html      ← Student panel
│   └── attendance_records.html     ← Full attendance log
│
└── static/
    └── css/
        └── style.css               ← Dark industrial UI theme
```

## 🚀 Setup & Run

```bash
# 1. Install dependencies
pip install flask

# 2. Run the app (auto-creates DB + seeds demo data)
python app.py

# 3. Open browser
# http://localhost:5000
```

## 🔑 Demo Login Accounts

| Role    | Email                | Password    |
|---------|----------------------|-------------|
| Admin   | admin@school.com     | admin123    |
| Teacher | priya@school.com     | teacher123  |
| Teacher | rahul@school.com     | teacher123  |
| Student | aarav@school.com     | student123  |
| Student | sneha@school.com     | student123  |
| Student | rohan@school.com     | student123  |

## 📊 Database Tables

```sql
users            -- All users (admin/teacher/student)
students         -- Student-specific info (class, etc.)
subjects         -- Course subjects with course codes
teacher_subjects -- Teacher ↔ Subject assignment mapping
timetable        -- Schedule (subject, start_time, end_time)
attendance       -- Records (student, subject, date, verified)
```

## 🤖 Face Recognition Integration (API)

The system exposes REST endpoints for the face recognition module:

### Mark Student Attendance (verified=0, temporary)
```bash
POST /api/mark_attendance
Content-Type: application/json

{ "student_id": 3, "scan_type": "student" }
```

### Verify Attendance (Teacher scanned → verified=1)
```bash
POST /api/mark_attendance
Content-Type: application/json

{ "student_id": 2, "scan_type": "teacher" }
```

### Cleanup Unverified (Teacher not detected)
```bash
POST /api/cleanup_unverified
Content-Type: application/json

{ "subject_id": 1 }
```

### Get Current Active Subject
```bash
GET /api/current_subject
```

## 🕐 Attendance Logic

1. **Student scans** → `verified = 0` (temporary, saved to DB)
2. **Teacher scans** → all records for that slot → `verified = 1` (confirmed)
3. **No teacher detected** → call `/api/cleanup_unverified` → deletes all `verified=0` records
4. **Subject detection** → auto-detected from current time using timetable

## 🖥️ Dashboard Features

### Admin
- Add/remove students
- Add subjects (name + course code)
- Assign teachers to subjects
- Create/remove timetable slots
- View all attendance records with filters

### Teacher
- View assigned subjects
- View student list
- View attendance records per subject (verified/pending)
- See total verified lecture count

### Student
- View subject-wise attendance percentage
- Progress bar (green ≥75%, yellow ≥60%, red <60%)
- Drill-down per subject with recent records
- Read-only (cannot edit anything)
