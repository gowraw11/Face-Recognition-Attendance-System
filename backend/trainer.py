"""
Face Recognition Trainer Module
Trains the LBPH face recognizer
"""

import os
import logging

import cv2
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)


class Trainer:
    def __init__(self, dataset_path='dataset', model_path='trainer/trainer.yml'):
        self.dataset_path = dataset_path
        self.model_path = model_path

        if not hasattr(cv2, 'face') or not hasattr(cv2.face, 'LBPHFaceRecognizer_create'):
            raise RuntimeError(
                'OpenCV face module is unavailable. Install opencv-contrib-python to enable LBPH training.'
            )

        self.recognizer = cv2.face.LBPHFaceRecognizer_create()

    def get_images_and_labels(self):
        """
        Load saved face crops and build training labels.
        """
        if not os.path.isdir(self.dataset_path):
            return [], []

        faces = []
        labels = []

        for dir_name in os.listdir(self.dataset_path):
            if not dir_name.startswith('user_'):
                continue

            try:
                user_id = int(dir_name.split('_')[1])
            except (IndexError, ValueError):
                logger.warning("Skipping invalid dataset directory: %s", dir_name)
                continue

            user_dir = os.path.join(self.dataset_path, dir_name)
            if not os.path.isdir(user_dir):
                continue

            for file_name in sorted(os.listdir(user_dir)):
                if not file_name.lower().endswith(('.jpg', '.jpeg', '.png')):
                    continue

                image_path = os.path.join(user_dir, file_name)
                try:
                    image = Image.open(image_path).convert('L')
                    image_array = np.array(image, 'uint8')
                    image_array = cv2.resize(image_array, (200, 200))
                    faces.append(image_array)
                    labels.append(user_id)
                except Exception as e:
                    logger.error("Error loading image %s: %s", image_path, str(e))

        return faces, labels

    def train(self):
        """
        Train the face recognizer model.
        Returns a result dict with success, message, sample count and user count.
        """
        try:
            logger.info("Starting face recognition training...")
            faces, labels = self.get_images_and_labels()

            if not faces:
                logger.error("No face images found for training")
                return {
                    'success': False,
                    'message': 'No saved face images were found. Register a face first.',
                    'samples': 0,
                    'users': 0
                }

            labels_array = np.array(labels)
            unique_users = len(np.unique(labels_array))

            self.recognizer.train(faces, labels_array)

            os.makedirs(os.path.dirname(self.model_path), exist_ok=True)
            self.recognizer.save(self.model_path)

            logger.info("Model trained successfully with %s samples across %s users", len(faces), unique_users)
            return {
                'success': True,
                'message': f'Model trained successfully with {len(faces)} samples across {unique_users} users.',
                'samples': len(faces),
                'users': unique_users
            }

        except Exception as e:
            logger.error("Training error: %s", str(e))
            return {
                'success': False,
                'message': f'Training error: {str(e)}',
                'samples': 0,
                'users': 0
            }
