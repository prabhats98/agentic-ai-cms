"""
File processing service for coordinating upload and processing operations.
"""
from app.logger import get_logger
logger = get_logger("agent.file_processing_service")
import uuid
from typing import List
from fastapi import UploadFile, HTTPException, status
import json

from app.config import settings
from app.services.storage_service import StorageService
from app.services.documentai_service import DocumentAIService


class FileProcessingService:
    """Service for coordinating file upload and processing."""
    
    def __init__(self):
        self.storage_service = StorageService()
        self.documentai_service = DocumentAIService()
    

    def post_process(self, text):
        logger.info(f"[FileProcessingService] Input type: {type(text)}, length: {len(text) if hasattr(text, 'len') or isinstance(text, str) else 'N/A'}")
        logger.info(f"[FileProcessingService] Input text (first 1000 chars): {str(text)[:1000]}")
        try:
            data = json.loads(text)
            logger.info(f"[FileProcessingService] Parsed JSON keys: {list(data.keys())}")
            if "documentLayout" in data and "blocks" in data["documentLayout"]:
                blocks = data["documentLayout"]["blocks"]
                logger.info(f"[FileProcessingService] Found {len(blocks)} top-level blocks.")
                if blocks:
                    import json as _json
                    logger.info(f"[FileProcessingService] First block sample: {_json.dumps(blocks[0])[:500]}")
                pages = {}
                def extract_blocks(blocks):
                    for block in blocks:
                        page_start = block.get("pageSpan", {}).get("pageStart", 1)
                        page_end = block.get("pageSpan", {}).get("pageEnd", page_start)
                        if "blocks" in block.get("textBlock", {}):
                            extract_blocks(block["textBlock"]["blocks"])
                        text_val = block.get("textBlock", {}).get("text", "")
                        for page in range(page_start, page_end + 1):
                            if text_val:
                                pages.setdefault(page, []).append(text_val)
                extract_blocks(blocks)
                max_page = max(pages.keys()) if pages else 1
                page_array = ["\n".join(pages.get(i, [])) for i in range(1, max_page + 1)]
                logger.info(f"[FileProcessingService] Extracted {len(page_array)} pages from layout blocks.")
                if page_array:
                    logger.info(f"[FileProcessingService] First page preview: {page_array[0][:500]}")
                return page_array
        except Exception as e:
            import traceback
            logger.error(f"[FileProcessingService] Error parsing JSON or extracting blocks: {e}\n{traceback.format_exc()}")
        logger.info("[FileProcessingService] Fallback: splitting input by form feed.")
        result = text.split("\f")
        if result:
            logger.info(f"[FileProcessingService] Fallback result: {len(result)} pages, first page preview: {result[0][:500]}")
        return result

file_processing_service = FileProcessingService() 