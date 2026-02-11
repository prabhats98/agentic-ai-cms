from typing import Dict, Any, List
import vertexai
from vertexai.generative_models import GenerativeModel, GenerationConfig


SYSTEM_PROMPT = """You are a contract analysis agent. Answer concisely and cite clause IDs when possible."""


class MyVertexAgent:
    def __init__(self, project_id: str, location: str = "us-central1", model_name: str = "gemini-2.5-pro"):
        vertexai.init(project=project_id, location=location)
        self.model = GenerativeModel(model_name)
        self.generation_config = GenerationConfig(
            temperature=0.2,
            top_p=0.9,
            top_k=40,
            max_output_tokens=1024,
        )

    def build_prompt(self, message: str, context_chunks: List[str]) -> str:
        context_text = "\n\n".join(context_chunks) if context_chunks else ""
        return f"{SYSTEM_PROMPT}\n\nContext:\n{context_text}\n\nUser:\n{message}\n\nAssistant:"

    def respond(self, message: str, context_chunks: List[str] | None = None) -> Dict[str, Any]:
        prompt = self.build_prompt(message, context_chunks or [])
        resp = self.model.generate_content([prompt], generation_config=self.generation_config)
        text = getattr(resp, "text", "")
        candidates = []
        if hasattr(resp, "candidates"):
            for c in resp.candidates:  # type: ignore[attr-defined]
                if hasattr(c, "text"):
                    candidates.append(c.text)
        return {"text": text.strip(), "candidates": candidates}


