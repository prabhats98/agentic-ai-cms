"""
Storage service for Google Cloud Storage operations.
"""
import logging
from typing import Optional
from google.cloud import storage
from google.api_core import exceptions as google_exceptions
from fastapi import HTTPException, status
import uuid
import datetime

from app.config import settings
from app.auth_service import auth_service
from app.logger import time_step

logger = logging.getLogger(__name__)


class StorageService:
    """Service for handling Google Cloud Storage operations."""
    
    def __init__(self):
        """Initializes the StorageService with JSON service account credentials."""
        self.client = auth_service.get_storage_client()
        self.project_id = auth_service.project_id
    
    async def upload_file(self, file_content: bytes, filename: str, file_id: str) -> str:
        """Upload a file to GCS raw bucket."""
        try:
            # Create a unique path for the file
            gcs_path = f"uploads/{file_id}/{filename}"
            blob = self.client.bucket(settings.RAW_BUCKET).blob(gcs_path)

            with time_step(
                "gcs",
                "upload_file",
                logger=logger,
                extra={
                    "bucket": settings.RAW_BUCKET,
                    "gcs_path": gcs_path,
                    "file_size_bytes": len(file_content or b""),
                },
            ):
                # Upload the file
                blob.upload_from_string(file_content, content_type="application/pdf")

            logger.info("File uploaded successfully: gs://%s/%s", settings.RAW_BUCKET, gcs_path)
            return gcs_path

        except Exception as e:
            logger.error(f"Error uploading file to GCS: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload file to storage"
            )
    
    async def validate_file_exists(self, bucket_name: str, file_path: str) -> bool:
        """Check if a file exists in GCS."""
        try:
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(file_path)
            with time_step(
                "gcs",
                "validate_file_exists",
                logger=logger,
                extra={"bucket": bucket_name, "file_path": file_path},
            ):
                return blob.exists()
        except Exception as e:
            logger.error(f"Error checking file existence: {e}")
            return False
    
    async def get_file_size(self, bucket_name: str, file_path: str) -> int:
        """Get file size in bytes."""
        try:
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(file_path)
            with time_step(
                "gcs",
                "get_file_size",
                logger=logger,
                extra={"bucket": bucket_name, "file_path": file_path},
            ):
                blob.reload()
                return blob.size
        except Exception as e:
            logger.error(f"Error getting file size: {e}")
            return 0
    
    async def validate_bucket_exists(self, bucket_name: str) -> bool:
        """Check if a bucket exists in GCS."""
        try:
            bucket = self.client.bucket(bucket_name)
            with time_step(
                "gcs",
                "validate_bucket_exists",
                logger=logger,
                extra={"bucket": bucket_name},
            ):
                bucket.reload()
            return True
        except google_exceptions.NotFound:
            return False
        except Exception as e:
            logger.error(f"Error checking bucket existence: {e}")
            return False
    
    async def validate_files_exist(self, bucket_name: str, file_paths: list[str]) -> tuple[bool, list[str]]:
        """Validate that all files exist in the bucket."""
        missing_files = []
        
        for file_path in file_paths:
            if not await self.validate_file_exists(bucket_name, file_path):
                missing_files.append(file_path)
        
        return len(missing_files) == 0, missing_files
    
    async def get_total_batch_size(self, bucket_name: str, file_paths: list[str]) -> float:
        """Get total size of files in MB."""
        total_size_bytes = 0
        
        for file_path in file_paths:
            size_bytes = await self.get_file_size(bucket_name, file_path)
            total_size_bytes += size_bytes
        
        return total_size_bytes / (1024 * 1024)  # Convert to MB

    async def generate_signed_url(self, filename: str, expiration: int = 900) -> str:
        """Generate a signed URL for uploading a file to GCS raw bucket using service account key."""
        try:
            file_id = str(uuid.uuid4())
            gcs_path = f"uploads/{file_id}/{filename}"
            
            # Get service account credentials from Secret Manager
            from app.auth_service import auth_service
            credentials = auth_service.get_service_account_credentials()
            
            # Create storage client with service account credentials
            client = storage.Client(credentials=credentials)
            blob = client.bucket(settings.RAW_BUCKET).blob(gcs_path)
            
            # Generate signed URL using service account key
            url = blob.generate_signed_url(
                version="v4",
                expiration=datetime.timedelta(seconds=expiration),
                method="PUT",
                content_type="application/pdf"
            )
            logger.info("Generated signed URL using service account key from Secret Manager")
            
            logger.info(f"Generated signed URL for: gs://{settings.RAW_BUCKET}/{gcs_path}")
            return url
        except Exception as e:
            logger.error(f"Error generating signed URL: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to generate signed URL"
            )

    async def generate_download_signed_url(self, bucket_name: str, file_path: str, expiration: int = 3600) -> str:
        """Generate a signed URL for downloading a file from GCS using service account key."""
        try:
            # Get service account credentials from Secret Manager
            from app.auth_service import auth_service
            credentials = auth_service.get_service_account_credentials()
            
            # Create storage client with service account credentials
            client = storage.Client(credentials=credentials)
            blob = client.bucket(bucket_name).blob(file_path)
            
            # Generate signed URL using service account key
            url = blob.generate_signed_url(
                version="v4",
                expiration=datetime.timedelta(seconds=expiration),
                method="GET"
            )
            logger.info("Generated download signed URL using service account key from Secret Manager")
            
            logger.info(f"Generated download signed URL for: gs://{bucket_name}/{file_path}")
            return url
        except Exception as e:
            logger.error(f"Error generating download signed URL: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to generate download signed URL"
            )

    def upload_string_to_gcs(self, bucket_name, blob_name, content, content_type="text/plain"):
        bucket = self.client.bucket(bucket_name)
        blob = bucket.blob(blob_name)
        blob.upload_from_string(content, content_type=content_type)
        return f"gs://{bucket_name}/{blob_name}"

    # Example usage for raw and preprocessed buckets
    def upload_to_raw_bucket(self, blob_name, content, content_type="text/plain"):
        return self.upload_string_to_gcs(settings.RAW_BUCKET, blob_name, content, content_type)

    def upload_to_preprocessed_bucket(self, blob_name, content, content_type="text/plain"):
        return self.upload_string_to_gcs(settings.PREPROCESSED_BUCKET, blob_name, content, content_type)

storage_service = StorageService() 