"""
Attendance Management Module
Handles attendance marking and retrieval
"""

from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class AttendanceManager:
    def __init__(self, db_manager):
        self.db_manager = db_manager
    
    def mark_attendance(self, user_id, username):
        """
        Mark attendance for a user
        Returns: Boolean indicating success
        """
        try:
            # Get current date and time
            current_date = datetime.now().strftime('%Y-%m-%d')
            current_time = datetime.now().strftime('%H:%M:%S')
            
            # Check if already marked
            if self.is_attendance_marked_today(user_id):
                logger.info(f"Attendance already marked for {username} today")
                return False
            
            # Mark attendance
            success = self.db_manager.mark_attendance(user_id)
            
            if success:
                logger.info(f"Attendance marked for {username} at {current_time}")
                return True
            else:
                logger.error(f"Failed to mark attendance for {username}")
                return False
        
        except Exception as e:
            logger.error(f"Attendance marking error: {str(e)}")
            return False
    
    def is_attendance_marked_today(self, user_id):
        """
        Check if user's attendance is already marked for today
        """
        today = datetime.now().strftime('%Y-%m-%d')
        records = self.db_manager.get_attendance_records(date=today, user_id=user_id)
        return len(records) > 0
    
    def get_attendance_records(self, date=None, user_id=None):
        """
        Get attendance records with filters
        """
        return self.db_manager.get_attendance_records(date, user_id)
    
    def get_todays_attendance(self):
        """
        Get today's attendance records
        """
        today = datetime.now().strftime('%Y-%m-%d')
        return self.db_manager.get_attendance_records(date=today)
    
    def get_attendance_statistics(self):
        """
        Get attendance statistics
        """
        return self.db_manager.get_statistics()