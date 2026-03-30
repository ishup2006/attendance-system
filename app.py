"""
Smart Classroom Attendance Web System
Main Flask Application
"""

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from database import init_db, get_db
from datetime import datetime, date
import hashlib
import os
import cv2
import base64
import numpy as np
from face_recognition_module import FaceRecognitionEngine

app = Flask(__name__)
app.secret_key = 'smart_attendance_secret_key_2024'

# Initialize Face Recognition Engine
try:
    face_engine = FaceRecognitionEngine(encodings_dir='face_encodings')
except Exception as e:
    print(f"⚠️ Face recognition not available: {e}")
    face_engine = None

# ─────────────────────────────────────────────
# UTILITY FUNCTIONS
# ─────────────────────────────────────────────

def hash_password(password):
    """Hash password using SHA-256"""
    return hashlib.sha256(password.encode()).hexdigest()

def login_required(role=None):
    """Check if user is logged in with optional role check"""
    if 'user_id' not in session:
        return False
    if role and session.get('role') != role:
        return False
    return True

def get_current_subject():
    """Detect current subject based on current time from timetable"""
    db = get_db()
    now = datetime.now().strftime('%H:%M')
    subject = db.execute("""
        SELECT t.id, t.subject_id, s.name, s.course_code, t.start_time, t.end_time
        FROM timetable t
        JOIN subjects s ON t.subject_id = s.subject_id
        WHERE t.start_time <= ? AND t.end_time >= ?
    """, (now, now)).fetchone()
    db.close()
    return subject

# ─────────────────────────────────────────────
# AUTH ROUTES
# ─────────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for(f"{session['role']}_dashboard"))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE email = ? AND password = ?",
            (username, hash_password(password))
        ).fetchone()
        db.close()

        if user:
            session['user_id'] = user['id']
            session['name'] = user['name']
            session['role'] = user['role']
            session['email'] = user['email']
            return redirect(url_for(f"{user['role']}_dashboard"))
        else:
            flash('Invalid credentials. Please try again.', 'error')

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ─────────────────────────────────────────────
# ADMIN ROUTES
# ─────────────────────────────────────────────

@app.route('/admin')
def admin_dashboard():
    if not login_required('admin'):
        return redirect(url_for('login'))

    db = get_db()
    students = db.execute("SELECT * FROM students ORDER BY name").fetchall()
    subjects = db.execute("SELECT * FROM subjects ORDER BY name").fetchall()
    teachers = db.execute("SELECT * FROM users WHERE role='teacher' ORDER BY name").fetchall()
    timetable = db.execute("""
        SELECT t.id, s.name as subject_name, s.course_code,
               t.start_time, t.end_time,
               u.name as teacher_name
        FROM timetable t
        JOIN subjects s ON t.subject_id = s.subject_id
        LEFT JOIN teacher_subjects ts ON ts.subject_id = s.subject_id
        LEFT JOIN users u ON u.id = ts.teacher_id
        ORDER BY t.start_time
    """).fetchall()

    # Attendance summary
    attendance_summary = db.execute("""
        SELECT s.name as subject_name, s.course_code,
               COUNT(a.id) as total_records,
               SUM(CASE WHEN a.verified = 1 THEN 1 ELSE 0 END) as verified_count
        FROM subjects s
        LEFT JOIN attendance a ON a.subject_id = s.subject_id
        GROUP BY s.subject_id
    """).fetchall()

    db.close()
    return render_template('admin_dashboard.html',
                           students=students,
                           subjects=subjects,
                           teachers=teachers,
                           timetable=timetable,
                           attendance_summary=attendance_summary)

@app.route('/admin/add_student', methods=['POST'])
def add_student():
    if not login_required('admin'):
        return redirect(url_for('login'))

    name = request.form.get('name', '').strip()
    student_class = request.form.get('student_class', '').strip()
    email = request.form.get('email', '').strip()
    password = request.form.get('password', '').strip()

    if not all([name, student_class, email, password]):
        flash('All fields are required.', 'error')
        return redirect(url_for('admin_dashboard'))

    db = get_db()
    try:
        # Add to users table
        db.execute(
            "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, 'student')",
            (name, email, hash_password(password))
        )
        user_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]

        # Add to students table
        db.execute(
            "INSERT INTO students (student_id, name, class) VALUES (?, ?, ?)",
            (user_id, name, student_class)
        )
        db.commit()
        flash(f'Student "{name}" added successfully!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Error: {str(e)}', 'error')
    finally:
        db.close()

    return redirect(url_for('admin_dashboard'))

