"""
Authentication service for Google Cloud using Secret Manager.
This is a secure approach that retrieves service account keys from Secret Manager.
"""
import os
import json
import logging
from typing import Optional
from google.auth import load_credentials_from_dict
from google.auth.transport.requests import Request
from google.cloud import storage
from google.cloud import firestore
from google.cloud import documentai
from google.cloud import secretmanager
import vertexai

logger = logging.getLogger(__name__)

class AuthService:
    """Service for handling Google Cloud authentication using Secret Manager."""
    
    def __init__(self):
        """Initialize the authentication service."""
        self.credentials = None
        self.project_id = None
        self._initialize_credentials()
    
    def _get_service_account_key_from_secret(self) -> Optional[dict]:
        """Retrieve service account key from Secret Manager or local file."""
        try:
            # First, try to load from local service-account-key.json file (for local development)
            local_key_path = "service-account-key.json"
            if os.path.exists(local_key_path):
                logger.info(f"Found local service account key file: {local_key_path}")
                with open(local_key_path, 'r') as f:
                    service_account_info = json.load(f)
                logger.info(f"Successfully loaded local service account key for project: {service_account_info.get('project_id')}")
                return service_account_info
            
            # If no local file, try Secret Manager
            project_id = os.getenv('PROJECT_ID', '113875395623')
            secret_id = os.getenv('SERVICE_ACCOUNT_SECRET_ID', 'app_secret')
            
            logger.info(f"Retrieving service account key from Secret Manager: projects/{project_id}/secrets/{secret_id}")
            
            # Create Secret Manager client using default credentials
            from google.auth import default
            default_credentials, _ = default()
            secret_client = secretmanager.SecretManagerServiceClient(credentials=default_credentials)
            
            # Build the secret name
            secret_name = f"projects/{project_id}/secrets/{secret_id}/versions/latest"
            
            # Access the secret version
            response = secret_client.access_secret_version(request={"name": secret_name})
            
            # Parse the JSON service account key
            service_account_info = json.loads(response.payload.data.decode("UTF-8"))
            logger.info(f"Successfully retrieved service account key for project: {service_account_info.get('project_id')}")
            
            return service_account_info
            
        except Exception as e:
            logger.error(f"Error retrieving service account key from Secret Manager: {e}")
            logger.info("Falling back to default credentials for local development")
            return None
    
    def get_service_account_credentials(self):
        """Get service account credentials from Secret Manager for signed URL generation."""
        try:
            service_account_info = self._get_service_account_key_from_secret()
            if service_account_info:
                from google.oauth2 import service_account
                credentials = service_account.Credentials.from_service_account_info(
                    service_account_info,
                    scopes=[
                        'https://www.googleapis.com/auth/cloud-platform',
                        'https://www.googleapis.com/auth/devstorage.full_control'
                    ]
                )
                logger.info("Successfully created service account credentials from Secret Manager")
                return credentials
            else:
                logger.warning("No service account key found in Secret Manager, using default credentials")
                from google.auth import default
                return default()[0]
        except Exception as e:
            logger.error(f"Error getting service account credentials: {e}")
            # Fallback to default credentials
            from google.auth import default
            return default()[0]
    
    def _initialize_credentials(self):
        """Initialize credentials from Secret Manager or fallback to default."""
        try:
            # Try to get service account key from Secret Manager
            service_account_info = self._get_service_account_key_from_secret()
            
            if service_account_info:
                logger.info("Using service account key from Secret Manager")
                self.credentials, self.project_id = load_credentials_from_dict(
                    service_account_info,
                    scopes=[
                        'https://www.googleapis.com/auth/cloud-platform',
                        'https://www.googleapis.com/auth/integrations',
                        'https://www.googleapis.com/auth/integrations.execute',
                        'https://www.googleapis.com/auth/devstorage.full_control'
                    ]
                )
                self.project_id = service_account_info.get('project_id')
            else:
                # Fallback to default credentials
                logger.warning("No service account key found in Secret Manager. Falling back to default credentials.")
                from google.auth import default
                self.credentials, self.project_id = default()
            
            logger.info(f"Initialized credentials for project: {self.project_id}")
            
            # Ensure credentials are valid
            if not self.credentials.valid:
                logger.info("Refreshing credentials...")
                self.credentials.refresh(Request())
                logger.info("Credentials refreshed successfully")
            
        except Exception as e:
            logger.error(f"Error initializing credentials: {e}")
            # Final fallback to default credentials
            try:
                from google.auth import default
                self.credentials, self.project_id = default()
                logger.info("Using fallback default credentials")
            except Exception as fallback_error:
                logger.error(f"Failed to initialize any credentials: {fallback_error}")
                raise
    
    def get_access_token(self) -> Optional[str]:
        """Get a fresh access token."""
        try:
            if not self.credentials:
                self._initialize_credentials()
            
            if not self.credentials.valid:
                self.credentials.refresh(Request())
            
            return self.credentials.token
            
        except Exception as e:
            logger.error(f"Error getting access token: {e}")
            return None
    
    def get_storage_client(self):
        """Get a Google Cloud Storage client."""
        try:
            if not self.credentials:
                self._initialize_credentials()
            
            return storage.Client(credentials=self.credentials, project=self.project_id)
            
        except Exception as e:
            logger.error(f"Error creating storage client: {e}")
            raise
    
    def get_firestore_client(self):
        """Get a Firestore client."""
        try:
            if not self.credentials:
                self._initialize_credentials()
            
            return firestore.Client(credentials=self.credentials, project=self.project_id)
            
        except Exception as e:
            logger.error(f"Error creating firestore client: {e}")
            raise
    
    def get_documentai_client(self):
        """Get a Document AI client."""
        try:
            if not self.credentials:
                self._initialize_credentials()
            
            return documentai.DocumentProcessorServiceClient(credentials=self.credentials)
            
        except Exception as e:
            logger.error(f"Error creating documentai client: {e}")
            raise
    
    def initialize_vertexai(self, location: str = "us-central1"):
        """Initialize Vertex AI with the service account credentials."""
        try:
            if not self.credentials:
                self._initialize_credentials()
            
            vertexai.init(project=self.project_id, location=location, credentials=self.credentials)
            logger.info(f"Initialized Vertex AI for project: {self.project_id}")
            
        except Exception as e:
            logger.error(f"Error initializing Vertex AI: {e}")
            raise

# Global instance
auth_service = AuthService() 