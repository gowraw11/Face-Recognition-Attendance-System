"""
Face Recognition Module
Handles face detection, capture, and recognition
"""

import os
import sqlite3
import time
import logging
from datetime import datetime
import base64

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class FaceRecognizer:
    def __init__(self, db_path='data/attendance.db', dataset_path='dataset', model_path='trainer/trainer.yml'):
        if os.environ.get('VERCEL'):
            self.db_path = '/tmp/attendance.db'
            self.dataset_path = '/tmp/dataset'
            self.model_path = '/tmp/trainer/trainer.yml'
            
            # Copy existing model if it exists
            if os.path.exists(model_path) and not os.path.exists(self.model_path):
                try:
                    os.makedirs(os.path.dirname(self.model_path), exist_ok=True)
                    import shutil
                    shutil.copy2(model_path, self.model_path)
                except Exception:
                    pass
        else:
            self.db_path = db_path
            self.dataset_path = dataset_path
            self.model_path = model_path
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        )

        if self.face_cascade.empty():
            raise RuntimeError('Failed to load Haar cascade for face detection.')

        if not hasattr(cv2, 'face') or not hasattr(cv2.face, 'LBPHFaceRecognizer_create'):
            raise RuntimeError(
                'OpenCV face module is unavailable. Install opencv-contrib-python to enable LBPH recognition.'
            )

        self.recognizer = cv2.face.LBPHFaceRecognizer_create()
        if not os.environ.get('VERCEL'):
            os.makedirs(self.dataset_path, exist_ok=True)
            os.makedirs(os.path.dirname(self.model_path), exist_ok=True)
        else:
            # On Vercel, we must use /tmp
            os.makedirs(self.dataset_path, exist_ok=True)
            os.makedirs(os.path.dirname(self.model_path), exist_ok=True)

        if os.path.exists(self.model_path):
            self.recognizer.read(self.model_path)

    def _open_camera(self):
        camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not camera.isOpened():
            camera.release()
            camera = cv2.VideoCapture(0)
        return camera

    def _load_registered_users(self):
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id, username FROM users WHERE face_registered = 1")
            return {row[0]: row[1] for row in cursor.fetchall()}
        finally:
            conn.close()

    def _decode_base64_frame(self, encoded_frame):
        if not encoded_frame:
            return None

        if ',' in encoded_frame:
            encoded_frame = encoded_frame.split(',', 1)[1]

        image_bytes = base64.b64decode(encoded_frame)
        image_array = np.frombuffer(image_bytes, dtype=np.uint8)
        return cv2.imdecode(image_array, cv2.IMREAD_COLOR)

    def _prepare_user_directory(self, user_id):
        user_dir = os.path.join(self.dataset_path, f'user_{user_id}')
        os.makedirs(user_dir, exist_ok=True)

        for file_name in os.listdir(user_dir):
            if file_name.lower().endswith(('.jpg', '.jpeg', '.png')):
                os.remove(os.path.join(user_dir, file_name))

        return user_dir

    def _detect_and_save_face(self, frame, user_dir, image_index):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        detected_faces = self.face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.2,
            minNeighbors=5,
            minSize=(120, 120)
        )

        if len(detected_faces) == 0:
            return False

        x, y, w, h = max(detected_faces, key=lambda face: face[2] * face[3])
        face_img = gray[y:y + h, x:x + w]
        face_img = cv2.resize(face_img, (200, 200))
        output_path = os.path.join(user_dir, f'face_{image_index:03d}.jpg')
        cv2.imwrite(output_path, face_img)
        return True

    def register_faces_from_frames(self, user_id, frames, min_images=10):
        """
        Register face images using browser-captured frames.
        """
        try:
            if not frames:
                return {
                    'success': False,
                    'message': 'No camera frames were received from the browser.',
                    'count': 0
                }

            user_dir = self._prepare_user_directory(user_id)
            saved_count = 0

            for encoded_frame in frames:
                frame = self._decode_base64_frame(encoded_frame)

                if frame is None:
                    continue

                if self._detect_and_save_face(frame, user_dir, saved_count + 1):
                    saved_count += 1

            if saved_count >= min_images:
                logger.info("Captured %s browser frames for user %s", saved_count, user_id)
                return {
                    'success': True,
                    'message': f'Captured {saved_count} face images successfully.',
                    'count': saved_count
                }

            logger.warning("Only %s usable face frames detected for user %s", saved_count, user_id)
            return {
                'success': False,
                'message': (
                    f'Only {saved_count} usable face images were detected. '
                    'Face the camera directly and make sure the area is well lit.'
                ),
                'count': saved_count
            }

        except Exception as e:
            logger.error("Browser face capture error: %s", str(e))
            return {
                'success': False,
                'message': f'Face capture error: {str(e)}',
                'count': 0
            }

    def recognize_face_from_frame(self, encoded_frame):
        """
        Recognize a face from a browser-captured frame.
        Returns a dict with success status and recognition details.
        """
        try:
            if not os.path.exists(self.model_path):
                return {
                    'success': False,
                    'message': 'Model not found. Please train the model first.',
                    'recognized': False
                }

            frame = self._decode_base64_frame(encoded_frame)
            if frame is None:
                return {
                    'success': False,
                    'message': 'Invalid camera frame received.',
                    'recognized': False
                }

            self.recognizer.read(self.model_path)
            users = self._load_registered_users()

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.face_cascade.detectMultiScale(gray, 1.2, 5, minSize=(120, 120))

            if len(faces) == 0:
                return {
                    'success': True,
                    'recognized': False,
                    'message': 'No face detected.'
                }

            x, y, w, h = max(faces, key=lambda face: face[2] * face[3])
            face_img = gray[y:y + h, x:x + w]
            face_img = cv2.resize(face_img, (200, 200))

            user_id, confidence = self.recognizer.predict(face_img)
            if confidence >= 80:
                return {
                    'success': True,
                    'recognized': False,
                    'message': 'Face not recognized.'
                }

            username = users.get(user_id)
            if not username:
                return {
                    'success': True,
                    'recognized': False,
                    'message': 'Recognized face is not linked to an active user.'
                }

            return {
                'success': True,
                'recognized': True,
                'user_id': user_id,
                'name': username,
                'confidence': round(100 - confidence, 2)
            }

        except Exception as e:
            logger.error("Frame recognition error: %s", str(e))
            return {
                'success': False,
                'recognized': False,
                'message': f'Face recognition error: {str(e)}'
            }

    def capture_faces(self, user_id, num_images=30, min_images=10):
        """
        Capture multiple face images for training.
        Returns a result dict with success, message and count.
        """
        camera = None
        preview_enabled = True
        count = 0
        last_capture_at = 0.0

        try:
            user_dir = self._prepare_user_directory(user_id)

            camera = self._open_camera()
            if not camera.isOpened():
                logger.error("Cannot open camera for face registration")
                return {
                    'success': False,
                    'message': 'Cannot open camera. Close other apps using the webcam and try again.',
                    'count': 0
                }

            start_time = time.time()
            timeout_seconds = 90

            try:
                cv2.namedWindow('Face Registration - Press ESC to cancel', cv2.WINDOW_NORMAL)
            except cv2.error:
                preview_enabled = False
                logger.warning("OpenCV preview window is unavailable. Continuing capture without preview.")

            logger.info("Starting face capture for user %s", user_id)

            while count < num_images:
                if time.time() - start_time > timeout_seconds:
                    break

                ret, frame = camera.read()
                if not ret:
                    time.sleep(0.05)
                    continue

                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                detected_faces = self.face_cascade.detectMultiScale(gray, 1.2, 5, minSize=(120, 120))

                if len(detected_faces) > 0:
                    x, y, w, h = max(detected_faces, key=lambda face: face[2] * face[3])
                    cv2.rectangle(frame, (x, y), (x + w, y + h), (255, 0, 0), 2)

                    now = time.time()
                    if now - last_capture_at >= 0.18:
                        if self._detect_and_save_face(frame, user_dir, count + 1):
                            count += 1
                            last_capture_at = now

                if preview_enabled:
                    cv2.putText(
                        frame,
                        f"Captured: {count}/{num_images}",
                        (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.7,
                        (0, 255, 0),
                        2
                    )
                    cv2.imshow('Face Registration - Press ESC to cancel', frame)

                    if cv2.waitKey(1) & 0xFF == 27:
                        break

            if count >= min_images:
                logger.info("Captured %s faces for user %s", count, user_id)
                return {
                    'success': True,
                    'message': f'Captured {count} face images successfully.',
                    'count': count
                }

            logger.warning("Only captured %s faces for user %s", count, user_id)
            return {
                'success': False,
                'message': (
                    f'Only captured {count} face images. Make sure your face is clearly visible, '
                    'the room is well lit, and the camera is not being used by another app.'
                ),
                'count': count
            }

        except Exception as e:
            logger.error("Face capture error: %s", str(e))
            return {
                'success': False,
                'message': f'Face capture error: {str(e)}',
                'count': count
            }
        finally:
            if camera is not None:
                camera.release()
            try:
                cv2.destroyAllWindows()
            except cv2.error:
                pass

    def recognize_face(self):
        """
        Real-time face recognition for attendance.
        Returns recognized user ID and name.
        """
        camera = None
        try:
            camera = self._open_camera()
            if not camera.isOpened():
                logger.error("Cannot open camera")
                return None, None

            if os.path.exists(self.model_path):
                self.recognizer.read(self.model_path)
            else:
                logger.error("Model not found. Please train first.")
                return None, None

            users = self._load_registered_users()

            ret, frame = camera.read()
            if not ret:
                return None, None

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.face_cascade.detectMultiScale(gray, 1.2, 5, minSize=(120, 120))

            for (x, y, w, h) in faces:
                face_img = gray[y:y + h, x:x + w]
                face_img = cv2.resize(face_img, (200, 200))
                id_pred, confidence = self.recognizer.predict(face_img)

                if confidence < 80:
                    return id_pred, users.get(id_pred, "Unknown")
                return None, "Unknown"

            return None, None

        except Exception as e:
            logger.error("Face recognition error: %s", str(e))
            return None, None
        finally:
            if camera is not None:
                camera.release()
            try:
                cv2.destroyAllWindows()
            except cv2.error:
                pass

    def start_attendance_system(self):
        """
        Start continuous attendance marking system.
        """
        camera = None
        try:
            camera = self._open_camera()

            if not camera.isOpened():
                logger.error("Cannot open camera")
                return

            if os.path.exists(self.model_path):
                self.recognizer.read(self.model_path)
            else:
                logger.error("Model not found")
                return

            users = self._load_registered_users()
            marked_today = set()

            while True:
                ret, frame = camera.read()
                if not ret:
                    continue

                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = self.face_cascade.detectMultiScale(gray, 1.2, 5, minSize=(120, 120))

                for (x, y, w, h) in faces:
                    cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
                    face_img = gray[y:y + h, x:x + w]
                    face_img = cv2.resize(face_img, (200, 200))

                    id_pred, confidence = self.recognizer.predict(face_img)
                    if confidence < 80:
                        name = users.get(id_pred, "Unknown")
                        confidence_text = f"{100 - confidence:.2f}%"

                        cv2.putText(
                            frame,
                            f"Name: {name}",
                            (x, y - 10),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.5,
                            (0, 255, 0),
                            2
                        )
                        cv2.putText(
                            frame,
                            f"Confidence: {confidence_text}",
                            (x, y + h + 20),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.5,
                            (0, 255, 0),
                            2
                        )

                        if id_pred not in marked_today:
                            from backend.attendance_manager import AttendanceManager
                            from database.db_manager import DatabaseManager

                            db = DatabaseManager(self.db_path)
                            att_manager = AttendanceManager(db)

                            if att_manager.mark_attendance(id_pred, name):
                                marked_today.add(id_pred)
                                logger.info("Attendance marked for %s", name)
                    else:
                        cv2.putText(
                            frame,
                            "Unknown",
                            (x, y - 10),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.5,
                            (0, 0, 255),
                            2
                        )

                cv2.putText(frame, "Press 'q' to quit", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                cv2.imshow('Attendance System', frame)

                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break

        except Exception as e:
            logger.error("Attendance system error: %s", str(e))
        finally:
            if camera is not None:
                camera.release()
            try:
                cv2.destroyAllWindows()
            except cv2.error:
                pass