@app.route('/admin/remove_student/<int:student_id>', methods=['POST'])
def remove_student(student_id):
    if not login_required('admin'):
        return redirect(url_for('login'))

    db = get_db()
    try:
        db.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
        db.execute("DELETE FROM users WHERE id = ?", (student_id,))
        db.execute("DELETE FROM attendance WHERE student_id = ?", (student_id,))
        db.commit()
        flash('Student removed successfully.', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Error: {str(e)}', 'error')
    finally:
        db.close()

    return redirect(url_for('admin_dashboard'))

@app.route('/admin/add_subject', methods=['POST'])
def add_subject():
    if not login_required('admin'):
        return redirect(url_for('login'))

    name = request.form.get('name', '').strip()
    course_code = request.form.get('course_code', '').strip()

    if not all([name, course_code]):
        flash('Subject name and course code are required.', 'error')
        return redirect(url_for('admin_dashboard'))

    db = get_db()
    try:
        db.execute("INSERT INTO subjects (name, course_code) VALUES (?, ?)", (name, course_code))
        db.commit()
        flash(f'Subject "{name}" added successfully!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Error adding subject: {str(e)}', 'error')
    finally:
        db.close()

    return redirect(url_for('admin_dashboard'))

@app.route('/admin/assign_teacher', methods=['POST'])
def assign_teacher():
    if not login_required('admin'):
        return redirect(url_for('login'))

    teacher_id = request.form.get('teacher_id')
    subject_id = request.form.get('subject_id')

    db = get_db()
    try:
        # Remove existing assignment for this subject
        db.execute("DELETE FROM teacher_subjects WHERE subject_id = ?", (subject_id,))
        db.execute("INSERT INTO teacher_subjects (teacher_id, subject_id) VALUES (?, ?)",
                   (teacher_id, subject_id))
        db.commit()
        flash('Teacher assigned successfully!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Error: {str(e)}', 'error')
    finally:
        db.close()

    return redirect(url_for('admin_dashboard'))

@app.route('/admin/add_timetable', methods=['POST'])
def add_timetable():
    if not login_required('admin'):
        return redirect(url_for('login'))

    subject_id = request.form.get('subject_id')
    start_time = request.form.get('start_time')
    end_time = request.form.get('end_time')

    if not all([subject_id, start_time, end_time]):
        flash('All timetable fields are required.', 'error')
        return redirect(url_for('admin_dashboard'))

    db = get_db()
    try:
        db.execute(
            "INSERT INTO timetable (subject_id, start_time, end_time) VALUES (?, ?, ?)",
            (subject_id, start_time, end_time)
        )
        db.commit()
        flash('Timetable entry added!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Error: {str(e)}', 'error')
    finally:
        db.close()

    return redirect(url_for('admin_dashboard'))

@app.route('/admin/remove_timetable/<int:entry_id>', methods=['POST'])
def remove_timetable(entry_id):
    if not login_required('admin'):
        return redirect(url_for('login'))

    db = get_db()
    db.execute("DELETE FROM timetable WHERE id = ?", (entry_id,))
    db.commit()
    db.close()
    flash('Timetable entry removed.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/attendance_records')
def admin_attendance_records():
    if not login_required('admin'):
        return redirect(url_for('login'))

    db = get_db()
    records = db.execute("""
        SELECT a.id, st.name as student_name, s.name as subject_name,
               s.course_code, a.date, a.time, a.status, a.verified
        FROM attendance a
        JOIN students st ON st.student_id = a.student_id
        JOIN subjects s ON s.subject_id = a.subject_id
        ORDER BY a.date DESC, a.time DESC
        LIMIT 200
    """).fetchall()
    db.close()
    return render_template('attendance_records.html', records=records)

# ─────────────────────────────────────────────
# TEACHER ROUTES
# ─────────────────────────────────────────────

@app.route('/teacher')
def teacher_dashboard():
    if not login_required('teacher'):
        return redirect(url_for('login'))

    teacher_id = session['user_id']
    db = get_db()

    # Subjects assigned to this teacher
    subjects = db.execute("""
        SELECT s.subject_id, s.name, s.course_code
        FROM subjects s
        JOIN teacher_subjects ts ON ts.subject_id = s.subject_id
        WHERE ts.teacher_id = ?
    """, (teacher_id,)).fetchall()

    subject_ids = [s['subject_id'] for s in subjects]

    # All students
    students = db.execute("SELECT * FROM students ORDER BY name").fetchall()

    # Attendance records for teacher's subjects
    attendance_records = []
    attendance_stats = []

    for subj in subjects:
        records = db.execute("""
            SELECT a.id, st.name as student_name, a.date, a.time, a.status, a.verified
            FROM attendance a
            JOIN students st ON st.student_id = a.student_id
            WHERE a.subject_id = ?
            ORDER BY a.date DESC, a.time DESC
            LIMIT 50
        """, (subj['subject_id'],)).fetchall()

        # Stats per subject
        total = db.execute(
            "SELECT COUNT(DISTINCT date) FROM attendance WHERE subject_id = ? AND verified = 1",
            (subj['subject_id'],)
        ).fetchone()[0]

        attendance_stats.append({
            'subject': subj,
            'total_lectures': total,
            'records': records
        })

    db.close()
    return render_template('teacher_dashboard.html',
                           subjects=subjects,
                           students=students,
                           attendance_stats=attendance_stats)

# ─────────────────────────────────────────────
# STUDENT ROUTES
# ─────────────────────────────────────────────

@app.route('/student')
def student_dashboard():
    if not login_required('student'):
        return redirect(url_for('login'))

    student_id = session['user_id']
    db = get_db()

    # Get student info
    student = db.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()

    # Subject-wise attendance percentage
    subjects = db.execute("SELECT * FROM subjects").fetchall()
    attendance_data = []

    for subj in subjects:
        # Total verified lectures for this subject
        total_lectures = db.execute("""
            SELECT COUNT(DISTINCT date) FROM attendance
            WHERE subject_id = ? AND verified = 1
        """, (subj['subject_id'],)).fetchone()[0]

        # Lectures student attended (verified)
        attended = db.execute("""
            SELECT COUNT(*) FROM attendance
            WHERE student_id = ? AND subject_id = ? AND verified = 1 AND status = 'present'
        """, (student_id, subj['subject_id'])).fetchone()[0]

        percentage = round((attended / total_lectures * 100), 1) if total_lectures > 0 else 0

        # Recent records
        recent = db.execute("""
            SELECT date, time, status, verified FROM attendance
            WHERE student_id = ? AND subject_id = ?
            ORDER BY date DESC, time DESC LIMIT 10
        """, (student_id, subj['subject_id'])).fetchall()

        attendance_data.append({
            'subject': subj,
            'total_lectures': total_lectures,
            'attended': attended,
            'percentage': percentage,
            'recent': recent
        })

    db.close()
    return render_template('student_dashboard.html',
                           student=student,
                           attendance_data=attendance_data)

# ─────────────────────────────────────────────
# ATTENDANCE API (for face recognition system)
# ─────────────────────────────────────────────

@app.route('/api/mark_attendance', methods=['POST'])
def mark_attendance():
    """
    Called by face recognition system.
    Expects JSON: { "student_id": int, "scan_type": "student"|"teacher" }
    """
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    student_id = data.get('student_id')
    scan_type = data.get('scan_type', 'student')

    # Detect current subject from timetable
    current_subject = get_current_subject()
    if not current_subject:
        return jsonify({'error': 'No active class at this time'}), 400

    subject_id = current_subject['subject_id']
    now = datetime.now()
    today = now.strftime('%Y-%m-%d')
    current_time = now.strftime('%H:%M:%S')

    db = get_db()

    if scan_type == 'student':
        # Check student exists
        student = db.execute(
            "SELECT * FROM students WHERE student_id = ?", (student_id,)
        ).fetchone()

        if not student:
            db.close()
            return jsonify({'error': 'Student not found'}), 404

        # Check if already marked today for this subject
        existing = db.execute("""
            SELECT id FROM attendance
            WHERE student_id = ? AND subject_id = ? AND date = ?
        """, (student_id, subject_id, today)).fetchone()

        if existing:
            db.close()
            return jsonify({'message': 'Already marked for today'}), 200

        # Insert with verified = 0 (temporary)
        db.execute("""
            INSERT INTO attendance (student_id, subject_id, date, time, status, verified)
            VALUES (?, ?, ?, ?, 'present', 0)
        """, (student_id, subject_id, today, current_time))
        db.commit()
        db.close()
        return jsonify({'message': 'Attendance marked (pending verification)', 'verified': 0})

    elif scan_type == 'teacher':
        # Teacher scanned — verify all temporary attendance for this slot
        db.execute("""
            UPDATE attendance
            SET verified = 1
            WHERE subject_id = ? AND date = ? AND verified = 0
        """, (subject_id, today))
        db.commit()
        db.close()
        return jsonify({'message': 'All attendance verified for this class'})

    db.close()
    return jsonify({'error': 'Invalid scan type'}), 400

@app.route('/api/cleanup_unverified', methods=['POST'])
def cleanup_unverified():
    """
    Called when class ends and teacher was not detected.
    Deletes all unverified (temporary) attendance for today's subject.
    """
    current_subject = get_current_subject()
    if not current_subject:
        # Clean up based on last completed slot
        data = request.get_json() or {}
        subject_id = data.get('subject_id')
    else:
        subject_id = current_subject['subject_id']

    if not subject_id:
        return jsonify({'error': 'No subject specified'}), 400

    today = date.today().strftime('%Y-%m-%d')
    db = get_db()
    deleted = db.execute("""
        DELETE FROM attendance
        WHERE subject_id = ? AND date = ? AND verified = 0
    """, (subject_id, today)).rowcount
    db.commit()
    db.close()
    return jsonify({'message': f'Deleted {deleted} unverified records'})

@app.route('/api/current_subject')
def current_subject_api():
    """Returns the currently active subject based on time"""
    subject = get_current_subject()
    if subject:
        return jsonify({
            'subject_id': subject['subject_id'],
            'name': subject['name'],
            'course_code': subject['course_code'],
            'start_time': subject['start_time'],
            'end_time': subject['end_time']
        })
    return jsonify({'message': 'No active class right now'}), 404

# ─────────────────────────────────────────────
# FACE RECOGNITION ROUTES
# ─────────────────────────────────────────────

@app.route('/student/face_enrollment')
def face_enrollment():
    """Student face enrollment page"""
    if not login_required('student'):
        return redirect(url_for('login'))
    
    student_id = session['user_id']
    db = get_db()
    
    # Check enrollment status
    status_row = db.execute(
        "SELECT status FROM face_encodings WHERE student_id = ?",
        (student_id,)
    ).fetchone()
    db.close()
    
    status = status_row['status'] if status_row else 'pending'
    
    return render_template('face_enrollment.html', status=status, student_id=student_id)

@app.route('/api/face/enroll', methods=['POST'])
def face_enroll():
    """Receive and save face samples from student"""
    if not login_required('student'):
        return jsonify({'error': 'Not authenticated'}), 401
    
    student_id = session['user_id']
    data = request.get_json()
    
    if not data or 'frame' not in data:
        return jsonify({'error': 'No frame provided'}), 400
    
    try:
        # Decode base64 frame
        frame_data = data['frame'].split(',')[1]
        nparr = np.frombuffer(base64.b64decode(frame_data), np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        # Get face encoding
        encoding = face_engine.get_face_encoding(frame)[0]
        
        if encoding is None:
            return jsonify({'error': 'No face detected'}), 400
        
        # Store in database and file
        db = get_db()
        
        # Check if already enrolled
        existing = db.execute(
            "SELECT id FROM face_encodings WHERE student_id = ?",
            (student_id,)
        ).fetchone()
        
        if existing:
            # Update status to enrolled
            db.execute(
                "UPDATE face_encodings SET status = ? WHERE student_id = ?",
                ('enrolled', student_id)
            )
        else:
            # Create new enrollment record
            db.execute(
                "INSERT INTO face_encodings (student_id, status) VALUES (?, ?)",
                (student_id, 'enrolled')
            )
        
        db.commit()
        db.close()
        
        # Save face encoding to file
        face_engine.save_student_faces(student_id, [encoding])
        
        return jsonify({'message': 'Face enrolled successfully', 'count': data.get('count', 1)})
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/face/status/<student_id>')
def face_status(student_id):
    """Check face enrollment status"""
    db = get_db()
    status_row = db.execute(
        "SELECT status FROM face_encodings WHERE student_id = ?",
        (student_id,)
    ).fetchone()
    db.close()
    
    status = status_row['status'] if status_row else 'pending'
    return jsonify({'status': status})

@app.route('/api/face/unenroll', methods=['POST'])
def face_unenroll():
    """Remove face enrollment for student"""
    if not login_required('student'):
        return jsonify({'error': 'Not authenticated'}), 401
    
    student_id = session['user_id']
    
    try:
        db = get_db()
        db.execute(
            "DELETE FROM face_encodings WHERE student_id = ?",
            (student_id,)
        )
        db.commit()
        db.close()
        
        # Remove encoding file
        face_engine.unenroll_student(student_id)
        
        return jsonify({'message': 'Face profile removed'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/teacher/mark_attendance_face')
def mark_attendance_face():
    """Teacher real-time face recognition interface"""
    if not login_required('teacher'):
        return redirect(url_for('login'))
    
    db = get_db()
    subjects = db.execute("""
        SELECT s.subject_id, s.name, s.course_code
        FROM subjects s
        JOIN teacher_subjects ts ON s.subject_id = ts.subject_id
        WHERE ts.teacher_id = ?
    """, (session['user_id'],)).fetchall()
    db.close()
    
    return render_template('face_attendance_marking.html', subjects=subjects)

@app.route('/api/face/recognize', methods=['POST'])
def recognize_face():
    """Real-time face recognition and attendance marking"""
    if not login_required('teacher'):
        return jsonify({'error': 'Not authenticated'}), 401
    
    data = request.get_json()
    subject_id = data.get('subject_id')
    frame_data = data.get('frame')
    
    if not frame_data or not subject_id:
        return jsonify({'error': 'Missing frame or subject'}), 400
    
    try:
        # Decode base64 frame
        frame_data = frame_data.split(',')[1]
        nparr = np.frombuffer(base64.b64decode(frame_data), np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        db = get_db()
        
        # Recognize face
        student_id, confidence = face_engine.recognize_face(frame, tolerance=0.3)
        
        if student_id:
            # Get student name
            student = db.execute(
                "SELECT name FROM students WHERE student_id = ?",
                (student_id,)
            ).fetchone()
            
            # Mark attendance
            today = date.today().isoformat()
            existing = db.execute(
                "SELECT id FROM attendance WHERE student_id = ? AND subject_id = ? AND date = ?",
                (student_id, subject_id, today)
            ).fetchone()
            
            if not existing:
                db.execute(
                    "INSERT INTO attendance (student_id, subject_id, date, status) VALUES (?, ?, ?, ?)",
                    (student_id, subject_id, today, 'present')
                )
                db.commit()
                marked = True
            else:
                marked = False
            
            db.close()
            
            return jsonify({
                'detected': True,
                'student_id': student_id,
                'student_name': student['name'] if student else 'Unknown',
                'confidence': float(confidence),
                'marked': marked
            })
        else:
            db.close()
            return jsonify({'detected': False})
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/admin/face_enrollment_stats')
def face_enrollment_stats():
    """Admin dashboard for face enrollment statistics"""
    if not login_required('admin'):
        return redirect(url_for('login'))
    
    db = get_db()
    
    # Get enrollment statistics
    stats = db.execute("""
        SELECT 
            COUNT(CASE WHEN status = 'enrolled' THEN 1 END) as enrolled,
            COUNT(CASE WHEN status = 'pending' THEN 1 END) as pending,
            COUNT(*) as total
        FROM students s
        LEFT JOIN face_encodings fe ON s.student_id = fe.student_id
    """).fetchone()
    
    # Get enrollment details for each student
    enrollments = db.execute("""
        SELECT 
            s.student_id,
            s.name,
            s.email,
            fe.status,
            fe.enrolled_at
        FROM students s
        LEFT JOIN face_encodings fe ON s.student_id = fe.student_id
        ORDER BY s.name
    """).fetchall()
    
    db.close()
    
    enrollment_rate = ((stats['enrolled'] or 0) / (stats['total'] or 1)) * 100 if stats['total'] else 0
    
    return render_template('face_enrollment_stats.html',
                          enrolled=stats['enrolled'] or 0,
                          pending=stats['pending'] or 0,
                          total=stats['total'] or 0,
                          enrollment_rate=enrollment_rate,
                          enrollments=enrollments)

# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
