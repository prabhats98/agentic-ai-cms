from .base_agent import BaseAgent
from app.config import settings
from app.services.documentai_service import documentai_service
from app.services.file_processing_service import file_processing_service
from app.services.agent_progress_service import send_agent_progress
from app.logger import get_logger
import os
import json

logger = get_logger("agent.document_ai")

class DocumentAIAgent(BaseAgent):
    def __init__(self):
        super().__init__("document_ai")
        self.success_criteria = {"document_ai_extracted": True}

    def execute(self, state):
        logger.info(f"[DocumentAIAgent] Starting execute for contract_id: {getattr(state, 'contract_id', None)}")
        logger.info(f"[DocumentAIAgent] state.gcs_uri: {getattr(state, 'gcs_uri', None)}")
        logger.info(f"[DocumentAIAgent] state keys: {list(state.__dict__.keys()) if hasattr(state, '__dict__') else list(state.keys())}")
        contract_id = getattr(state, "contract_id", "")
        gcs_path = state.gcs_uri.replace(f"gs://{settings.RAW_BUCKET}/", "")
        send_agent_progress(
            contract_id=contract_id,
            agent=self.__class__.__name__,
            stage="download_document",
            message="Downloading contract from storage for Document AI processing",
        )
        processor_location = os.getenv("PROCESSOR_LOCATION", "us-central1")
        # Call Document AI Layout/Custom processor
        output_gcs_path, pages_processed, output_text, layout_json = documentai_service.process_single_file_layout_v3(
            settings.RAW_BUCKET, gcs_path, processor_location=processor_location
        )
        processor_used = "LAYOUT/CUSTOM_V3"
        logger.info(f"[DocumentAIAgent] GCS path: {gcs_path}, Processor location: {processor_location}")
        logger.info(f"[DocumentAIAgent] output_gcs_path: {output_gcs_path}, pages_processed: {pages_processed}, output_text length: {len(output_text) if output_text else 0}")
        logger.info(f"[DocumentAIAgent] layout_json type: {type(layout_json)}, length: {len(layout_json) if layout_json else 0}")
        if layout_json:
            logger.info(f"[DocumentAIAgent] Raw layout JSON (first 1000 chars): {str(layout_json)[:1000]}")
        layout_blocks = None
        if layout_json:
            try:
                layout_data = json.loads(layout_json) if isinstance(layout_json, str) else layout_json
                logger.info(f"[DocumentAIAgent] layout_data keys: {list(layout_data.keys())}")
                layout_blocks = layout_data.get("documentLayout", {}).get("blocks", [])
                logger.info(f"[DocumentAIAgent] Parsed layout blocks count: {len(layout_blocks)}")
                if layout_blocks:
                    logger.info(f"[DocumentAIAgent] First block sample: {json.dumps(layout_blocks[0])[:500]}")
            except Exception as e:
                import traceback
                logger.error(f"Failed to parse layout JSON: {e}\n{traceback.format_exc()}")
        page_blocks = {}
        if layout_blocks:
            def collect_blocks(blocks):
                for block in blocks:
                    page_start = block.get("pageSpan", {}).get("pageStart", 1)
                    page_end = block.get("pageSpan", {}).get("pageEnd", page_start)
                    for page in range(page_start, page_end + 1):
                        page_blocks.setdefault(page, []).append(block)
                    tb = block.get("textBlock", {})
                    if "blocks" in tb:
                        collect_blocks(tb["blocks"])
            collect_blocks(layout_blocks)
        logger.info(f"[DocumentAIAgent] Page blocks after parsing: { {k: len(v) for k, v in page_blocks.items()} }")
        if not page_blocks or all(not blocks for blocks in page_blocks.values()):
            logger.warning("[DocumentAIAgent] Layout/Custom processor v3 returned no content. Falling back to OCR processor...")
            send_agent_progress(
                contract_id=contract_id,
                agent=self.__class__.__name__,
                stage="fallback_ocr",
                message="Layout model returned no content, falling back to OCR processor",
            )
            output_gcs_path, pages_processed, output_text, _ = documentai_service.process_single_file_raw(
                settings.RAW_BUCKET, gcs_path
            )
            processor_used = "OCR"
            page_blocks = {1: [{"textBlock": {"text": output_text}}]}
        else:
            logger.info("[DocumentAIAgent] Layout processor output is non-empty. Using layout output.")
            send_agent_progress(
                contract_id=contract_id,
                agent=self.__class__.__name__,
                stage="layout_extracted",
                message=f"Extracted layout for {len(page_blocks)} page(s) with Document AI",
                progress={"pages": len(page_blocks)},
            )
        page_blocks_str_keys = {str(k): v for k, v in page_blocks.items()}
        converted_json_gcs_uri = None
        if layout_blocks:
            import json as _json
            converted_json = _json.dumps({"pages": page_blocks_str_keys})
            from app.services.storage_service import StorageService
            storage_service = StorageService()
            # Use a unique name for the converted JSON
            converted_blob_name = f"converted/{getattr(state, 'contract_id', 'unknown')}_document_ai_converted.json"
            converted_json_gcs_uri = storage_service.upload_string_to_gcs(
                settings.DOCUMENT_AI_CONVERTED_BUCKET,
                converted_blob_name,
                converted_json,
                content_type="application/json"
            )
            logger.info(f"[DocumentAIAgent] Uploaded converted JSON to: {converted_json_gcs_uri}")
            send_agent_progress(
                contract_id=contract_id,
                agent=self.__class__.__name__,
                stage="upload_converted_json",
                message="Structured page layout uploaded for downstream agents",
            )
        result = {
            "document_ai_extracted": True,
            "processor_used": processor_used,
            "converted_json_gcs_uri": converted_json_gcs_uri
        }
        agent_events = list(getattr(state, "agent_events", []))
        agent_status = "completed" if self.validate_success(result) else "failed"
        error_message = None
        if agent_status == "failed":
            error_message = "Document AI extraction failed: One or more success criteria not met."
            result["status"] = "failed"
            result["error_message"] = error_message
        else:
            result["status"] = "completed"
        agent_events.append({
            "agent": self.__class__.__name__,
            "status": agent_status,
            "result": result
        })
        self.log_execution(state, result)
        self.persist_state(state.contract_id, self.name, agent_status, {**result}, agent_events)
        updated_state = state.copy(update={**result, "agent_events": agent_events})
        return updated_state 