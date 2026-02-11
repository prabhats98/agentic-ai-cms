"""
PDF validation utility for contract uploads.
Validates that uploaded files are actually PDF documents.
"""
from fastapi import UploadFile, HTTPException
from typing import Tuple
import os


def validate_pdf_file(file: UploadFile) -> Tuple[bool, str]:
    """
    Validate that the uploaded file is a PDF.
    
    Args:
        file: FastAPI UploadFile object
        
    Returns:
        Tuple of (is_valid, error_message)
        - is_valid: True if file is a valid PDF, False otherwise
        - error_message: Error message if validation fails, empty string if valid
    """
    # Check 1: File extension
    if not file.filename:
        return False, "File must have a filename"
    
    filename_lower = file.filename.lower()
    valid_extensions = ['.pdf']
    
    if not any(filename_lower.endswith(ext) for ext in valid_extensions):
        return False, f"File must be a PDF document. Received file: {file.filename}"
    
    # Check 2: Content-Type header
    content_type = file.content_type or ""
    if content_type and content_type not in ['application/pdf', 'application/x-pdf']:
        # Warning but not blocking - some systems may not set content-type correctly
        pass
    
    # Check 3: File magic bytes (PDF signature)
    # PDF files start with %PDF- followed by version number
    try:
        # Read first 8 bytes to check PDF signature
        file.file.seek(0)  # Reset file pointer
        header = file.file.read(8)
        file.file.seek(0)  # Reset file pointer for actual upload
        
        if not header.startswith(b'%PDF-'):
            return False, f"File does not appear to be a valid PDF. File signature does not match PDF format."
        
        # Check if it's a valid PDF version (should be 1.x or 2.x)
        try:
            version_str = header[5:8].decode('ascii', errors='ignore')
            version_parts = version_str.split('.')
            if len(version_parts) >= 1:
                major_version = int(version_parts[0])
                if major_version < 1 or major_version > 2:
                    return False, f"Unsupported PDF version: {version_str}. Supported versions: 1.0-2.0"
        except (ValueError, IndexError):
            # If we can't parse version, still accept if it starts with %PDF-
            pass
            
    except Exception as e:
        return False, f"Error reading file: {str(e)}"
    
    # Check 4: File size (optional - warn if too small or too large)
    if hasattr(file, 'size') and file.size:
        if file.size < 100:  # PDFs should be at least 100 bytes
            return False, "File is too small to be a valid PDF document"
        if file.size > 100 * 1024 * 1024:  # 100MB limit
            return False, "File is too large. Maximum file size is 100MB"
    
    return True, ""


def validate_pdf_file_sync(file_path: str) -> Tuple[bool, str]:
    """
    Validate a PDF file from a file path (for synchronous operations).
    
    Args:
        file_path: Path to the file
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not os.path.exists(file_path):
        return False, f"File not found: {file_path}"
    
    if not file_path.lower().endswith('.pdf'):
        return False, f"File must have .pdf extension. Received: {file_path}"
    
    try:
        with open(file_path, 'rb') as f:
            header = f.read(8)
            if not header.startswith(b'%PDF-'):
                return False, "File does not appear to be a valid PDF. File signature does not match PDF format."
    except Exception as e:
        return False, f"Error reading file: {str(e)}"
    
    return True, ""

