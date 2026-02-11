# Expected environment variables from env.yaml or .env:
# PROJECT_ID, RAW_BUCKET, PREPROCESSED_BUCKET, DOCUMENT_AI_NEEDED, LAYOUT_PROCESSOR_ID, LAYOUT_PROCESSOR_VERSION, OCR_PROCESSOR_ID, CLAUSE_EXTRACTION_BUCKET, PROCESSING_TIMEOUT, PROCESSOR_LOCATION
import os

# Try to load from env.yaml first, then fallback to .env
def load_environment():
    try:
        # First try to load from env.yaml
        if os.path.exists("env.yaml"):
            try:
                import yaml
                with open("env.yaml", "r") as f:
                    env_data = yaml.safe_load(f)
                    for key, value in env_data.items():
                        os.environ[key] = str(value)
                print(f"Loaded environment variables from env.yaml: {list(env_data.keys())}")
            except ImportError:
                print("yaml module not available, trying .env file")
                # Fallback to .env file
                try:
                    from dotenv import load_dotenv
                    load_dotenv()
                    print("Loaded environment variables from .env file")
                except ImportError:
                    print("dotenv not available, using system environment variables")
        else:
            # Fallback to .env file
            try:
                from dotenv import load_dotenv
                load_dotenv()
                print("Loaded environment variables from .env file")
            except ImportError:
                print("dotenv not available, using system environment variables")
    except Exception as e:
        print(f"Error loading environment: {e}")
        # Fallback to .env file
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass

load_environment()

class Settings:
    PROJECT_ID = os.getenv("PROJECT_ID", "your-gcp-project")
    RAW_BUCKET = os.getenv("RAW_BUCKET", "your-raw-bucket")
    PREPROCESSED_BUCKET = os.getenv("PREPROCESSED_BUCKET", "your-preprocessed-bucket")  # Used for Document AI output
    DOCUMENT_AI_NEEDED = os.getenv("DOCUMENT_AI_NEEDED", "false").lower() == "true"
    LAYOUT_PROCESSOR_ID = os.getenv("LAYOUT_PROCESSOR_ID", "your-layout-processor-id")
    LAYOUT_PROCESSOR_VERSION = os.getenv("LAYOUT_PROCESSOR_VERSION", "pretrained")
    OCR_PROCESSOR_ID = os.getenv("OCR_PROCESSOR_ID", "your-ocr-processor-id")
    CLAUSE_EXTRACTION_BUCKET = os.getenv("CLAUSE_EXTRACTION_BUCKET", "your-clause-extraction-bucket")  # Used for Clause Extraction Agent output
    PROCESSING_TIMEOUT = int(os.getenv("PROCESSING_TIMEOUT", "600"))  # Timeout in seconds for Document AI batch
    DOCUMENT_AI_CONVERTED_BUCKET = os.getenv("DOCUMENT_AI_CONVERTED_BUCKET", "contract-document-ai-converted-bukcet")
    REGION = os.getenv("REGION", "us-central1")
    

    
    # CORS Configuration - Updated to include port 7000 and more permissive for development
    cors_origins_str = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:3001,http://localhost:8080,http://127.0.0.1:3000,http://127.0.0.1:3001,http://127.0.0.1:8080")
    CORS_ORIGINS = ["*"] if "*" in cors_origins_str else cors_origins_str.split(",")
    CORS_ALLOW_CREDENTIALS = os.getenv("CORS_ALLOW_CREDENTIALS", "true").lower() == "true"
    _cors_methods = os.getenv("CORS_ALLOW_METHODS", "GET,POST,PUT,DELETE,PATCH,OPTIONS")
    CORS_ALLOW_METHODS = _cors_methods.split(",") if isinstance(_cors_methods, str) else list(_cors_methods)
    CORS_ALLOW_HEADERS = os.getenv("CORS_ALLOW_HEADERS", "*").split(",") if os.getenv("CORS_ALLOW_HEADERS") != "*" else ["*"]
    FAISS_UPLOAD_BUCKET= os.getenv("FAISS_UPLOAD_BUCKET", "faiss-upload-bucket")
settings = Settings() 