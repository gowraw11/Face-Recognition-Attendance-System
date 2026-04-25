"""
Face Recognition Attendance System
Main Flask Application - Complete Version
"""

from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, Response
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from database.db_manager import DatabaseManager
from backend.face_recognizer import FaceRecognizer
from backend.attendance_manager import AttendanceManager
from backend.trainer import Trainer
import os
import logging
from datetime import datetime
import threading

# Ensure log output path exists before configuring FileHandler.
if not os.environ.get('VERCEL'):
    try:
        os.makedirs('logs', exist_ok=True)
    except Exception:
        pass

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here-change-in-production-2024'
app.config['UPLOAD_FOLDER'] = 'dataset'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Initialize logging
log_handlers = [logging.StreamHandler()]
if not os.environ.get('VERCEL'):
    try:
        log_handlers.append(logging.FileHandler('logs/app.log'))
    except Exception:
        pass

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=log_handlers
)
logger = logging.getLogger(__name__)

# Initialize extensions
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please login to access this page'
login_manager.login_message_category = 'warning'

# Initialize database
db_manager = DatabaseManager()

# Initialize face recognizer
face_recognizer = FaceRecognizer(db_path=db_manager.db_path)

# Initialize attendance manager
attendance_manager = AttendanceManager(db_manager)

# Global variable for camera thread
camera_thread = None
attendance_marked = False
last_marked_user = None

# User class for Flask-Login
class User(UserMixin):
    def __init__(self, id, username, email, password_hash, face_registered=False):
        self.id = id
        self.username = username
        self.email = email
        self.password_hash = password_hash
        self.face_registered = face_registered
    
    @staticmethod
    def get(user_id):
        user_data = db_manager.get_user_by_id(user_id)
        if user_data:
            return User(user_data[0], user_data[1], user_data[2], user_data[3], user_data[4])
        return None

@login_manager.user_loader
def load_user(user_id):
    return User.get(int(user_id))

# ==================== ROUTES ====================

@app.route('/')
def index():
    """Home page"""
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    """User login"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if not username or not password:
            flash('Please fill in all fields', 'danger')
            return render_template('login.html')
        
        user_data = db_manager.get_user_by_username(username)
        
        if user_data and check_password_hash(user_data[3], password):
            user = User(user_data[0], user_data[1], user_data[2], user_data[3], user_data[4])
            login_user(user, remember=True)
            
            # Log activity
            db_manager.log_activity(user.id, f"User logged in from {request.remote_addr}")
            
            flash(f'Welcome back, {username}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password', 'danger')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    """User registration"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        # Validation
        if not all([username, email, password, confirm_password]):
            flash('Please fill in all fields', 'danger')
            return render_template('register.html')
        
        if password != confirm_password:
            flash('Passwords do not match', 'danger')
            return render_template('register.html')
        
        if len(password) < 6:
            flash('Password must be at least 6 characters', 'danger')
            return render_template('register.html')
        
        # Check if user exists
        if db_manager.get_user_by_username(username):
            flash('Username already exists', 'danger')
            return render_template('register.html')
        
        if db_manager.get_user_by_email(email):
            flash('Email already registered', 'danger')
            return render_template('register.html')
        
        # Create user
        password_hash = generate_password_hash(password, method='pbkdf2:sha256')
        user_id = db_manager.create_user(username, email, password_hash)
        
        if user_id:
            logger.info(f"New user registered: {username} (ID: {user_id})")
            flash('Registration successful! Please login.', 'success')
            return redirect(url_for('login'))
        else:
            flash('Registration failed. Please try again.', 'danger')
    
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    """User logout"""
    username = current_user.username
    db_manager.log_activity(current_user.id, f"User logged out")
    logout_user()
    flash(f'Goodbye, {username}!', 'success')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    """Dashboard with attendance records"""
    return render_template('dashboard.html')

@app.route('/register_face')
@login_required
def register_face():
    """Face registration page"""
    return render_template('register_face.html')

