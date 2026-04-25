"""
SQLite Database Manager
Handles all database operations for the Face Recognition Attendance System
"""

import sqlite3
import os
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class DatabaseManager:
    def __init__(self, db_path='data/attendance.db'):
        """
        Initialize database manager
        
        Args:
            db_path (str): Path to SQLite database file
        """
        if os.environ.get('VERCEL'):
            # Vercel has a read-only filesystem except for /tmp
            self.db_path = '/tmp/attendance.db'
            # If the original database exists, copy it to /tmp to preserve initial data
            if os.path.exists(db_path):
                try:
                    import shutil
                    shutil.copy2(db_path, self.db_path)
                except Exception:
                    pass
        else:
            self.db_path = db_path
            
        self._initialize_database()

    def _initialize_database(self):
        """
        Initialize tables and fall back to a fresh database file if the
        configured SQLite file is unreadable or stuck in a bad state.
        """
        try:
            self.create_tables()
        except sqlite3.OperationalError as e:
            if 'disk i/o error' not in str(e).lower():
                raise

            base, ext = os.path.splitext(self.db_path)
            fallback_path = f"{base}_recovered{ext or '.db'}"
            logger.warning(
                "Primary database '%s' failed with disk I/O error. "
                "Falling back to '%s'.",
                self.db_path,
                fallback_path
            )
            self.db_path = fallback_path
            self.create_tables()
    
    def get_connection(self):
        """
        Create and return database connection
        
        Returns:
            sqlite3.Connection: Database connection object
        """
        # Ensure instance directory exists
        if not os.environ.get('VERCEL'):
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        
        # Create connection with row factory for named columns
        conn = sqlite3.connect(self.db_path)
        # Some Windows/local environments choke on SQLite's default
        # disk-backed journal files. Use in-memory journaling so local
        # table creation and writes remain reliable.
        conn.execute('PRAGMA journal_mode=MEMORY')
        conn.execute('PRAGMA foreign_keys = ON')
        conn.row_factory = sqlite3.Row  # This allows accessing columns by name
        return conn
    
    def create_tables(self):
        """
        Create all necessary tables if they don't exist
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Users table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                face_registered BOOLEAN DEFAULT 0,
                registration_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_login DATETIME,
                is_active BOOLEAN DEFAULT 1
            )
        ''')
        
        # Attendance table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                date DATE NOT NULL,
                time TIME NOT NULL,
                status TEXT DEFAULT 'Present',
                marked_by TEXT,
                confidence_score FLOAT,
                marked_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
                UNIQUE(user_id, date)
            )
        ''')
        
        # Face data table (stores encoding info)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS face_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE NOT NULL,
                face_encoding TEXT,
                num_samples INTEGER DEFAULT 0,
                registered_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_updated DATETIME,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            )
        ''')
        
        # Activity logs table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                ip_address TEXT,
                details TEXT,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
            )
        ''')
        
        # Create indexes for better performance
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(date)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_attendance_user ON attendance(user_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_activity_user ON activity_logs(user_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_activity_timestamp ON activity_logs(timestamp)')
        
        conn.commit()
        conn.close()
        logger.info("Database tables created successfully")
    
    # ==================== USER OPERATIONS ====================
    
    def create_user(self, username, email, password_hash):
        """
        Create a new user
        
        Args:
            username (str): User's username
            email (str): User's email address
            password_hash (str): Hashed password
        
        Returns:
            int: User ID if successful, None if failed
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                (username, email, password_hash)
            )
            user_id = cursor.lastrowid
            conn.commit()
            conn.close()
            logger.info(f"User created successfully: {username} (ID: {user_id})")
            return user_id
        except sqlite3.IntegrityError as e:
            logger.error(f"User creation error - IntegrityError: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"User creation error: {str(e)}")
            return None
    
    def get_user_by_username(self, username):
        """
        Get user by username
        
        Args:
            username (str): User's username
        
        Returns:
            tuple: User data or None
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
            user = cursor.fetchone()
            conn.close()
            return user
        except Exception as e:
            logger.error(f"Error getting user by username: {str(e)}")
            return None
    
    def get_user_by_email(self, email):
        """
        Get user by email
        
        Args:
            email (str): User's email address
        
        Returns:
            tuple: User data or None
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
            user = cursor.fetchone()
            conn.close()
            return user
        except Exception as e:
            logger.error(f"Error getting user by email: {str(e)}")
            return None
    
    def get_user_by_id(self, user_id):
        """
        Get user by ID
        
        Args:
            user_id (int): User's ID
        
        Returns:
            tuple: User data or None
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            user = cursor.fetchone()
            conn.close()
            return user
        except Exception as e:
            logger.error(f"Error getting user by ID: {str(e)}")
            return None
    
    def get_all_users(self, only_registered=False):
        """
        Get all users
        
        Args:
            only_registered (bool): If True, only return users with registered faces
        
        Returns:
            list: List of users
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            if only_registered:
                cursor.execute("SELECT id, username, email, face_registered FROM users WHERE face_registered = 1 ORDER BY username")
            else:
                cursor.execute("SELECT id, username, email, face_registered FROM users ORDER BY username")
            users = cursor.fetchall()
            conn.close()
            return users
        except Exception as e:
            logger.error(f"Error getting all users: {str(e)}")
            return []
    
    def update_face_status(self, user_id, status):
        """
        Update user's face registration status
        
        Args:
            user_id (int): User's ID
            status (bool): Face registration status
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE users SET face_registered = ? WHERE id = ?",
                (1 if status else 0, user_id)
            )
            conn.commit()
            conn.close()
            logger.info(f"Face registration status updated for user {user_id}: {status}")
        except Exception as e:
            logger.error(f"Error updating face status: {str(e)}")
    
    def update_last_login(self, user_id):
        """
        Update user's last login timestamp
        
        Args:
            user_id (int): User's ID
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?",
                (user_id,)
            )
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Error updating last login: {str(e)}")
    
    def delete_user(self, user_id):
        """
        Delete a user and all associated data
        
        Args:
            user_id (int): User's ID
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Delete face images from filesystem
            import shutil
            user_dir = f'dataset/user_{user_id}'
            if os.path.exists(user_dir):
                shutil.rmtree(user_dir)
            
            # Delete from database (cascade will handle related tables)
            cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
            conn.commit()
            conn.close()
            
            logger.info(f"User {user_id} deleted successfully")
            return True
        except Exception as e:
            logger.error(f"Error deleting user: {str(e)}")
            return False
    
    # ==================== ATTENDANCE OPERATIONS ====================
    
    def mark_attendance(self, user_id, status='Present', confidence=None):
        """
        Mark attendance for user
        
        Args:
            user_id (int): User's ID
            status (str): Attendance status (Present, Absent, Late)
            confidence (float): Face recognition confidence score
        
        Returns:
            bool: True if attendance marked, False if already marked or error
        """
        try:
            current_date = datetime.now().strftime('%Y-%m-%d')
            current_time = datetime.now().strftime('%H:%M:%S')
            
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Check if attendance already marked today
            cursor.execute(
                "SELECT id FROM attendance WHERE user_id = ? AND date = ?",
                (user_id, current_date)
            )
            existing = cursor.fetchone()
            
            if existing:
                logger.info(f"Attendance already marked for user {user_id} today")
                return False
            
            # Mark attendance
            cursor.execute(
                """INSERT INTO attendance (user_id, date, time, status, confidence_score) 
                   VALUES (?, ?, ?, ?, ?)""",
                (user_id, current_date, current_time, status, confidence)
            )
            conn.commit()
            conn.close()
            
            logger.info(f"Attendance marked for user {user_id} at {current_time}")
            return True
        
        except Exception as e:
            logger.error(f"Attendance marking error: {str(e)}")
            return False
    
    def get_attendance_records(self, date=None, user_id=None, limit=None):
        """
        Get attendance records with filters
        
        Args:
            date (str): Filter by date (YYYY-MM-DD)
            user_id (int): Filter by user ID
            limit (int): Limit number of records
        
        Returns:
            list: List of attendance records
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            query = """
                SELECT a.id, a.user_id, u.username, a.date, a.time, a.status, 
                       a.confidence_score, a.marked_at
                FROM attendance a
                JOIN users u ON a.user_id = u.id
                WHERE 1=1
            """
            params = []
            
            if date:
                query += " AND a.date = ?"
                params.append(date)
            
            if user_id:
                query += " AND a.user_id = ?"
                params.append(user_id)
            
            query += " ORDER BY a.date DESC, a.time DESC"
            
            if limit:
                query += " LIMIT ?"
                params.append(limit)
            
            cursor.execute(query, params)
            records = cursor.fetchall()
            conn.close()
            return records
        
        except Exception as e:
            logger.error(f"Error getting attendance records: {str(e)}")
            return []
    
    def get_today_attendance(self):
        """
        Get today's attendance records
        
        Returns:
            list: Today's attendance records
        """
        today = datetime.now().strftime('%Y-%m-%d')
        return self.get_attendance_records(date=today)
    
    def get_attendance_by_date_range(self, start_date, end_date):
        """
        Get attendance records within date range
        
        Args:
            start_date (str): Start date (YYYY-MM-DD)
            end_date (str): End date (YYYY-MM-DD)
        
        Returns:
            list: Attendance records
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT a.id, a.user_id, u.username, a.date, a.time, a.status
                FROM attendance a
                JOIN users u ON a.user_id = u.id
                WHERE a.date BETWEEN ? AND ?
                ORDER BY a.date DESC, a.time DESC
            """, (start_date, end_date))
            records = cursor.fetchall()
            conn.close()
            return records
        except Exception as e:
            logger.error(f"Error getting attendance by date range: {str(e)}")
            return []
    
    def delete_attendance(self, attendance_id):
        """
        Delete attendance record
        
        Args:
            attendance_id (int): Attendance record ID
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM attendance WHERE id = ?", (attendance_id,))
            conn.commit()
            conn.close()
            logger.info(f"Attendance record {attendance_id} deleted")
            return True
        except Exception as e:
            logger.error(f"Error deleting attendance: {str(e)}")
            return False
    
    def update_attendance_status(self, attendance_id, status):
        """
        Update attendance status
        
        Args:
            attendance_id (int): Attendance record ID
            status (str): New status
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE attendance SET status = ? WHERE id = ?",
                (status, attendance_id)
            )
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            logger.error(f"Error updating attendance status: {str(e)}")
            return False
    
    # ==================== FACE DATA OPERATIONS ====================
    
    def save_face_data(self, user_id, face_encoding, num_samples=0):
        """
        Save face encoding data
        
        Args:
            user_id (int): User's ID
            face_encoding (str): Face encoding string
            num_samples (int): Number of face samples
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                """INSERT OR REPLACE INTO face_data (user_id, face_encoding, num_samples, last_updated) 
                   VALUES (?, ?, ?, CURRENT_TIMESTAMP)""",
                (user_id, face_encoding, num_samples)
            )
            conn.commit()
            conn.close()
            logger.info(f"Face data saved for user {user_id}")
        except Exception as e:
            logger.error(f"Error saving face data: {str(e)}")
    
    def get_face_data(self, user_id):
        """
        Get face encoding data for a user
        
        Args:
            user_id (int): User's ID
        
        Returns:
            tuple: Face data or None
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM face_data WHERE user_id = ?",
                (user_id,)
            )
            data = cursor.fetchone()
            conn.close()
            return data
        except Exception as e:
            logger.error(f"Error getting face data: {str(e)}")
            return None
    
    # ==================== ACTIVITY LOGGING ====================
    
    def log_activity(self, user_id, action, ip_address='127.0.0.1', details=None):
        """
        Log user activity
        
        Args:
            user_id (int): User's ID
            action (str): Action performed
            ip_address (str): IP address
            details (str): Additional details
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                """INSERT INTO activity_logs (user_id, action, ip_address, details) 
                   VALUES (?, ?, ?, ?)""",
                (user_id, action, ip_address, details)
            )
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Error logging activity: {str(e)}")
    
    def get_activity_logs(self, user_id=None, limit=100):
        """
        Get activity logs
        
        Args:
            user_id (int): Filter by user ID
            limit (int): Limit number of records
        
        Returns:
            list: Activity logs
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            if user_id:
                cursor.execute(
                    """SELECT * FROM activity_logs 
                       WHERE user_id = ? 
                       ORDER BY timestamp DESC LIMIT ?""",
                    (user_id, limit)
                )
            else:
                cursor.execute(
                    """SELECT * FROM activity_logs 
                       ORDER BY timestamp DESC LIMIT ?""",
                    (limit,)
                )
            
            logs = cursor.fetchall()
            conn.close()
            return logs
        except Exception as e:
            logger.error(f"Error getting activity logs: {str(e)}")
            return []
    
    # ==================== STATISTICS OPERATIONS ====================
    
    def get_statistics(self):
        """
        Get system statistics
        
        Returns:
            dict: System statistics
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Total users
            cursor.execute("SELECT COUNT(*) FROM users")
            total_users = cursor.fetchone()[0]
            
            # Registered users (with face)
            cursor.execute("SELECT COUNT(*) FROM users WHERE face_registered = 1")
            registered_users = cursor.fetchone()[0]
            
            # Today's attendance
            today = datetime.now().strftime('%Y-%m-%d')
            cursor.execute(
                "SELECT COUNT(*) FROM attendance WHERE date = ?",
                (today,)
            )
            today_attendance = cursor.fetchone()[0]
            
            # Total attendance
            cursor.execute("SELECT COUNT(*) FROM attendance")
            total_attendance = cursor.fetchone()[0]
            
            # Weekly attendance (last 7 days)
            cursor.execute("""
                SELECT date, COUNT(*) as count 
                FROM attendance 
                WHERE date >= date('now', '-7 days')
                GROUP BY date
                ORDER BY date
            """)
            weekly_data = cursor.fetchall()
            
            # Monthly attendance (last 30 days)
            cursor.execute("""
                SELECT date, COUNT(*) as count 
                FROM attendance 
                WHERE date >= date('now', '-30 days')
                GROUP BY date
                ORDER BY date
            """)
            monthly_data = cursor.fetchall()
            
            conn.close()
            
            return {
                'total_users': total_users,
                'registered_users': registered_users,
                'today_attendance': today_attendance,
                'total_attendance': total_attendance,
                'weekly_data': [dict(row) for row in weekly_data],
                'monthly_data': [dict(row) for row in monthly_data]
            }
        
        except Exception as e:
            logger.error(f"Error getting statistics: {str(e)}")
            return {
                'total_users': 0,
                'registered_users': 0,
                'today_attendance': 0,
                'total_attendance': 0,
                'weekly_data': [],
                'monthly_data': []
            }
    
    def get_user_statistics(self, user_id):
        """
        Get statistics for a specific user
        
        Args:
            user_id (int): User's ID
        
        Returns:
            dict: User statistics
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Total days present
            cursor.execute(
                "SELECT COUNT(*) FROM attendance WHERE user_id = ?",
                (user_id,)
            )
            total_present = cursor.fetchone()[0]
            
            # Attendance this month
            cursor.execute("""
                SELECT COUNT(*) FROM attendance 
                WHERE user_id = ? 
                AND strftime('%Y-%m', date) = strftime('%Y-%m', 'now')
            """, (user_id,))
            monthly_present = cursor.fetchone()[0]
            
            # Last attendance date
            cursor.execute("""
                SELECT MAX(date) FROM attendance 
                WHERE user_id = ?
            """, (user_id,))
            last_attendance = cursor.fetchone()[0]
            
            conn.close()
            
            return {
                'total_present': total_present,
                'monthly_present': monthly_present,
                'last_attendance': last_attendance
            }
        
        except Exception as e:
            logger.error(f"Error getting user statistics: {str(e)}")
            return {
                'total_present': 0,
                'monthly_present': 0,
                'last_attendance': None
            }
    
    # ==================== UTILITY OPERATIONS ====================
    
    def backup_database(self, backup_path=None):
        """
        Create a backup of the database
        
        Args:
            backup_path (str): Path for backup file
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            if not backup_path:
                backup_path = f"backups/attendance_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
            
            os.makedirs(os.path.dirname(backup_path), exist_ok=True)
            
            import shutil
            shutil.copy2(self.db_path, backup_path)
            
            logger.info(f"Database backup created: {backup_path}")
            return True
        except Exception as e:
            logger.error(f"Backup error: {str(e)}")
            return False
    
    def cleanup_old_logs(self, days=30):
        """
        Delete old activity logs
        
        Args:
            days (int): Keep logs from last N days
        
        Returns:
            int: Number of records deleted
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM activity_logs WHERE timestamp < datetime('now', ?)",
                (f'-{days} days',)
            )
            deleted = cursor.rowcount
            conn.commit()
            conn.close()
            
            logger.info(f"Cleaned up {deleted} old activity logs")
            return deleted
        except Exception as e:
            logger.error(f"Cleanup error: {str(e)}")
            return 0
    
    def execute_raw_query(self, query, params=None):
        """
        Execute raw SQL query (for admin purposes)
        
        Args:
            query (str): SQL query
            params (tuple): Query parameters
        
        Returns:
            list: Query results
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            
            if query.strip().upper().startswith('SELECT'):
                results = cursor.fetchall()
            else:
                conn.commit()
                results = []
            
            conn.close()
            return results
        except Exception as e:
            logger.error(f"Raw query error: {str(e)}")
            return None
    
    def get_database_size(self):
        """
        Get database file size
        
        Returns:
            str: Human readable file size
        """
        try:
            size_bytes = os.path.getsize(self.db_path)
            
            for unit in ['B', 'KB', 'MB', 'GB']:
                if size_bytes < 1024.0:
                    return f"{size_bytes:.2f} {unit}"
                size_bytes /= 1024.0
            
            return f"{size_bytes:.2f} TB"
        except Exception as e:
            logger.error(f"Error getting database size: {str(e)}")
            return "Unknown"
