from google.cloud import firestore
from app.auth_service import auth_service

def get_firestore_client():
    """Initializes and returns a Firestore client with JSON service account credentials."""
    return auth_service.get_firestore_client() 