@app.route('/attendance')
@login_required
def attendance():
    """Live attendance page"""
    return render_template('attendance.html')

@app.route('/profile')
@login_required
def profile():
    """User profile page"""
    return render_template('profile.html')

# ==================== API ROUTES ====================

@app.route('/api/register_face', methods=['POST'])
@login_required
def api_register_face():
    """API endpoint for face registration"""
    try:
        data = request.get_json(silent=True) or {}
        user_id = int(data.get('user_id', 0))
        num_images = int(data.get('num_images', 30))
        frames = data.get('frames', [])
        
        # Validate user
        if user_id != current_user.id:
            return jsonify({'success': False, 'message': 'Unauthorized'}), 403
        
        if frames:
            result = face_recognizer.register_faces_from_frames(user_id, frames)
        else:
            result = face_recognizer.capture_faces(user_id, num_images)
        
        if result['success']:
            # Update user's face registered status
            db_manager.update_face_status(current_user.id, True)
            db_manager.log_activity(current_user.id, f"Face registered with {result['count']} images")
            return jsonify({
                'success': True,
                'message': result['message'],
                'count': result['count']
            })

        return jsonify({
            'success': False,
            'message': result['message'],
            'count': result['count']
        })
    
    except Exception as e:
        logger.error(f"Face registration error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/train_model', methods=['POST'])
@login_required
def api_train_model():
    """Train the face recognition model"""
    try:
        trainer = Trainer()
        result = trainer.train()
        
        if result['success']:
            db_manager.log_activity(current_user.id, "Model trained successfully")
            return jsonify(result)

        return jsonify(result)
    
    except Exception as e:
        logger.error(f"Training error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/recognize_attendance_frame', methods=['POST'])
@login_required
def api_recognize_attendance_frame():
    """Recognize a face from a browser camera frame and mark attendance."""
    global attendance_marked, last_marked_user

    try:
        data = request.get_json(silent=True) or {}
        frame = data.get('frame')

        if not frame:
            return jsonify({'success': False, 'message': 'No frame provided.'}), 400

        result = face_recognizer.recognize_face_from_frame(frame)
        if not result.get('success'):
            return jsonify(result)

        if not result.get('recognized'):
            return jsonify(result)

        user_id = result['user_id']
        name = result['name']

        success = attendance_manager.mark_attendance(user_id, name)
        if success:
            attendance_marked = True
            last_marked_user = name
            db_manager.log_activity(current_user.id, f"Attendance marked for {name}")
            return jsonify({
                'success': True,
                'recognized': True,
                'marked': True,
                'user_id': user_id,
                'name': name,
                'confidence': result['confidence'],
                'message': f'Attendance marked for {name}.'
            })

        return jsonify({
            'success': True,
            'recognized': True,
            'marked': False,
            'user_id': user_id,
            'name': name,
            'confidence': result['confidence'],
            'message': f'Attendance already marked today for {name}.'
        })

    except Exception as e:
        logger.error(f"Attendance frame recognition error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/mark_attendance', methods=['POST'])
@login_required
def api_mark_attendance():
    """Mark attendance for recognized face"""
    global attendance_marked, last_marked_user
    
    try:
        data = request.get_json()
        name = data.get('name')
        user_id = data.get('user_id')
        
        # Mark attendance
        success = attendance_manager.mark_attendance(user_id, name)
        
        if success:
            attendance_marked = True
            last_marked_user = name
            db_manager.log_activity(current_user.id, f"Attendance marked at {datetime.now().strftime('%H:%M:%S')}")
            return jsonify({'success': True, 'message': 'Attendance marked successfully!'})
        else:
            return jsonify({'success': False, 'message': 'Attendance already marked for today!'})
    
    except Exception as e:
        logger.error(f"Attendance marking error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/get_attendance', methods=['GET'])
@login_required
def api_get_attendance():
    """Get attendance records"""
    try:
        date = request.args.get('date', '')
        user_id = request.args.get('user_id', '')
        
        records = attendance_manager.get_attendance_records(date if date else None, 
                                                            int(user_id) if user_id else None)
        
        # Convert to list of dicts
        attendance_list = []
        for record in records:
            attendance_list.append({
                'id': record[0],
                'user_id': record[1],
                'username': record[2],
                'date': record[3],
                'time': record[4],
                'status': record[5]
            })
        
        return jsonify({'success': True, 'data': attendance_list})
    
    except Exception as e:
        logger.error(f"Error getting attendance: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/export_csv')
@login_required
def api_export_csv():
    """Export attendance to CSV"""
    try:
        import pandas as pd
        import io
        
        records = attendance_manager.get_attendance_records()
        
        # Create DataFrame
        data = []
        for record in records:
            data.append({
                'ID': record[0],
                'User ID': record[1],
                'Username': record[2],
                'Date': record[3],
                'Time': record[4],
                'Status': record[5]
            })
        
        df = pd.DataFrame(data)
        
        # Create CSV
        output = io.StringIO()
        df.to_csv(output, index=False)
        output.seek(0)
        
        # Log export
        db_manager.log_activity(current_user.id, f"Exported attendance data to CSV")
        
        # Create response
        return Response(
            output.getvalue(),
            mimetype='text/csv',
            headers={'Content-Disposition': f'attachment;filename=attendance_{datetime.now().strftime("%Y%m%d")}.csv'}
        )
    
    except Exception as e:
        logger.error(f"CSV export error: {str(e)}")
        flash('Error exporting data', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/api/delete_attendance/<int:attendance_id>', methods=['DELETE'])
@login_required
def api_delete_attendance(attendance_id):
    """Delete attendance record"""
    try:
        db_manager.delete_attendance(attendance_id)
        db_manager.log_activity(current_user.id, f"Deleted attendance record {attendance_id}")
        return jsonify({'success': True, 'message': 'Record deleted successfully'})
    
    except Exception as e:
        logger.error(f"Delete error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/get_statistics')
@login_required
def api_get_statistics():
    """Get system statistics"""
    try:
        stats = db_manager.get_statistics()
        return jsonify({'success': True, 'data': stats})
    
    except Exception as e:
        logger.error(f"Statistics error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/get_users')
@login_required
def api_get_users():
    """Get all users for filter"""
    try:
        conn = db_manager.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, username FROM users WHERE face_registered = 1 ORDER BY username")
        users = [{'id': row[0], 'username': row[1]} for row in cursor.fetchall()]
        conn.close()
        return jsonify({'success': True, 'data': users})
    
    except Exception as e:
        logger.error(f"Get users error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/start_attendance_system')
@login_required
def api_start_attendance_system():
    """Start the attendance marking system"""
    global camera_thread, attendance_marked, last_marked_user
    
    try:
        attendance_marked = False
        last_marked_user = None
        
        # Start attendance system in a separate thread
        def run_attendance():
            try:
                face_recognizer.start_attendance_system()
            except Exception as e:
                logger.error(f"Attendance system error: {str(e)}")
        
        camera_thread = threading.Thread(target=run_attendance)
        camera_thread.daemon = True
        camera_thread.start()
        
        return jsonify({'success': True, 'message': 'Attendance system started'})
    
    except Exception as e:
        logger.error(f"Start attendance error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/check_attendance_status')
@login_required
def api_check_attendance_status():
    """Check if attendance was marked (for polling)"""
    global attendance_marked, last_marked_user
    
    try:
        if attendance_marked:
            attendance_marked = False
            return jsonify({
                'marked': True, 
                'name': last_marked_user,
                'time': datetime.now().strftime('%H:%M:%S')
            })
        else:
            return jsonify({'marked': False})
    
    except Exception as e:
        return jsonify({'marked': False, 'error': str(e)})

@app.route('/api/get_user_info')
@login_required
def api_get_user_info():
    """Get current user information"""
    try:
        return jsonify({
            'success': True,
            'data': {
                'id': current_user.id,
                'username': current_user.username,
                'email': current_user.email,
                'face_registered': current_user.face_registered,
                'registered_date': datetime.now().strftime('%Y-%m-%d')
            }
        })
    
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/update_profile', methods=['POST'])
@login_required
def api_update_profile():
    """Update user profile"""
    try:
        data = request.get_json()
        email = data.get('email')
        
        if email:
            conn = db_manager.get_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET email = ? WHERE id = ?", (email, current_user.id))
            conn.commit()
            conn.close()
            
            db_manager.log_activity(current_user.id, "Updated profile")
            return jsonify({'success': True, 'message': 'Profile updated successfully'})
        
        return jsonify({'success': False, 'message': 'No data to update'})
    
    except Exception as e:
        logger.error(f"Profile update error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/change_password', methods=['POST'])
@login_required
def api_change_password():
    """Change user password"""
    try:
        data = request.get_json()
        current_password = data.get('current_password')
        new_password = data.get('new_password')
        
        # Verify current password
        user_data = db_manager.get_user_by_id(current_user.id)
        if not check_password_hash(user_data[3], current_password):
            return jsonify({'success': False, 'message': 'Current password is incorrect'})
        
        if len(new_password) < 6:
            return jsonify({'success': False, 'message': 'New password must be at least 6 characters'})
        
        # Update password
        new_password_hash = generate_password_hash(new_password, method='pbkdf2:sha256')
        conn = db_manager.get_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_password_hash, current_user.id))
        conn.commit()
        conn.close()
        
        db_manager.log_activity(current_user.id, "Changed password")
        return jsonify({'success': True, 'message': 'Password changed successfully'})
    
    except Exception as e:
        logger.error(f"Password change error: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

# ==================== ERROR HANDLERS ====================

@app.errorhandler(404)
def not_found_error(error):
    """Handle 404 errors"""
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    """Handle 500 errors"""
    logger.error(f"Internal server error: {str(error)}")
    return render_template('500.html'), 500

@app.errorhandler(403)
def forbidden_error(error):
    """Handle 403 errors"""
    flash('You don\'t have permission to access this page', 'danger')
    return redirect(url_for('index'))

# ==================== CONTEXT PROCESSORS ====================

@app.context_processor
def utility_processor():
    """Make utility functions available in templates"""
    def now():
        return datetime.now()
    
    def format_date(date):
        if date:
            return datetime.strptime(str(date), '%Y-%m-%d').strftime('%B %d, %Y')
        return ''
    
    return dict(now=now, format_date=format_date)

# ==================== MAIN EXECUTION ====================

if __name__ == '__main__':
    # Create required directories
    if not os.environ.get('VERCEL'):
        directories = ['dataset', 'trainer', 'logs', 'exports', 'static/images']
        for directory in directories:
            try:
                os.makedirs(directory, exist_ok=True)
            except Exception:
                pass
    
    # Initialize database
    try:
        db_manager.create_tables()
        logger.info("Database initialized successfully")
        
        # Create admin user if not exists
        admin_user = db_manager.get_user_by_username('admin')
        if not admin_user:
            admin_password = generate_password_hash('admin123', method='pbkdf2:sha256')
            db_manager.create_user('admin', 'admin@example.com', admin_password)
            logger.info("Admin user created (username: admin, password: admin123)")
    
    except Exception as e:
        logger.error(f"Database initialization error: {str(e)}")
    
    # Run app
    print("\n" + "="*60)
    print("Face Recognition Attendance System - Starting...")
    print("="*60)
    print(f"Access the application at: http://localhost:5000")
    print(f"Admin login: admin / admin123")
    print("="*60 + "\n")
    
    app.run(debug=True, host='0.0.0.0', port=5000, threaded=True)
