"""
Document AI service for processing operations.
"""
import logging
import os
from typing import List, Dict, Any
from google.cloud import documentai
from google.api_core import exceptions as google_exceptions
from google.auth import default
from fastapi import HTTPException, status
from google.cloud import storage
from app.services.storage_service import StorageService
from google.api_core.client_options import ClientOptions
from google.protobuf.json_format import MessageToDict
import json, time
from google.longrunning.operations_pb2 import GetOperationRequest
from app.logger import get_logger

from app.config import settings

logger = get_logger("agent.documentai_service")


class DocumentAIService:
    """Service for handling Document AI operations."""
    
    def __init__(self):
        """Initializes the DocumentAIService with JSON service account credentials."""
        from app.auth_service import auth_service
        self.client = auth_service.get_documentai_client()
        self.storage_service = StorageService()
        self.project_id = auth_service.project_id
    
    # For OCR processors: use raw_document (bytes input)
    def process_single_file_raw(self, bucket_name: str, file_path: str):
        logger.info(f"[RAW] Called with bucket_name={bucket_name}, file_path={file_path}")
        # Simulate OCR fallback
        output_gcs_path = f"processed/{file_path}.ocr.txt"
        pages_processed = 1
        output_text = "OCR fallback text"
        logger.info(f"[RAW] Returning output_gcs_path={output_gcs_path}, pages_processed={pages_processed}, output_text length={len(output_text)}")
        return output_gcs_path, pages_processed, output_text, None
    
    async def process_batch_files(self, bucket_name: str, file_paths: List[str]) -> str:
        """Process multiple files using Document AI batch processing."""
        try:
            processor_path = settings.get_processor_path(settings.layout_processor_id)
            gcs_documents = documentai.GcsDocuments(
                documents=[
                    documentai.GcsDocument(
                        gcs_uri=f"gs://{bucket_name}/{file_path}",
                        mime_type="application/pdf"
                    ) for file_path in file_paths
                ]
            )
            input_documents = documentai.BatchDocumentsInputConfig(
                gcs_documents=gcs_documents
            )
            batch_process_request = documentai.BatchProcessRequest(
                name=processor_path,
                input_documents=input_documents,
                document_output_config=documentai.DocumentOutputConfig(
                    gcs_output_config=documentai.DocumentOutputConfig.GcsOutputConfig(
                        gcs_uri=settings.get_gcs_output_uri()
                    )
                )
            )
            logger.info(f"Starting batch processing for {len(file_paths)} files")
            operation = self.client.batch_process_documents(request=batch_process_request)
            logger.info(f"Batch processing started. Operation name: {operation.operation.name}")
            return operation.operation.name
        except Exception as e:
            logger.error(f"Error in batch processing: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to start batch processing"
            )
    
    async def check_batch_status(self, batch_id: str) -> Dict[str, Any]:
        """Check the status of a batch processing operation."""
        try:
            logger.info(f"Checking batch status for batch_id: {batch_id}")
            # Use the official method: pass a GetOperationRequest object
            request = GetOperationRequest(name=batch_id)
            operation = self.client.get_operation(request=request)
            logger.info(f"Operation object: {operation}")

            # Defensive: Ensure operation has expected attributes
            if not hasattr(operation, "done"):
                logger.error(f"[check_batch_status] get_operation did not return a valid Operation object. batch_id: {batch_id}, result: {operation}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid operation ID or Document AI did not return an Operation object for: {batch_id}"
                )

            # Extract operation_type as a string from metadata.type_url if available
            operation_type = ""
            if getattr(operation, "metadata", None) and hasattr(operation.metadata, "type_url"):
                operation_type = operation.metadata.type_url or ""
            status_info = {
                "batch_id": batch_id,
                "done": operation.done,
                "operation_type": operation_type,  # Always a string
            }

            if operation.done:
                error_obj = getattr(operation, "error", None)
                if error_obj and (getattr(error_obj, "message", None) or getattr(error_obj, "code", 0)):
                    status_info["status"] = "failed"
                    status_info["error"] = getattr(error_obj, "message", "") or str(error_obj)
                else:
                    status_info["status"] = "completed"
                    if getattr(operation, "metadata", None):
                        status_info["metadata"] = {
                            "create_time": operation.metadata.create_time.isoformat() if getattr(operation.metadata, "create_time", None) else None,
                            "update_time": operation.metadata.update_time.isoformat() if getattr(operation.metadata, "update_time", None) else None,
                        }
            else:
                status_info["status"] = "running"

            return status_info

        except google_exceptions.NotFound:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Batch operation {batch_id} not found"
            )
        except Exception as e:
            logger.error(f"Error checking batch status: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to check batch status"
            )
    
    async def process_single_file_sync(self, bucket_name: str, file_path: str) -> tuple[str, int, str, str]:
        """Synchronously process a single file using the recommended Layout v2 method, fallback to batch if needed."""
        try:
            # Try the new recommended layout v2 method
            try:
                return await self.process_single_file_layout_v2(bucket_name, file_path)
            except Exception as e:
                logger.warning(f"Layout v2 method failed, falling back to batch method: {e}")
            # Fallback to the old batch method
            processor_path = settings.get_processor_path(settings.layout_processor_id)
            from google.cloud import storage
            import time
            import json
            # Prepare GCS input
            gcs_path = f"gs://{bucket_name}/{file_path}"
            gcs_document = documentai.GcsDocument(gcs_uri=gcs_path, mime_type="application/pdf")
            gcs_documents = documentai.GcsDocuments(documents=[gcs_document])
            input_documents = documentai.BatchDocumentsInputConfig(gcs_documents=gcs_documents)
            output_gcs_uri = settings.get_gcs_output_uri()
            output_config = documentai.DocumentOutputConfig(
                gcs_output_config=documentai.DocumentOutputConfig.GcsOutputConfig(
                    gcs_uri=output_gcs_uri
                )
            )
            batch_request = documentai.BatchProcessRequest(
                name=processor_path,
                input_documents=input_documents,
                document_output_config=output_config
            )
            logger.info(f"Starting batch_process_documents for file: {file_path} (sync mode)")
            operation = self.client.batch_process_documents(request=batch_request)
            # Poll for completion
            logger.info(f"Batch operation started: {operation.operation.name}")
            op_result = operation.result(timeout=settings.PROCESSING_TIMEOUT)
            logger.info(f"Batch operation completed.")
            # Find the output file in the output bucket
            storage_client = storage.Client()
            output_bucket_name = settings.output_bucket
            output_bucket = storage_client.bucket(output_bucket_name)
            # The output is a JSON file in the output GCS path
            prefix = output_gcs_uri.replace(f"gs://{output_bucket_name}/", "")
            logger.info(f"Looking for output files with prefix: {prefix}")
            blobs = list(output_bucket.list_blobs(prefix=prefix))
            
            # Extract operation ID from the operation name
            operation_id = operation.operation.name.split('/')[-1]
            logger.info(f"Looking for output files for operation ID: {operation_id}")
            
            # Find the specific output file for this operation
            output_blob = None
            for blob in blobs:
                if blob.name.endswith(".json") and operation_id in blob.name:
                    output_blob = blob
                    logger.info(f"Found matching output blob: {blob.name}")
                    break
            
            # If not found by operation ID, fail - we need the specific operation's output
            if not output_blob:
                logger.error(f"No output blob found for operation ID {operation_id}")
                logger.error(f"Available blobs: {[blob.name for blob in blobs if blob.name.endswith('.json')]}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"No output JSON file found for operation ID {operation_id}. This indicates a Document AI processing error."
                )
            # Download and parse the output JSON
            output_json = json.loads(output_blob.download_as_text())
            # Extract text and page count
            document = output_json.get("document", {})
            output_text = document.get("text", "")
            pages_processed = len(document.get("pages", []))
            output_gcs_path = output_blob.name
            logger.info(f"Extracted {pages_processed} pages from batch output.")
            return output_gcs_path, pages_processed, output_text, output_text
        except Exception as e:
            logger.error(f"Error in synchronous Document AI batch processing: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to process document synchronously (batch mode)"
            )
    
    async def process_single_file_layout_v2(self, bucket_name: str, file_path: str) -> tuple[str, int, str, str]:
        """Process a single file using the Layout processor with GCS input and batch_process_documents (recommended approach for Layout/LLM processors)."""
        try:
            from google.api_core.client_options import ClientOptions
            import time
            import json
            # Build processor path (not processor version)
            client = documentai.DocumentProcessorServiceClient(
                client_options=ClientOptions(
                    api_endpoint=f"{settings.processor_location}-documentai.googleapis.com"
                )
            )
            processor_path = client.processor_path(
                settings.project_id,
                settings.processor_location,
                settings.layout_processor_id
            )
            # Prepare GCS input
            gcs_doc = documentai.GcsDocument(
                gcs_uri=f"gs://{bucket_name}/{file_path}",
                mime_type="application/pdf"
            )
            gcs_docs = documentai.GcsDocuments(documents=[gcs_doc])
            input_config = documentai.BatchDocumentsInputConfig(gcs_documents=gcs_docs)
            output_gcs_uri = settings.get_gcs_output_uri()
            output_config = documentai.DocumentOutputConfig(
                gcs_output_config=documentai.DocumentOutputConfig.GcsOutputConfig(
                    gcs_uri=output_gcs_uri
                )
            )
            batch_request = documentai.BatchProcessRequest(
                name=processor_path,
                input_documents=input_config,
                document_output_config=output_config
            )
            logger.info(f"Starting batch_process_documents for file: {file_path} (Layout v2, GCS input)")
            operation = client.batch_process_documents(request=batch_request)
            logger.info(f"Batch operation started: {operation.operation.name}")
            op_result = operation.result(timeout=settings.PROCESSING_TIMEOUT)
            logger.info(f"Batch operation completed.")
            # Find the output file in the output bucket
            storage_client = storage.Client()
            output_bucket_name = settings.output_bucket
            output_bucket = storage_client.bucket(output_bucket_name)
            prefix = output_gcs_uri.replace(f"gs://{output_bucket_name}/", "")
            logger.info(f"Looking for output files with prefix: {prefix}")
            blobs = list(output_bucket.list_blobs(prefix=prefix))
            
            # Extract operation ID from the operation name
            operation_id = operation.operation.name.split('/')[-1]
            logger.info(f"Looking for output files for operation ID: {operation_id}")
            
            # Find the specific output file for this operation
            output_blob = None
            for blob in blobs:
                if blob.name.endswith(".json") and operation_id in blob.name:
                    output_blob = blob
                    logger.info(f"Found matching output blob: {blob.name}")
                    break
            
            # If not found by operation ID, fail - we need the specific operation's output
            if not output_blob:
                logger.error(f"No output blob found for operation ID {operation_id}")
                logger.error(f"Available blobs: {[blob.name for blob in blobs if blob.name.endswith('.json')]}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"No output JSON file found for operation ID {operation_id}. This indicates a Document AI processing error."
                )
            # Download and parse the output JSON
            output_json = json.loads(output_blob.download_as_text())
            # Extract text and page count
            document = output_json.get("document", {})
            output_text = document.get("text", "")
            pages_processed = len(document.get("pages", []))
            output_gcs_path = output_blob.name
            logger.info(f"Extracted {pages_processed} pages from batch output.")
            return output_gcs_path, pages_processed, output_text, output_text
        except Exception as e:
            logger.error(f"Error in Layout v2 processing (GCS batch): {e}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to process document with Layout processor (v2, GCS batch): {e}"
            )
    
    def process_single_file_layout_v3(self, bucket_name, file_path, processor_location=None):
        """Process a single file using the Layout processor v3 and return extracted text and page count only."""
        try:
            logger.info(f"[V3] Called with bucket_name={bucket_name}, file_path={file_path}, processor_location={processor_location}")
            processor_location = processor_location or os.getenv("PROCESSOR_LOCATION", "us-central1")
            logger.info(f"[V3] Using processor_location: {processor_location}")
            logger.info(f"[V3] Settings: PROJECT_ID={settings.PROJECT_ID}, LAYOUT_PROCESSOR_ID={settings.LAYOUT_PROCESSOR_ID}, LAYOUT_PROCESSOR_VERSION={settings.LAYOUT_PROCESSOR_VERSION}, PREPROCESSED_BUCKET={settings.PREPROCESSED_BUCKET}")
            output_gcs_uri = f"gs://{settings.PREPROCESSED_BUCKET}/batch_output/"
            logger.info(f"[V3] PREPROCESSED_BUCKET: {settings.PREPROCESSED_BUCKET}")
            logger.info(f"[V3] output_gcs_uri: {output_gcs_uri}")
            client = documentai.DocumentProcessorServiceClient(
                client_options=ClientOptions(
                    api_endpoint=f"{processor_location}-documentai.googleapis.com"
                )
            )
            processor_version_path = client.processor_version_path(
                settings.PROJECT_ID,
                processor_location,
                settings.LAYOUT_PROCESSOR_ID,
                settings.LAYOUT_PROCESSOR_VERSION
            )
            logger.info(f"[V3] processor_version_path: {processor_version_path}")
            gcs_doc = documentai.GcsDocument(
                gcs_uri=f"gs://{bucket_name}/{file_path}",
                mime_type="application/pdf"
            )
            input_config = documentai.BatchDocumentsInputConfig(
                gcs_documents=documentai.GcsDocuments(documents=[gcs_doc])
            )
            output_config = documentai.DocumentOutputConfig(
                gcs_output_config=documentai.DocumentOutputConfig.GcsOutputConfig(
                    gcs_uri=output_gcs_uri
                )
            )
            request = documentai.BatchProcessRequest(
                name=processor_version_path,
                input_documents=input_config,
                document_output_config=output_config
            )
            logger.info(f"[V3] BatchProcessRequest: {request}")
            logger.info(f"[V3] Starting batch_process_documents for file: {file_path}")
            operation = client.batch_process_documents(request=request)
            logger.info(f"[V3] Batch operation started: {operation.operation.name}")
            operation.result(timeout=settings.PROCESSING_TIMEOUT)
            # Find the output file in the output bucket
            storage_client = storage.Client()
            output_bucket = storage_client.bucket(settings.PREPROCESSED_BUCKET)
            
            # Extract operation ID from the operation name
            operation_id = operation.operation.name.split('/')[-1]
            logger.info(f"[V3] Looking for output files for operation ID: {operation_id}")
            
            # Look for files in the batch_output directory that match this operation
            blobs = list(output_bucket.list_blobs(prefix="batch_output/"))
            logger.info(f"[V3] Found {len(blobs)} total blobs in batch_output/")
            
            # Find the specific output file for this operation
            output_blob = None
            for blob in blobs:
                if blob.name.endswith(".json") and operation_id in blob.name:
                    output_blob = blob
                    logger.info(f"[V3] Found matching output blob: {blob.name}")
                    break
            
            # If not found by operation ID, fail - we need the specific operation's output
            if not output_blob:
                logger.error(f"No output blob found for operation ID {operation_id}")
                logger.error(f"Available blobs: {[blob.name for blob in blobs if blob.name.endswith('.json')]}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"No output JSON file found for operation ID {operation_id}. This indicates a Document AI processing error."
                )
            # Wait for non-empty output blob before parsing as JSON
            max_retries = 5
            delay = 3
            for attempt in range(1, max_retries + 1):
                text_data = output_blob.download_as_text()
                if text_data.strip():
                    break
                logger.warning(f"[V3] Output blob is empty on attempt {attempt}. Retrying after {delay} seconds...")
                time.sleep(delay)
                delay *= 2  # Exponential backoff
            else:
                raise HTTPException(500, "Output JSON blob is empty. Document AI may not have written content yet.")

            output_json = json.loads(text_data)
            chunks = output_json.get("chunkedDocument", {}).get("chunks", [])
            output_text = ""
            pages = set()
            for chunk in chunks:
                output_text += chunk.get("content", "")
                page_span = chunk.get("pageSpan", {})
                start = page_span.get("pageStart")
                end = page_span.get("pageEnd")
                if start and end:
                    pages.update(range(start, end + 1))
            pages_processed = len(pages)
            logger.info(f"[V3] Extracted text length: {len(output_text)}")
            logger.info(f"[V3] Extracted {pages_processed} pages from batch output.")
            prefix = output_gcs_uri.replace(f"gs://{settings.PREPROCESSED_BUCKET}/", "")
            logger.info(f"[V3] Looking for output files with prefix: {prefix}")
            blobs = list(output_bucket.list_blobs(prefix=prefix))
            logger.info(f"[V3] Found blobs: {[blob.name for blob in blobs]}")
            if output_blob:
                logger.info(f"[V3] Output blob name: {output_blob.name}")
                text_data = output_blob.download_as_text()
                logger.info(f"[V3] Output blob text (first 500 chars): {text_data[:500]}")
            return output_blob.name, pages_processed, output_text, text_data
        except Exception as e:
            logger.error(f"[V3] Error in Layout processing (GCS batch): {e}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to process document with Layout processor (v3): {e}"
            )



documentai_service = DocumentAIService()

