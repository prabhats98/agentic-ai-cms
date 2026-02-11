"""
Git service for creating repositories and pushing code.
Supports GitHub and GitLab.
"""
import logging
import os
import tempfile
import subprocess
import json
from typing import Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger("git_service")


class GitService:
    """Service for Git repository operations."""

    def __init__(self):
        self.github_token = os.getenv("GITHUB_TOKEN")
        self.gitlab_token = os.getenv("GITLAB_TOKEN")
        self.gitlab_url = os.getenv("GITLAB_URL", "https://gitlab.com")
        self.default_provider = os.getenv("GIT_PROVIDER", "github").lower()
        self._git_available = None  # Cache git availability check

    def _check_git_available(self) -> bool:
        """Check if git is installed and available in PATH."""
        if self._git_available is not None:
            return self._git_available
        
        try:
            result = subprocess.run(
                ["git", "--version"],
                capture_output=True,
                text=True,
                timeout=5
            )
            self._git_available = result.returncode == 0
            if not self._git_available:
                logger.warning("Git command failed: %s", result.stderr)
            return self._git_available
        except FileNotFoundError:
            self._git_available = False
            logger.error("Git command not found in PATH")
            return False
        except subprocess.TimeoutExpired:
            logger.error("Git version check timed out")
            self._git_available = False
            return False
        except Exception as e:
            logger.error("Error checking git availability: %s", e)
            self._git_available = False
            return False

    def _run_git_command(self, cmd: list, cwd: str = None, check: bool = True) -> subprocess.CompletedProcess:
        """Run a git command with proper error handling."""
        if not self._check_git_available():
            raise RuntimeError(
                "Git is not installed or not available in PATH. "
                "Please install Git on your server:\n"
                "  - Ubuntu/Debian: sudo apt-get install git\n"
                "  - CentOS/RHEL: sudo yum install git\n"
                "  - macOS: brew install git\n"
                "  - Windows: Download from https://git-scm.com/download/win\n"
                "After installation, ensure git is in your PATH."
            )
        
        try:
            result = subprocess.run(
                cmd,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=60,
                check=check
            )
            return result
        except subprocess.CalledProcessError as e:
            logger.error("Git command failed: %s\nCommand: %s\nStdout: %s\nStderr: %s", 
                        e, cmd, e.stdout, e.stderr)
            raise RuntimeError(
                f"Git command failed: {' '.join(cmd)}\n"
                f"Error: {e.stderr or e.stdout or str(e)}"
            ) from e
        except FileNotFoundError:
            raise RuntimeError(
                "Git command not found. Please ensure Git is installed and in your PATH."
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(
                f"Git command timed out: {' '.join(cmd)}"
            )

    def _extract_environment_variables(
        self,
        code: str,
        deployment_info: Optional[Dict[str, Any]],
        env_vars: Optional[Dict[str, str]],
        agent_metadata: Optional[Dict[str, Any]],
    ) -> Dict[str, Dict[str, Any]]:
        """
        Extract all environment variables needed for the agent.
        Combines variables from deployment info, metadata, and AI code analysis.
        """
        all_env_vars = {}
        
        # 1. Add variables from deployment_info
        if deployment_info:
            if isinstance(deployment_info.get("envVars"), dict):
                for key, value in deployment_info["envVars"].items():
                    if key and value:
                        all_env_vars[key.upper()] = {
                            "description": f"Environment variable from deployment configuration",
                            "required": True,
                            "example": str(value)[:50] if len(str(value)) < 50 else str(value)[:47] + "...",
                        }
        
        # 2. Add variables from env_vars parameter
        if env_vars:
            for key, value in env_vars.items():
                if key:
                    key_upper = key.upper()
                    if key_upper not in all_env_vars:
                        all_env_vars[key_upper] = {
                            "description": f"Environment variable for {key.lower().replace('_', ' ')}",
                            "required": True,
                            "example": str(value)[:50] if value and len(str(value)) < 50 else "",
                        }
        
        # 3. Extract from agent metadata (prerequisites, config, etc.)
        if agent_metadata:
            # Check prerequisites
            plan = agent_metadata.get("plan") or {}
            prerequisites = plan.get("prerequisites", [])
            for pr in prerequisites:
                if pr.get("field_type") in ["secret", "text", "url"]:
                    key = pr.get("key", "").upper()
                    if key and key not in ["API_URL"]:  # Exclude api_url as it's not an env var
                        all_env_vars[key] = {
                            "description": pr.get("description") or pr.get("label", ""),
                            "required": pr.get("required", False),
                            "example": pr.get("example", ""),
                        }
            
            # Check deployment config
            deployment_config = agent_metadata.get("deploymentConfig") or {}
            for key, value in deployment_config.items():
                if key.upper() not in ["API_URL"] and value:
                    key_upper = key.upper()
                    if key_upper not in all_env_vars:
                        all_env_vars[key_upper] = {
                            "description": f"Configuration from deployment config",
                            "required": True,
                            "example": str(value)[:50] if len(str(value)) < 50 else "",
                        }
        
        # 4. Use AI to analyze code and detect environment variables
        try:
            ai_detected_vars = self._analyze_code_for_env_vars(code)
            for key, info in ai_detected_vars.items():
                key_upper = key.upper()
                if key_upper not in all_env_vars:
                    all_env_vars[key_upper] = info
                else:
                    # Merge with existing info, AI analysis takes precedence for description
                    existing = all_env_vars[key_upper]
                    all_env_vars[key_upper] = {
                        "description": info.get("description") or existing.get("description", ""),
                        "required": existing.get("required", True) or info.get("required", False),
                        "example": info.get("example") or existing.get("example", ""),
                    }
        except Exception as e:
            logger.warning(f"Failed to analyze code for environment variables: {e}")
        
        # 5. Always include GCP required variables
        gcp_required = {
            "GOOGLE_CLOUD_PROJECT": {
                "description": "Google Cloud Project ID where the agent will be deployed",
                "required": True,
                "example": "your-gcp-project-id",
            },
            "GOOGLE_CLOUD_LOCATION": {
                "description": "Google Cloud region/location for Vertex AI (e.g., us-central1)",
                "required": False,
                "example": "us-central1",
            },
        }
        
        for key, info in gcp_required.items():
            if key not in all_env_vars:
                all_env_vars[key] = info
        
        return all_env_vars

    def _analyze_code_for_env_vars(self, code: str) -> Dict[str, Dict[str, Any]]:
        """
        Use AI to analyze agent code and detect required environment variables.
        """
        try:
            from app.services.vertexai_service import vertexai_service
            
            # Limit code size for analysis
            code_sample = code[:3000] if len(code) > 3000 else code
            
            analysis_prompt = f"""Analyze the following Python agent code and identify ALL environment variables that are required for the agent to function properly.

Code:
```python
{code_sample}
```

Return a JSON object with this structure:
{{
  "detected_env_vars": [
    {{
      "key": "ENV_VAR_NAME",
      "description": "What this environment variable is used for",
      "required": true,
      "example": "example_value_if_known"
    }}
  ]
}}

Focus on:
- API keys (look for patterns like os.getenv(), os.environ[], os.environ.get(), environment variable access)
- Configuration values (database URLs, service endpoints, etc.)
- Secrets and tokens
- Service-specific credentials (Stripe, OpenAI, etc.)
- Any variables accessed via os.getenv, os.environ, or similar

Be thorough and include ALL environment variables that the code might need, even if they're not explicitly set in the code sample.

Return ONLY valid JSON, no markdown formatting, no code blocks."""

            response = vertexai_service.generate_text(analysis_prompt)
            
            # Parse AI response
            import re
            
            # Extract JSON from response (handle markdown code blocks)
            json_match = re.search(r'\{[^{}]*"detected_env_vars"[^{}]*\[[^\]]*\][^{}]*\}', response, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
            else:
                # Try to find JSON object
                json_match = re.search(r'\{.*"detected_env_vars".*\}', response, re.DOTALL)
                if json_match:
                    json_str = json_match.group(0)
                else:
                    # Try parsing the whole response
                    json_str = response.strip()
                    if json_str.startswith("```"):
                        json_str = json_str.split("```")[1]
                        if json_str.startswith("json"):
                            json_str = json_str[4:]
                    json_str = json_str.strip()
            
            parsed = json.loads(json_str)
            detected_vars = {}
            
            for var_info in parsed.get("detected_env_vars", []):
                key = var_info.get("key", "").upper()
                if key:
                    detected_vars[key] = {
                        "description": var_info.get("description", f"Environment variable: {key}"),
                        "required": var_info.get("required", True),
                        "example": var_info.get("example", ""),
                    }
            
            logger.info(f"AI detected {len(detected_vars)} environment variables from code analysis")
            return detected_vars
            
        except Exception as e:
            logger.warning(f"Failed to analyze code for environment variables using AI: {e}")
            return {}

    def _write_deployment_files(
        self,
        tmpdir: str,
        agent_id: str,
        agent_name: str,
        code: str,
        requirements: Optional[list],
        description: Optional[str],
        deployment_info: Optional[Dict[str, Any]],
        env_vars: Optional[Dict[str, str]],
        agent_metadata: Optional[Dict[str, Any]],
    ) -> None:
        """Write all deployment files to the repository directory."""
        # Write agent code
        agent_file = os.path.join(tmpdir, "agent.py")
        with open(agent_file, "w", encoding="utf-8") as f:
            f.write(code)

        # Write requirements.txt (always create, even if empty)
        req_file = os.path.join(tmpdir, "requirements.txt")
        
        # Extract requirements from multiple sources if not provided
        if not requirements:
            # Try to get from deployment_info first (most reliable)
            if deployment_info and deployment_info.get("requirements"):
                requirements = deployment_info.get("requirements")
            # Try to get from agent_metadata
            elif agent_metadata:
                if agent_metadata.get("requirements"):
                    requirements = agent_metadata.get("requirements")
                # Check deployment config
                elif agent_metadata.get("deploymentConfig", {}).get("requirements"):
                    requirements = agent_metadata.get("deploymentConfig", {}).get("requirements")
        
        # If still no requirements, try to detect from code
        if not requirements and code:
            try:
                # Use a simple import detection to find requirements
                import re
                imports = re.findall(r'^import\s+(\w+)|^from\s+(\w+)', code, re.MULTILINE)
                detected_packages = set()
                for match in imports:
                    package = match[0] or match[1]
                    if package and not package.startswith('_'):
                        # Map common imports to package names
                        package_map = {
                            'stripe': 'stripe',
                            'requests': 'requests',
                            'json': None,  # Built-in
                            'os': None,  # Built-in
                            'sys': None,  # Built-in
                            'datetime': None,  # Built-in
                            'typing': None,  # Built-in
                            'pathlib': None,  # Built-in
                            'google': 'google-cloud-aiplatform',
                            'vertexai': 'google-cloud-aiplatform[agent_engines]',
                        }
                        if package in package_map and package_map[package]:
                            detected_packages.add(package_map[package])
                if detected_packages:
                    requirements = list(detected_packages)
                    logger.info(f"Auto-detected requirements from code: {requirements}")
            except Exception as e:
                logger.warning(f"Failed to auto-detect requirements from code: {e}")
        
        # Ensure requirements is a list
        if requirements:
            if isinstance(requirements, str):
                requirements = [requirements]
            elif not isinstance(requirements, (list, tuple)):
                requirements = [str(requirements)]
            # Filter out empty strings and normalize
            requirements = [r.strip() for r in requirements if r and str(r).strip()]
            # Remove duplicates while preserving order
            seen = set()
            unique_requirements = []
            for req in requirements:
                req_name = req.split(">=")[0].split("==")[0].split(">")[0].split("<")[0].strip()
                if req_name not in seen:
                    seen.add(req_name)
                    unique_requirements.append(req)
            requirements = unique_requirements
        
        with open(req_file, "w", encoding="utf-8") as f:
            if requirements:
                f.write("\n".join(requirements))
                f.write("\n")
            else:
                f.write("# No additional requirements\n")
                f.write("# Add Python package dependencies here, one per line\n")
                f.write("# Example: requests>=2.28.0\n")

        # Write deployment configuration
        deployment_config = {
            "agent_id": agent_id,
            "agent_name": agent_name,
            "description": description or "",
            "provider": "vertex_ai_agent_builder",
            "deployment_info": deployment_info or {},
            "created_at": datetime.utcnow().isoformat() + "Z",
        }
        if agent_metadata:
            deployment_config["metadata"] = {
                k: v for k, v in agent_metadata.items()
                if k not in ["generatedCode"]  # Exclude large code from metadata
            }
        
        deployment_file = os.path.join(tmpdir, "deployment.json")
        with open(deployment_file, "w", encoding="utf-8") as f:
            json.dump(deployment_config, f, indent=2, default=str)

        # Extract and analyze environment variables
        all_env_vars = self._extract_environment_variables(
            code, deployment_info, env_vars, agent_metadata
        )
        
        # Write actual .env file with values from deployment (if available)
        env_file = os.path.join(tmpdir, ".env")
        env_example_file = os.path.join(tmpdir, ".env.example")
        
        # Create .env file with actual values
        with open(env_file, "w", encoding="utf-8") as f:
            f.write("# Environment Variables\n")
            f.write("# This file contains actual environment variable values\n")
            f.write("# This file IS committed to git for immediate usability\n")
            f.write("# ⚠️  WARNING: If you add sensitive API keys or secrets, use .env.local instead (not committed)\n\n")
            
            if all_env_vars:
                # Group by category
                gcp_vars = {}
                api_keys = {}
                other_vars = {}
                
                for key, info in all_env_vars.items():
                    key_lower = key.lower()
                    if "google" in key_lower or "gcp" in key_lower or "vertex" in key_lower or "project" in key_lower:
                        gcp_vars[key] = info
                    elif "api" in key_lower or "key" in key_lower or "token" in key_lower or "secret" in key_lower:
                        api_keys[key] = info
                    else:
                        other_vars[key] = info
                
                # Get actual values from env_vars, deployment_info, or agent_metadata
                def get_actual_value(key):
                    # Special handling for GCP project and location
                    if key == "GOOGLE_CLOUD_PROJECT":
                        # Check deployment_info first (most reliable)
                        if deployment_info and deployment_info.get("projectId"):
                            return deployment_info.get("projectId")
                        # Check agent_metadata
                        if agent_metadata:
                            dep_info = agent_metadata.get("deploymentInfo", {})
                            if dep_info.get("projectId"):
                                return dep_info.get("projectId")
                            # Check deployment config
                            dep_config = agent_metadata.get("deploymentConfig", {})
                            if "projectId" in dep_config:
                                return str(dep_config["projectId"])
                            if "project_id" in dep_config:
                                return str(dep_config["project_id"])
                    
                    if key == "GOOGLE_CLOUD_LOCATION":
                        # Check deployment_info first
                        if deployment_info and deployment_info.get("location"):
                            return deployment_info.get("location")
                        # Check agent_metadata
                        if agent_metadata:
                            dep_info = agent_metadata.get("deploymentInfo", {})
                            if dep_info.get("location"):
                                return dep_info.get("location")
                            # Check deployment config
                            dep_config = agent_metadata.get("deploymentConfig", {})
                            if "location" in dep_config:
                                return str(dep_config["location"])
                            if "vertex_location" in dep_config:
                                return str(dep_config["vertex_location"])
                    
                    # Check env_vars parameter first (most direct, user-provided values)
                    if env_vars:
                        # Try exact match
                        if key in env_vars:
                            value = env_vars[key]
                            if value and str(value).strip() and str(value).strip() not in ["<required>", "<optional>", ""]:
                                return str(value).strip()
                        # Try case-insensitive match
                        for k, v in env_vars.items():
                            if k.upper() == key:
                                if v and str(v).strip() and str(v).strip() not in ["<required>", "<optional>", ""]:
                                    return str(v).strip()
                    
                    # Check deployment_info envVars
                    if deployment_info:
                        dep_env_vars = deployment_info.get("envVars", {})
                        if dep_env_vars:
                            if key in dep_env_vars:
                                value = dep_env_vars[key]
                                if value and str(value).strip() and str(value).strip() not in ["<required>", "<optional>", ""]:
                                    return str(value).strip()
                            # Try case-insensitive match
                            for k, v in dep_env_vars.items():
                                if k.upper() == key:
                                    if v and str(v).strip() and str(v).strip() not in ["<required>", "<optional>", ""]:
                                        return str(v).strip()
                    
                    # Check agent_metadata envVars
                    if agent_metadata:
                        meta_env_vars = agent_metadata.get("envVars", {})
                        if meta_env_vars:
                            if key in meta_env_vars:
                                value = meta_env_vars[key]
                                if value and str(value).strip() and str(value).strip() not in ["<required>", "<optional>", ""]:
                                    return str(value).strip()
                            # Try case-insensitive match
                            for k, v in meta_env_vars.items():
                                if k.upper() == key:
                                    if v and str(v).strip() and str(v).strip() not in ["<required>", "<optional>", ""]:
                                        return str(v).strip()
                        
                        # Check deploymentConfig (prerequisites values are stored here)
                        dep_config = agent_metadata.get("deploymentConfig", {})
                        if dep_config:
                            # Try exact match first
                            if key in dep_config:
                                value = dep_config[key]
                                if value and str(value).strip() and str(value).strip() not in ["<required>", "<optional>", ""]:
                                    return str(value).strip()
                            # Try case-insensitive match
                            for k, v in dep_config.items():
                                if k.upper() == key:
                                    if v and str(v).strip() and str(v).strip() not in ["<required>", "<optional>", ""]:
                                        return str(v).strip()
                    
                    return None
                
                # Write GCP/Google Cloud variables
                if gcp_vars:
                    f.write("# Google Cloud Platform Configuration\n")
                    for key, info in sorted(gcp_vars.items()):
                        actual_value = get_actual_value(key)
                        desc = info.get("description", "")
                        example = info.get("example", "")
                        required = info.get("required", True)
                        f.write(f"# {desc}\n" if desc else "")
                        if example and not actual_value:
                            f.write(f"# Example: {example}\n")
                        if actual_value:
                            f.write(f"{key}={actual_value}\n")
                        else:
                            f.write(f"{key}={'<required>' if required else '<optional>'}\n")
                        f.write("\n")
                
                # Write API keys and secrets
                if api_keys:
                    f.write("# API Keys and Secrets\n")
                    for key, info in sorted(api_keys.items()):
                        actual_value = get_actual_value(key)
                        desc = info.get("description", "")
                        example = info.get("example", "")
                        required = info.get("required", True)
                        f.write(f"# {desc}\n" if desc else "")
                        if example and not actual_value:
                            f.write(f"# Example: {example}\n")
                        if actual_value:
                            f.write(f"{key}={actual_value}\n")
                        else:
                            f.write(f"{key}={'<required>' if required else '<optional>'}\n")
                        f.write("\n")
                
                # Write other variables
                if other_vars:
                    f.write("# Other Configuration\n")
                    for key, info in sorted(other_vars.items()):
                        actual_value = get_actual_value(key)
                        desc = info.get("description", "")
                        example = info.get("example", "")
                        required = info.get("required", True)
                        f.write(f"# {desc}\n" if desc else "")
                        if example and not actual_value:
                            f.write(f"# Example: {example}\n")
                        if actual_value:
                            f.write(f"{key}={actual_value}\n")
                        else:
                            f.write(f"{key}={'<required>' if required else '<optional>'}\n")
                        f.write("\n")
            else:
                f.write("# No environment variables detected\n")
                f.write("# If your agent requires environment variables, they will be detected automatically\n")
        
        # Write .env.example file (template without actual values)
        with open(env_example_file, "w", encoding="utf-8") as f:
            f.write("# Environment Variables Template\n")
            f.write("# This is a template file. Copy values from .env if needed.\n")
            f.write("# DO NOT commit .env file to git (it's in .gitignore)\n\n")
            
            if all_env_vars:
                # Group by category
                gcp_vars = {}
                api_keys = {}
                other_vars = {}
                
                for key, info in all_env_vars.items():
                    key_lower = key.lower()
                    if "google" in key_lower or "gcp" in key_lower or "vertex" in key_lower or "project" in key_lower:
                        gcp_vars[key] = info
                    elif "api" in key_lower or "key" in key_lower or "token" in key_lower or "secret" in key_lower:
                        api_keys[key] = info
                    else:
                        other_vars[key] = info
                
                # Write GCP/Google Cloud variables
                if gcp_vars:
                    f.write("# Google Cloud Platform Configuration\n")
                    for key, info in sorted(gcp_vars.items()):
                        desc = info.get("description", "")
                        example = info.get("example", "")
                        required = info.get("required", True)
                        f.write(f"# {desc}\n" if desc else "")
                        if example:
                            f.write(f"# Example: {example}\n")
                        f.write(f"{key}={'<required>' if required else '<optional>'}\n")
                        f.write("\n")
                
                # Write API keys and secrets
                if api_keys:
                    f.write("# API Keys and Secrets\n")
                    for key, info in sorted(api_keys.items()):
                        desc = info.get("description", "")
                        example = info.get("example", "")
                        required = info.get("required", True)
                        f.write(f"# {desc}\n" if desc else "")
                        if example:
                            f.write(f"# Example: {example}\n")
                        f.write(f"{key}={'<required>' if required else '<optional>'}\n")
                        f.write("\n")
                
                # Write other variables
                if other_vars:
                    f.write("# Other Configuration\n")
                    for key, info in sorted(other_vars.items()):
                        desc = info.get("description", "")
                        example = info.get("example", "")
                        required = info.get("required", True)
                        f.write(f"# {desc}\n" if desc else "")
                        if example:
                            f.write(f"# Example: {example}\n")
                        f.write(f"{key}={'<required>' if required else '<optional>'}\n")
                        f.write("\n")
            else:
                f.write("# No environment variables detected\n")
                f.write("# If your agent requires environment variables, they will be detected automatically\n")

        # Write .gitignore
        gitignore_file = os.path.join(tmpdir, ".gitignore")
        with open(gitignore_file, "w", encoding="utf-8") as f:
            f.write("# Python\n")
            f.write("__pycache__/\n")
            f.write("*.py[cod]\n")
            f.write("*$py.class\n")
            f.write("*.so\n")
            f.write(".Python\n")
            f.write("env/\n")
            f.write("venv/\n")
            f.write("ENV/\n")
            f.write(".venv\n")
            f.write("\n# IDE\n")
            f.write(".vscode/\n")
            f.write(".idea/\n")
            f.write("*.swp\n")
            f.write("*.swo\n")
            f.write("\n# OS\n")
            f.write(".DS_Store\n")
            f.write("Thumbs.db\n")
            f.write("\n# Note: .env is committed to make the repository immediately usable\n")
            f.write("# Use .env.local for sensitive API keys or personal overrides (not committed)\n")
            f.write(".env.local\n")

        # Write deployment script
        deploy_script = os.path.join(tmpdir, "deploy.py")
        deploy_script_content = '''#!/usr/bin/env python3
"""
Deploy agent to Vertex AI Agent Builder.

This script:
1. Loads agent code from agent.py
2. Loads requirements from requirements.txt
3. Loads environment variables from .env file
4. Deploys the agent to Vertex AI Agent Builder
5. Updates deployment.json with deployment information

Usage:
    python deploy.py

Environment Variables Required:
    GOOGLE_CLOUD_PROJECT: Your GCP project ID
    GOOGLE_CLOUD_LOCATION: GCP region (default: us-central1)
"""
import json
import os
import sys
from pathlib import Path
from datetime import datetime

try:
    from google.cloud import aiplatform
    from vertexai import agent_engines
except ImportError:
    print("ERROR: Required packages not installed.")
    print("Install with: pip install google-cloud-aiplatform[agent_engines]")
    sys.exit(1)

def load_deployment_config():
    """Load deployment configuration from deployment.json"""
    config_path = Path(__file__).parent / "deployment.json"
    if not config_path.exists():
        print(f"ERROR: deployment.json not found at {config_path}")
        sys.exit(1)
    
    with open(config_path, "r") as f:
        return json.load(f)

def save_deployment_config(config):
    """Save updated deployment configuration to deployment.json"""
    config_path = Path(__file__).parent / "deployment.json"
    with open(config_path, "w") as f:
        json.dump(config, f, indent=2, default=str)

def load_agent_code():
    """Load agent code from agent.py"""
    code_path = Path(__file__).parent / "agent.py"
    if not code_path.exists():
        print(f"ERROR: agent.py not found at {code_path}")
        sys.exit(1)
    
    with open(code_path, "r") as f:
        return f.read()

def load_requirements():
    """Load requirements from requirements.txt"""
    req_path = Path(__file__).parent / "requirements.txt"
    if not req_path.exists():
        return []
    
    with open(req_path, "r") as f:
        return [line.strip() for line in f if line.strip() and not line.startswith("#")]

def load_env_vars():
    """Load environment variables from .env file, .env.local (for overrides), and system environment"""
    env_vars = {}
    
    # Load from .env file (committed, contains base configuration)
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        with open(env_path, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    if key and value and value not in ["<required>", "<optional>"]:
                        env_vars[key] = value
    
    # Load from .env.local file (not committed, for sensitive overrides)
    env_local_path = Path(__file__).parent / ".env.local"
    if env_local_path.exists():
        with open(env_local_path, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    if key and value:
                        env_vars[key] = value  # .env.local overrides .env
    
    # Also load from actual environment (system env vars override file vars)
    for key, value in os.environ.items():
        if key.startswith(("GOOGLE_", "VERTEX_", "GCP_")) or key in env_vars:
            env_vars[key] = value
    
    return env_vars

def validate_environment():
    """Validate required environment variables - loads from .env file first"""
    # Try to load from .env file first
    env_path = Path(__file__).parent / ".env"
    project_id = None
    
    if env_path.exists():
        with open(env_path, "r") as f:
            for line in f:
                line = line.strip()
                if line.startswith("GOOGLE_CLOUD_PROJECT=") and "=" in line:
                    project_id = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if project_id and project_id not in ["<required>", "<optional>"]:
                        break
    
    # Fallback to environment variable
    if not project_id or project_id in ["<required>", "<optional>"]:
        project_id = os.environ.get("GOOGLE_CLOUD_PROJECT")
    
    if not project_id or project_id in ["<required>", "<optional>"]:
        print("ERROR: GOOGLE_CLOUD_PROJECT not set")
        print("The .env file should have been created with the project ID.")
        print("Check .env file or set with: export GOOGLE_CLOUD_PROJECT=your-project-id")
        sys.exit(1)
    
    return project_id

def find_agent_class(agent_module):
    """Find the Agent class in the module"""
    AgentClass = None
    for name in dir(agent_module):
        obj = getattr(agent_module, name)
        if isinstance(obj, type):
            # Check if it looks like an agent class
            if "Agent" in name or (hasattr(obj, "execute") and callable(getattr(obj, "execute"))):
                AgentClass = obj
                break
    
    # If not found, try common names
    if not AgentClass:
        for name in ["Agent", "MyAgent", "CustomAgent"]:
            if hasattr(agent_module, name):
                obj = getattr(agent_module, name)
                if isinstance(obj, type):
                    AgentClass = obj
                    break
    
    return AgentClass

def deploy():
    """Deploy agent to Vertex AI Agent Builder"""
    print("=" * 60)
    print("Vertex AI Agent Builder - Deployment Script")
    print("=" * 60)
    
    # Load configuration
    print("\\n[1/5] Loading deployment configuration...")
    config = load_deployment_config()
    agent_name = config.get("agent_name", "Unknown Agent")
    agent_id = config.get("agent_id", "unknown")
    
    # Load code
    print("[2/5] Loading agent code...")
    code = load_agent_code()
    if not code or len(code.strip()) == 0:
        print("ERROR: agent.py is empty")
        sys.exit(1)
    
    # Load requirements
    print("[3/5] Loading requirements...")
    requirements = load_requirements()
    
    # Load environment variables
    print("[4/5] Loading environment variables...")
    env_vars = load_env_vars()
    
    # Filter out empty env vars (Vertex AI requires non-empty values)
    env_vars = {k: v for k, v in env_vars.items() if v and str(v).strip() != ""}
    
    # Validate environment and load from .env
    project_id = validate_environment()
    
    # Load location from .env file or environment
    location = None
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        with open(env_path, "r") as f:
            for line in f:
                line = line.strip()
                if line.startswith("GOOGLE_CLOUD_LOCATION=") and "=" in line:
                    location = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if location and location not in ["<required>", "<optional>"]:
                        break
    
    if not location or location in ["<required>", "<optional>"]:
        location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
    
    print(f"\\nDeployment Summary:")
    print(f"  Agent Name: {agent_name}")
    print(f"  Agent ID: {agent_id}")
    print(f"  Project: {project_id}")
    print(f"  Location: {location}")
    print(f"  Requirements: {len(requirements)} packages")
    print(f"  Environment Variables: {len(env_vars)} variables")
    if env_vars:
        print(f"    Variables: {', '.join(sorted(env_vars.keys()))}")
    
    try:
        # Initialize Vertex AI
        print(f"\\n[5/5] Initializing Vertex AI...")
        aiplatform.init(project=project_id, location=location)
        
        # Create agent from code
        print("\\nCreating agent instance from code...")
        import types
        agent_module = types.ModuleType("agent_module")
        exec(code, agent_module.__dict__)
        
        # Find Agent class
        AgentClass = find_agent_class(agent_module)
        if not AgentClass:
            print("ERROR: Could not find Agent class in agent.py")
            print("Expected a class with 'Agent' in the name or an 'execute' method")
            sys.exit(1)
        
        print(f"Found agent class: {AgentClass.__name__}")
        agent_instance = AgentClass()
        
        # Create queryable agent
        print("Creating queryable agent...")
        queryable_agent = agent_engines.create_agent_from_python_object(agent_instance)
        
        # Prepare deployment arguments
        deploy_kwargs = {
            "display_name": agent_name,
            "description": config.get("description", f"Deployed agent: {agent_name}"),
        }
        
        if requirements:
            deploy_kwargs["requirements"] = requirements
        
        if env_vars:
            deploy_kwargs["env_vars"] = env_vars
        
        # Deploy to Vertex AI
        print("\\n🚀 Deploying to Vertex AI Agent Builder...")
        print("This may take a few minutes...")
        
        remote_agent = agent_engines.create(
            agent_engine=queryable_agent,
            **deploy_kwargs
        )
        
        # Extract deployment information
        resource_name = getattr(remote_agent, "resource_name", None) or getattr(remote_agent, "name", None) or str(remote_agent)
        
        # Extract deployment ID from resource name
        # Format: projects/{project}/locations/{location}/agents/{agent_id}
        deployment_id = resource_name.split("/")[-1] if "/" in resource_name else resource_name
        
        # Update deployment.json
        deployment_info = config.get("deployment_info", {})
        deployment_info.update({
            "agentResourceName": resource_name,
            "deploymentId": deployment_id,
            "status": "deployed",
            "deployedAt": datetime.utcnow().isoformat() + "Z",
            "projectId": project_id,
            "location": location,
        })
        config["deployment_info"] = deployment_info
        save_deployment_config(config)
        
        # Success message
        print("\\n" + "=" * 60)
        print("✅ Deployment Successful!")
        print("=" * 60)
        print(f"\\nResource Name: {resource_name}")
        print(f"Deployment ID: {deployment_id}")
        print(f"\\nView in Console: https://console.cloud.google.com/vertex-ai/agents")
        print(f"\\ndeployment.json has been updated with deployment information.")
        
    except Exception as e:
        print("\\n" + "=" * 60)
        print("❌ Deployment Failed")
        print("=" * 60)
        print(f"\\nError: {e}")
        print("\\nTroubleshooting:")
        print("1. Verify GOOGLE_CLOUD_PROJECT is set correctly")
        print("2. Check that Vertex AI API is enabled in your project")
        print("3. Verify authentication: gcloud auth application-default login")
        print("4. Check that all required environment variables are set")
        print("5. Review the error message above for specific issues")
        import traceback
        print("\\nFull traceback:")
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    deploy()
'''
        with open(deploy_script, "w", encoding="utf-8") as f:
            f.write(deploy_script_content)
        
        # Make deploy script executable
        os.chmod(deploy_script, 0o755)

        # Write undeploy script
        undeploy_script = os.path.join(tmpdir, "undeploy.py")
        undeploy_script_content = '''#!/usr/bin/env python3
"""
Undeploy (delete) agent from Vertex AI Agent Builder.

This script:
1. Loads deployment information from deployment.json
2. Deletes the agent from Vertex AI Agent Builder
3. Updates deployment.json to reflect undeployment

Usage:
    python undeploy.py

⚠️  WARNING: This permanently deletes the agent from Vertex AI.
"""
import json
import os
import sys
from pathlib import Path
from datetime import datetime

try:
    from google.auth import default
    from google.auth.transport.requests import Request
    import requests
except ImportError:
    print("ERROR: Required packages not installed.")
    print("Install with: pip install google-auth requests")
    sys.exit(1)

def load_deployment_config():
    """Load deployment configuration from deployment.json"""
    config_path = Path(__file__).parent / "deployment.json"
    if not config_path.exists():
        print(f"ERROR: deployment.json not found at {config_path}")
        sys.exit(1)
    
    with open(config_path, "r") as f:
        return json.load(f)

def save_deployment_config(config):
    """Save updated deployment configuration to deployment.json"""
    config_path = Path(__file__).parent / "deployment.json"
    with open(config_path, "w") as f:
        json.dump(config, f, indent=2, default=str)

def undeploy():
    """Undeploy (delete) agent from Vertex AI Agent Builder"""
    print("=" * 60)
    print("Vertex AI Agent Builder - Undeployment Script")
    print("=" * 60)
    
    # Load configuration
    print("\\nLoading deployment configuration...")
    config = load_deployment_config()
    
    agent_name = config.get("agent_name", "Unknown Agent")
    agent_id = config.get("agent_id", "unknown")
    deployment_info = config.get("deployment_info", {})
    agent_resource_name = deployment_info.get("agentResourceName")
    
    if not agent_resource_name:
        print("\\n❌ ERROR: agentResourceName not found in deployment.json")
        print("The agent may not be deployed or deployment.json is missing information.")
        print("\\nIf you believe the agent is deployed, check:")
        print("1. Vertex AI Console: https://console.cloud.google.com/vertex-ai/agents")
        print("2. Verify deployment.json contains deployment_info.agentResourceName")
        sys.exit(1)
    
    # Extract information from resource name
    # Format: projects/{project}/locations/{location}/agents/{agent_id}
    parts = agent_resource_name.split("/")
    if len(parts) < 6 or parts[-2] != "agents":
        print(f"\\n❌ ERROR: Invalid agent resource name format: {agent_resource_name}")
        print("Expected format: projects/{project}/locations/{location}/agents/{agent_id}")
        sys.exit(1)
    
    project_id = parts[1]
    location = parts[3]
    vertex_agent_id = parts[-1]
    
    print(f"\\nAgent Information:")
    print(f"  Name: {agent_name}")
    print(f"  Agent ID: {agent_id}")
    print(f"  Resource Name: {agent_resource_name}")
    print(f"  Project: {project_id}")
    print(f"  Location: {location}")
    print(f"  Vertex AI Agent ID: {vertex_agent_id}")
    
    # Confirm deletion
    print("\\n" + "=" * 60)
    print("⚠️  WARNING: This will permanently delete the agent from Vertex AI!")
    print("=" * 60)
    print("\\nThis action cannot be undone.")
    print("The agent code and metadata will remain in this repository.")
    
    confirm = input("\\nType 'yes' to confirm deletion, or anything else to cancel: ")
    if confirm.lower() != "yes":
        print("\\n✅ Cancelled. Agent was not deleted.")
        sys.exit(0)
    
    try:
        # Get credentials
        print("\\nAuthenticating with Google Cloud...")
        credentials, project = default()
        credentials.refresh(Request())
        
        # Construct API endpoint
        api_endpoint = f"https://{location}-aiplatform.googleapis.com/v1/{agent_resource_name}"
        
        # Make DELETE request
        headers = {
            "Authorization": f"Bearer {credentials.token}",
            "Content-Type": "application/json",
        }
        
        print(f"\\n🗑️  Sending delete request to Vertex AI...")
        print(f"Endpoint: {api_endpoint}")
        
        response = requests.delete(api_endpoint, headers=headers, timeout=60)
        
        if response.status_code == 200 or response.status_code == 204:
            # Update deployment.json
            deployment_info.update({
                "status": "deleted",
                "deletedAt": datetime.utcnow().isoformat() + "Z",
                "agentResourceName": None,  # Clear resource name
            })
            config["deployment_info"] = deployment_info
            save_deployment_config(config)
            
            print("\\n" + "=" * 60)
            print("✅ Successfully Undeployed!")
            print("=" * 60)
            print(f"\\nAgent '{agent_name}' (ID: {vertex_agent_id}) has been deleted from Vertex AI.")
            print(f"\\ndeployment.json has been updated.")
            
        elif response.status_code == 404:
            print("\\n" + "=" * 60)
            print("⚠️  Agent Not Found")
            print("=" * 60)
            print(f"\\nThe agent may already be deleted or the resource name is incorrect.")
            print(f"\\nChecking Vertex AI Console: https://console.cloud.google.com/vertex-ai/agents")
            
            # Still update deployment.json to reflect that it's not deployed
            deployment_info.update({
                "status": "not_found",
                "checkedAt": datetime.utcnow().isoformat() + "Z",
            })
            config["deployment_info"] = deployment_info
            save_deployment_config(config)
            
        elif response.status_code == 403:
            print("\\n" + "=" * 60)
            print("❌ Permission Denied")
            print("=" * 60)
            print(f"\\nYou don't have permission to delete this agent.")
            print(f"\\nCheck:")
            print(f"1. You have the 'aiplatform.agents.delete' permission")
            print(f"2. You're authenticated with the correct account")
            print(f"3. Run: gcloud auth application-default login")
            sys.exit(1)
            
        else:
            error_text = response.text[:500] if response.text else "No error details"
            print("\\n" + "=" * 60)
            print("❌ Undeployment Failed")
            print("=" * 60)
            print(f"\\nStatus Code: {response.status_code}")
            print(f"Error: {error_text}")
            print(f"\\nTroubleshooting:")
            print(f"1. Verify the agent resource name is correct")
            print(f"2. Check your authentication: gcloud auth application-default login")
            print(f"3. Verify you have delete permissions")
            print(f"4. Check Vertex AI Console for agent status")
            sys.exit(1)
        
    except requests.exceptions.RequestException as e:
        print("\\n" + "=" * 60)
        print("❌ Network Error")
        print("=" * 60)
        print(f"\\nFailed to connect to Vertex AI API: {e}")
        print(f"\\nCheck your internet connection and try again.")
        sys.exit(1)
        
    except Exception as e:
        print("\\n" + "=" * 60)
        print("❌ Undeployment Failed")
        print("=" * 60)
        print(f"\\nError: {e}")
        print(f"\\nTroubleshooting:")
        print(f"1. Verify authentication: gcloud auth application-default login")
        print(f"2. Check that the agent resource name is correct")
        print(f"3. Review the error message above")
        import traceback
        print("\\nFull traceback:")
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    undeploy()
'''
        with open(undeploy_script, "w", encoding="utf-8") as f:
            f.write(undeploy_script_content)
        
        # Make undeploy script executable
        os.chmod(undeploy_script, 0o755)

        # Write comprehensive README.md
        readme_file = os.path.join(tmpdir, "README.md")
        repo_description = description or f"AI Agent generated via Agent Builder"
        with open(readme_file, "w", encoding="utf-8") as f:
            f.write(f"# {agent_name}\n\n")
            f.write(f"{repo_description}\n\n")
            f.write(f"## Agent Information\n\n")
            f.write(f"- **Agent ID**: `{agent_id}`\n")
            f.write(f"- **Agent Name**: {agent_name}\n")
            if description:
                f.write(f"- **Description**: {description}\n")
            f.write(f"- **Generated At**: {datetime.utcnow().isoformat()}Z\n")
            if deployment_info:
                f.write(f"- **Deployment Status**: {deployment_info.get('status', 'unknown')}\n")
                if deployment_info.get('agentResourceName'):
                    f.write(f"- **Resource Name**: `{deployment_info.get('agentResourceName')}`\n")
            f.write("\n")
            
            f.write("## Files\n\n")
            f.write("- `agent.py` - Main agent implementation\n")
            f.write("- `requirements.txt` - Python dependencies\n")
            f.write("- `deployment.json` - Deployment configuration and metadata\n")
            f.write("- `.env` - Environment variables with actual values (not committed to git)\n")
            f.write("- `.env.example` - Environment variables template\n")
            f.write("- `deploy.py` - Deployment script\n")
            f.write("- `undeploy.py` - Undeployment script\n")
            f.write("\n")
            
            f.write("## Prerequisites\n\n")
            f.write("1. **Google Cloud Project** with Vertex AI API enabled\n")
            f.write("2. **Authentication** configured (Application Default Credentials or service account)\n")
            f.write("3. **Python 3.8+** installed\n")
            f.write("4. **Required packages**:\n")
            f.write("   ```bash\n")
            f.write("   pip install google-cloud-aiplatform[agent_engines]\n")
            f.write("   pip install -r requirements.txt\n")
            f.write("   ```\n")
            f.write("\n")
            
            f.write("## Environment Variables\n\n")
            if all_env_vars:
                f.write("This agent requires the following environment variables:\n\n")
                for key in sorted(all_env_vars.keys()):
                    f.write(f"- `{key}`\n")
                f.write("\n")
                f.write("The `.env` file has been created with actual values from the deployment.\n")
                f.write("This file IS committed to git for immediate usability.\n")
                f.write("\n")
                f.write("**For sensitive values (API keys, secrets):**\n")
                f.write("- Create a `.env.local` file (not committed to git)\n")
                f.write("- Values in `.env.local` will override `.env`\n")
                f.write("- Use `.env.local` for personal API keys or secrets\n")
            else:
                f.write("No environment variables are required for this agent.\n")
            f.write("\n")
            
            f.write("## Deployment\n\n")
            f.write("### Deploy to Vertex AI Agent Builder\n\n")
            f.write("The `.env` file has been pre-populated with `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION` from the deployment.\n")
            f.write("You can run the deployment script directly without setting environment variables manually.\n")
            f.write("\n")
            f.write("Run the deployment script:\n")
            f.write("   ```bash\n")
            f.write("   python deploy.py\n")
            f.write("   ```\n")
            f.write("\n")
            f.write("The script will:\n")
            f.write("- Load agent code from `agent.py`\n")
            f.write("- Install dependencies from `requirements.txt`\n")
            f.write("- Load environment variables from `.env`\n")
            f.write("- Deploy to Vertex AI Agent Builder\n")
            f.write("- Update `deployment.json` with resource information\n")
            f.write("\n")
            
            f.write("### Undeploy (Delete) from Vertex AI\n\n")
            f.write("To remove the agent from Vertex AI:\n")
            f.write("```bash\n")
            f.write("python undeploy.py\n")
            f.write("```\n")
            f.write("\n")
            f.write("⚠️ **Warning**: This permanently deletes the agent from Vertex AI.\n")
            f.write("\n")
            
            f.write("## Usage\n\n")
            f.write("Once deployed, you can interact with the agent via:\n")
            f.write("\n")
            f.write("1. **Vertex AI Console**: https://console.cloud.google.com/vertex-ai/agents\n")
            f.write("2. **API**: Use the agent resource name from `deployment.json`\n")
            f.write("3. **Python SDK**:\n")
            f.write("   ```python\n")
            f.write("   from vertexai import agent_engines\n")
            f.write("   # Use resource name from deployment.json\n")
            f.write("   ```\n")
            f.write("\n")
            
            f.write("## Development\n\n")
            f.write("### Local Testing\n\n")
            f.write("You can test the agent locally before deploying:\n")
            f.write("```python\n")
            f.write("from agent import Agent  # or your agent class name\n")
            f.write("\n")
            f.write("agent = Agent()\n")
            f.write("result = agent.execute(input_data)\n")
            f.write("```\n")
            f.write("\n")
            
            f.write("### Updating the Agent\n\n")
            f.write("1. Modify `agent.py`\n")
            f.write("2. Update `requirements.txt` if needed\n")
            f.write("3. Test locally\n")
            f.write("4. Commit changes to git\n")
            f.write("5. Run `python deploy.py` to redeploy\n")
            f.write("\n")
            
            f.write("## Troubleshooting\n\n")
            f.write("### Deployment Fails\n\n")
            f.write("- Check that `GOOGLE_CLOUD_PROJECT` is set\n")
            f.write("- Verify authentication: `gcloud auth application-default login`\n")
            f.write("- Ensure Vertex AI API is enabled in your project\n")
            f.write("- Check that all required environment variables are set\n")
            f.write("\n")
            f.write("### Agent Not Found\n\n")
            f.write("- Verify `agentResourceName` in `deployment.json`\n")
            f.write("- Check Vertex AI Console for the agent status\n")
            f.write("\n")
            
            f.write("## Support\n\n")
            f.write("For issues or questions, refer to:\n")
            f.write("- [Vertex AI Agent Builder Documentation](https://cloud.google.com/vertex-ai/docs/agent-builder)\n")
            f.write("- [Google Cloud Support](https://cloud.google.com/support)\n")

    def commit_agent_code(
        self,
        agent_id: str,
        agent_name: str,
        code: str,
        requirements: Optional[list] = None,
        description: Optional[str] = None,
        provider: Optional[str] = None,
        deployment_info: Optional[Dict[str, Any]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        agent_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Commit agent code to a newly created git repository.

        Args:
            agent_id: Unique identifier for the agent
            agent_name: Display name of the agent
            code: Python code string to commit
            requirements: Optional list of Python requirements
            description: Optional repository description
            provider: Git provider ('github' or 'gitlab'), defaults to GIT_PROVIDER env var

        Returns:
            Dictionary with repository information:
            {
                "success": bool,
                "repository_url": str,
                "repository_name": str,
                "provider": str,
                "commit_sha": str,
                "branch": str
            }
        """
        provider = (provider or self.default_provider).lower()

        if provider == "github":
            return self._commit_to_github(
                agent_id, agent_name, code, requirements, description,
                deployment_info, env_vars, agent_metadata
            )
        elif provider == "gitlab":
            return self._commit_to_gitlab(
                agent_id, agent_name, code, requirements, description,
                deployment_info, env_vars, agent_metadata
            )
        else:
            raise ValueError(f"Unsupported git provider: {provider}")

    def _commit_to_github(
        self,
        agent_id: str,
        agent_name: str,
        code: str,
        requirements: Optional[list],
        description: Optional[str],
        deployment_info: Optional[Dict[str, Any]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        agent_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create GitHub repository and push code."""
        if not self.github_token:
            raise ValueError(
                "GITHUB_TOKEN environment variable is required for GitHub operations"
            )

        try:
            from github import Github

            github = Github(self.github_token)
            user = github.get_user()

            # Create repository name
            repo_name = f"agent-{agent_id.lower().replace('_', '-')}"
            repo_description = (
                description
                or f"Generated agent: {agent_name} - Created via Agent Builder"
            )

            # Check if repo already exists
            try:
                existing_repo = user.get_repo(repo_name)
                logger.warning(f"Repository {repo_name} already exists, using existing repo")
                repo = existing_repo
            except Exception:
                # Create new repository (private by default for security)
                repo = user.create_repo(
                    repo_name,
                    description=repo_description,
                    private=True,
                    auto_init=False,
                )
                logger.info(f"Created GitHub repository: {repo_name}")

            # Clone, add files, and push
            repo_url = repo.clone_url.replace(
                "https://", f"https://{self.github_token}@"
            )
            repo_https_url = repo.html_url

            with tempfile.TemporaryDirectory() as tmpdir:
                # Clone repository
                self._run_git_command(
                    ["git", "clone", repo_url, tmpdir],
                    cwd=None,  # clone doesn't use -C flag, so cwd should be None
                    check=True
                )

                # Write all deployment files using helper method
                self._write_deployment_files(
                    tmpdir, agent_id, agent_name, code, requirements,
                    description, deployment_info, env_vars, agent_metadata
                )

                # Git operations
                self._run_git_command(["git", "-C", tmpdir, "config", "user.name", "Agent Builder"], tmpdir)
                self._run_git_command(
                    ["git", "-C", tmpdir, "config", "user.email", "agent-builder@system"],
                    tmpdir
                )

                self._run_git_command(["git", "-C", tmpdir, "add", "."], tmpdir)
                self._run_git_command(
                    ["git", "-C", tmpdir, "commit", "-m", f"Initial commit: {agent_name}"],
                    tmpdir
                )

                # Get commit SHA
                result = self._run_git_command(
                    ["git", "-C", tmpdir, "rev-parse", "HEAD"],
                    tmpdir
                )
                commit_sha = result.stdout.strip()

                # Detect default branch (main or master)
                branch_result = self._run_git_command(
                    ["git", "-C", tmpdir, "branch", "--show-current"],
                    tmpdir
                )
                default_branch = branch_result.stdout.strip() or "main"

                # Push to repository
                self._run_git_command(
                    ["git", "-C", tmpdir, "push", "origin", default_branch],
                    tmpdir
                )

                logger.info(
                    f"Successfully pushed code to GitHub repository: {repo_https_url}"
                )

                return {
                    "success": True,
                    "repository_url": repo_https_url,
                    "repository_name": repo_name,
                    "provider": "github",
                    "commit_sha": commit_sha,
                    "branch": default_branch,
                    "clone_url": repo.clone_url,
                }

        except subprocess.CalledProcessError as e:
            error_msg = f"Git operation failed: {e.stderr.decode() if e.stderr else str(e)}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)
        except Exception as e:
            logger.error(f"Failed to commit to GitHub: {e}", exc_info=True)
            raise RuntimeError(f"Failed to commit to GitHub: {str(e)}")

    def _commit_to_gitlab(
        self,
        agent_id: str,
        agent_name: str,
        code: str,
        requirements: Optional[list],
        description: Optional[str],
        deployment_info: Optional[Dict[str, Any]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        agent_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create GitLab repository and push code."""
        if not self.gitlab_token:
            raise ValueError(
                "GITLAB_TOKEN environment variable is required for GitLab operations"
            )

        try:
            import gitlab

            gl = gitlab.Gitlab(self.gitlab_url, private_token=self.gitlab_token)
            gl.auth()

            # Create repository name
            repo_name = f"agent-{agent_id.lower().replace('_', '-')}"
            repo_description = (
                description
                or f"Generated agent: {agent_name} - Created via Agent Builder"
            )

            # Get current user/group
            user = gl.user
            namespace_id = user.id

            # Check if repo already exists
            try:
                existing_repo = gl.projects.get(f"{user.username}/{repo_name}")
                logger.warning(f"Repository {repo_name} already exists, using existing repo")
                project = existing_repo
            except Exception:
                # Create new project (private by default for security)
                project = gl.projects.create(
                    {
                        "name": repo_name,
                        "description": repo_description,
                        "visibility": "private",
                        "namespace_id": namespace_id,
                    }
                )
                logger.info(f"Created GitLab repository: {repo_name}")

            # Clone, add files, and push
            repo_url = project.http_url_to_repo.replace(
                "https://", f"https://oauth2:{self.gitlab_token}@"
            )
            repo_https_url = project.web_url

            with tempfile.TemporaryDirectory() as tmpdir:
                # Clone repository
                self._run_git_command(
                    ["git", "clone", repo_url, tmpdir],
                    cwd=None,  # clone doesn't use -C flag, so cwd should be None
                    check=True
                )

                # Write all deployment files using helper method
                self._write_deployment_files(
                    tmpdir, agent_id, agent_name, code, requirements,
                    description, deployment_info, env_vars, agent_metadata
                )

                # Git operations
                self._run_git_command(["git", "-C", tmpdir, "config", "user.name", "Agent Builder"], tmpdir)
                self._run_git_command(
                    ["git", "-C", tmpdir, "config", "user.email", "agent-builder@system"],
                    tmpdir
                )

                self._run_git_command(["git", "-C", tmpdir, "add", "."], tmpdir)
                self._run_git_command(
                    ["git", "-C", tmpdir, "commit", "-m", f"Initial commit: {agent_name}"],
                    tmpdir
                )

                # Get commit SHA
                result = self._run_git_command(
                    ["git", "-C", tmpdir, "rev-parse", "HEAD"],
                    tmpdir
                )
                commit_sha = result.stdout.strip()

                # Detect default branch (main or master)
                branch_result = self._run_git_command(
                    ["git", "-C", tmpdir, "branch", "--show-current"],
                    tmpdir
                )
                default_branch = branch_result.stdout.strip() or "main"

                # Push to repository
                self._run_git_command(
                    ["git", "-C", tmpdir, "push", "origin", default_branch],
                    tmpdir
                )

                logger.info(
                    f"Successfully pushed code to GitLab repository: {repo_https_url}"
                )

                return {
                    "success": True,
                    "repository_url": repo_https_url,
                    "repository_name": repo_name,
                    "provider": "gitlab",
                    "commit_sha": commit_sha,
                    "branch": default_branch,
                    "clone_url": project.http_url_to_repo,
                }

        except subprocess.CalledProcessError as e:
            error_msg = f"Git operation failed: {e.stderr.decode() if e.stderr else str(e)}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)
        except Exception as e:
            logger.error(f"Failed to commit to GitLab: {e}", exc_info=True)
            raise RuntimeError(f"Failed to commit to GitLab: {str(e)}")

    def update_existing_repo(
        self,
        agent_id: str,
        agent_name: str,
        code: str,
        repository_url: str,
        requirements: Optional[list] = None,
        description: Optional[str] = None,
        provider: Optional[str] = None,
        deployment_info: Optional[Dict[str, Any]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        agent_metadata: Optional[Dict[str, Any]] = None,
        commit_message: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Update code in an existing git repository.

        Args:
            agent_id: Unique identifier for the agent
            agent_name: Display name of the agent
            code: Python code string to commit
            repository_url: URL of the existing repository
            requirements: Optional list of Python requirements
            description: Optional repository description
            provider: Git provider ('github' or 'gitlab')
            commit_message: Optional custom commit message

        Returns:
            Dictionary with commit information
        """
        provider = (provider or self.default_provider).lower()

        if provider == "github":
            return self._update_github_repo(
                agent_id, agent_name, code, repository_url, requirements,
                description, deployment_info, env_vars, agent_metadata, commit_message
            )
        elif provider == "gitlab":
            return self._update_gitlab_repo(
                agent_id, agent_name, code, repository_url, requirements,
                description, deployment_info, env_vars, agent_metadata, commit_message
            )
        else:
            raise ValueError(f"Unsupported git provider: {provider}")

    def _update_github_repo(
        self,
        agent_id: str,
        agent_name: str,
        code: str,
        repository_url: str,
        requirements: Optional[list],
        description: Optional[str],
        deployment_info: Optional[Dict[str, Any]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        agent_metadata: Optional[Dict[str, Any]] = None,
        commit_message: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update an existing GitHub repository with new code."""
        if not self.github_token:
            raise ValueError(
                "GITHUB_TOKEN environment variable is required for GitHub operations"
            )

        try:
            from github import Github

            github = Github(self.github_token)
            
            # Extract repo name from URL
            # URL format: https://github.com/username/repo-name
            repo_path = repository_url.replace("https://github.com/", "").rstrip("/")
            
            repo = github.get_repo(repo_path)
            logger.info(f"Found existing GitHub repository: {repo.full_name}")

            # Clone, update files, and push
            repo_url = repo.clone_url.replace(
                "https://", f"https://{self.github_token}@"
            )

            with tempfile.TemporaryDirectory() as tmpdir:
                # Clone repository
                self._run_git_command(
                    ["git", "clone", repo_url, tmpdir],
                    cwd=None,
                    check=True
                )

                # Write all deployment files using helper method
                self._write_deployment_files(
                    tmpdir, agent_id, agent_name, code, requirements,
                    description, deployment_info, env_vars, agent_metadata
                )

                # Git operations
                self._run_git_command(["git", "-C", tmpdir, "config", "user.name", "Agent Builder"], tmpdir)
                self._run_git_command(
                    ["git", "-C", tmpdir, "config", "user.email", "agent-builder@system"],
                    tmpdir
                )

                self._run_git_command(["git", "-C", tmpdir, "add", "."], tmpdir)
                
                # Check if there are changes to commit
                status_result = self._run_git_command(
                    ["git", "-C", tmpdir, "status", "--porcelain"],
                    tmpdir
                )
                
                if not status_result.stdout.strip():
                    logger.info("No changes to commit")
                    return {
                        "success": True,
                        "repository_url": repository_url,
                        "repository_name": repo.name,
                        "provider": "github",
                        "commit_sha": None,
                        "branch": repo.default_branch,
                        "message": "No changes to commit - code is already up to date",
                        "no_changes": True,
                    }

                # Commit with custom or default message
                msg = commit_message or f"Update agent code: {agent_name} - {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}"
                self._run_git_command(
                    ["git", "-C", tmpdir, "commit", "-m", msg],
                    tmpdir
                )

                # Get commit SHA
                result = self._run_git_command(
                    ["git", "-C", tmpdir, "rev-parse", "HEAD"],
                    tmpdir
                )
                commit_sha = result.stdout.strip()

                # Get current branch
                branch_result = self._run_git_command(
                    ["git", "-C", tmpdir, "branch", "--show-current"],
                    tmpdir
                )
                current_branch = branch_result.stdout.strip() or repo.default_branch

                # Push to repository
                self._run_git_command(
                    ["git", "-C", tmpdir, "push", "origin", current_branch],
                    tmpdir
                )

                logger.info(
                    f"Successfully pushed updated code to GitHub repository: {repository_url}"
                )

                return {
                    "success": True,
                    "repository_url": repository_url,
                    "repository_name": repo.name,
                    "provider": "github",
                    "commit_sha": commit_sha,
                    "branch": current_branch,
                    "clone_url": repo.clone_url,
                    "message": f"Code updated successfully",
                }

        except subprocess.CalledProcessError as e:
            error_msg = f"Git operation failed: {e.stderr if hasattr(e, 'stderr') and e.stderr else str(e)}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)
        except Exception as e:
            logger.error(f"Failed to update GitHub repository: {e}", exc_info=True)
            raise RuntimeError(f"Failed to update GitHub repository: {str(e)}")

    def _update_gitlab_repo(
        self,
        agent_id: str,
        agent_name: str,
        code: str,
        repository_url: str,
        requirements: Optional[list],
        description: Optional[str],
        deployment_info: Optional[Dict[str, Any]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        agent_metadata: Optional[Dict[str, Any]] = None,
        commit_message: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update an existing GitLab repository with new code."""
        if not self.gitlab_token:
            raise ValueError(
                "GITLAB_TOKEN environment variable is required for GitLab operations"
            )

        try:
            import gitlab

            gl = gitlab.Gitlab(self.gitlab_url, private_token=self.gitlab_token)
            gl.auth()

            # Extract project path from URL
            # URL format: https://gitlab.com/username/repo-name
            project_path = repository_url.replace(f"{self.gitlab_url}/", "").rstrip("/")
            
            project = gl.projects.get(project_path)
            logger.info(f"Found existing GitLab repository: {project.path_with_namespace}")

            # Clone, update files, and push
            repo_url = project.http_url_to_repo.replace(
                "https://", f"https://oauth2:{self.gitlab_token}@"
            )

            with tempfile.TemporaryDirectory() as tmpdir:
                # Clone repository
                self._run_git_command(
                    ["git", "clone", repo_url, tmpdir],
                    cwd=None,
                    check=True
                )

                # Write all deployment files using helper method
                self._write_deployment_files(
                    tmpdir, agent_id, agent_name, code, requirements,
                    description, deployment_info, env_vars, agent_metadata
                )

                # Git operations
                self._run_git_command(["git", "-C", tmpdir, "config", "user.name", "Agent Builder"], tmpdir)
                self._run_git_command(
                    ["git", "-C", tmpdir, "config", "user.email", "agent-builder@system"],
                    tmpdir
                )

                self._run_git_command(["git", "-C", tmpdir, "add", "."], tmpdir)
                
                # Check if there are changes to commit
                status_result = self._run_git_command(
                    ["git", "-C", tmpdir, "status", "--porcelain"],
                    tmpdir
                )
                
                if not status_result.stdout.strip():
                    logger.info("No changes to commit")
                    return {
                        "success": True,
                        "repository_url": repository_url,
                        "repository_name": project.name,
                        "provider": "gitlab",
                        "commit_sha": None,
                        "branch": project.default_branch,
                        "message": "No changes to commit - code is already up to date",
                        "no_changes": True,
                    }

                # Commit with custom or default message
                msg = commit_message or f"Update agent code: {agent_name} - {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}"
                self._run_git_command(
                    ["git", "-C", tmpdir, "commit", "-m", msg],
                    tmpdir
                )

                # Get commit SHA
                result = self._run_git_command(
                    ["git", "-C", tmpdir, "rev-parse", "HEAD"],
                    tmpdir
                )
                commit_sha = result.stdout.strip()

                # Get current branch
                branch_result = self._run_git_command(
                    ["git", "-C", tmpdir, "branch", "--show-current"],
                    tmpdir
                )
                current_branch = branch_result.stdout.strip() or project.default_branch

                # Push to repository
                self._run_git_command(
                    ["git", "-C", tmpdir, "push", "origin", current_branch],
                    tmpdir
                )

                logger.info(
                    f"Successfully pushed updated code to GitLab repository: {repository_url}"
                )

                return {
                    "success": True,
                    "repository_url": repository_url,
                    "repository_name": project.name,
                    "provider": "gitlab",
                    "commit_sha": commit_sha,
                    "branch": current_branch,
                    "clone_url": project.http_url_to_repo,
                    "message": f"Code updated successfully",
                }

        except subprocess.CalledProcessError as e:
            error_msg = f"Git operation failed: {e.stderr if hasattr(e, 'stderr') and e.stderr else str(e)}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)
        except Exception as e:
            logger.error(f"Failed to update GitLab repository: {e}", exc_info=True)
            raise RuntimeError(f"Failed to update GitLab repository: {str(e)}")

    def rollback_to_commit(
        self,
        repository_url: str,
        commit_sha: str,
        provider: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Rollback repository to a specific commit.

        Args:
            repository_url: URL of the repository
            commit_sha: SHA of the commit to rollback to
            provider: Git provider ('github' or 'gitlab')

        Returns:
            Dictionary with rollback information
        """
        provider = (provider or self.default_provider).lower()

        if provider == "github":
            return self._rollback_github_repo(repository_url, commit_sha)
        elif provider == "gitlab":
            return self._rollback_gitlab_repo(repository_url, commit_sha)
        else:
            raise ValueError(f"Unsupported git provider: {provider}")

    def _rollback_github_repo(
        self,
        repository_url: str,
        commit_sha: str,
    ) -> Dict[str, Any]:
        """Rollback a GitHub repository to a specific commit."""
        if not self.github_token:
            raise ValueError(
                "GITHUB_TOKEN environment variable is required for GitHub operations"
            )

        try:
            from github import Github

            github = Github(self.github_token)
            
            # Extract repo path from URL
            repo_path = repository_url.replace("https://github.com/", "").rstrip("/")
            repo = github.get_repo(repo_path)

            # Clone, reset, and force push
            repo_url_auth = repo.clone_url.replace(
                "https://", f"https://{self.github_token}@"
            )

            with tempfile.TemporaryDirectory() as tmpdir:
                # Clone repository
                self._run_git_command(
                    ["git", "clone", repo_url_auth, tmpdir],
                    cwd=None,
                    check=True
                )

                # Git config
                self._run_git_command(["git", "-C", tmpdir, "config", "user.name", "Agent Builder"], tmpdir)
                self._run_git_command(
                    ["git", "-C", tmpdir, "config", "user.email", "agent-builder@system"],
                    tmpdir
                )

                # Create a revert commit instead of force push (safer)
                self._run_git_command(
                    ["git", "-C", tmpdir, "revert", "--no-commit", f"{commit_sha}..HEAD"],
                    tmpdir,
                    check=False  # May fail if no commits to revert
                )
                
                # Check if there are changes
                status_result = self._run_git_command(
                    ["git", "-C", tmpdir, "status", "--porcelain"],
                    tmpdir
                )
                
                if status_result.stdout.strip():
                    # Commit the revert
                    self._run_git_command(
                        ["git", "-C", tmpdir, "commit", "-m", f"Rollback to commit {commit_sha[:7]}"],
                        tmpdir
                    )
                    
                    # Get new commit SHA
                    result = self._run_git_command(
                        ["git", "-C", tmpdir, "rev-parse", "HEAD"],
                        tmpdir
                    )
                    new_commit_sha = result.stdout.strip()

                    # Push
                    branch_result = self._run_git_command(
                        ["git", "-C", tmpdir, "branch", "--show-current"],
                        tmpdir
                    )
                    current_branch = branch_result.stdout.strip() or repo.default_branch

                    self._run_git_command(
                        ["git", "-C", tmpdir, "push", "origin", current_branch],
                        tmpdir
                    )

                    logger.info(f"Successfully rolled back GitHub repository to commit {commit_sha[:7]}")

                    return {
                        "success": True,
                        "repository_url": repository_url,
                        "provider": "github",
                        "rolled_back_to": commit_sha,
                        "new_commit_sha": new_commit_sha,
                        "branch": current_branch,
                        "message": f"Successfully rolled back to commit {commit_sha[:7]}",
                    }
                else:
                    return {
                        "success": True,
                        "repository_url": repository_url,
                        "provider": "github",
                        "rolled_back_to": commit_sha,
                        "message": "No changes needed - already at the specified commit",
                        "no_changes": True,
                    }

        except Exception as e:
            logger.error(f"Failed to rollback GitHub repository: {e}", exc_info=True)
            raise RuntimeError(f"Failed to rollback GitHub repository: {str(e)}")

    def _rollback_gitlab_repo(
        self,
        repository_url: str,
        commit_sha: str,
    ) -> Dict[str, Any]:
        """Rollback a GitLab repository to a specific commit."""
        if not self.gitlab_token:
            raise ValueError(
                "GITLAB_TOKEN environment variable is required for GitLab operations"
            )

        try:
            import gitlab

            gl = gitlab.Gitlab(self.gitlab_url, private_token=self.gitlab_token)
            gl.auth()

            # Extract project path from URL
            project_path = repository_url.replace(f"{self.gitlab_url}/", "").rstrip("/")
            project = gl.projects.get(project_path)

            # Clone, reset, and push
            repo_url_auth = project.http_url_to_repo.replace(
                "https://", f"https://oauth2:{self.gitlab_token}@"
            )

            with tempfile.TemporaryDirectory() as tmpdir:
                # Clone repository
                self._run_git_command(
                    ["git", "clone", repo_url_auth, tmpdir],
                    cwd=None,
                    check=True
                )

                # Git config
                self._run_git_command(["git", "-C", tmpdir, "config", "user.name", "Agent Builder"], tmpdir)
                self._run_git_command(
                    ["git", "-C", tmpdir, "config", "user.email", "agent-builder@system"],
                    tmpdir
                )

                # Create a revert commit instead of force push (safer)
                self._run_git_command(
                    ["git", "-C", tmpdir, "revert", "--no-commit", f"{commit_sha}..HEAD"],
                    tmpdir,
                    check=False
                )
                
                # Check if there are changes
                status_result = self._run_git_command(
                    ["git", "-C", tmpdir, "status", "--porcelain"],
                    tmpdir
                )
                
                if status_result.stdout.strip():
                    # Commit the revert
                    self._run_git_command(
                        ["git", "-C", tmpdir, "commit", "-m", f"Rollback to commit {commit_sha[:7]}"],
                        tmpdir
                    )
                    
                    # Get new commit SHA
                    result = self._run_git_command(
                        ["git", "-C", tmpdir, "rev-parse", "HEAD"],
                        tmpdir
                    )
                    new_commit_sha = result.stdout.strip()

                    # Push
                    branch_result = self._run_git_command(
                        ["git", "-C", tmpdir, "branch", "--show-current"],
                        tmpdir
                    )
                    current_branch = branch_result.stdout.strip() or project.default_branch

                    self._run_git_command(
                        ["git", "-C", tmpdir, "push", "origin", current_branch],
                        tmpdir
                    )

                    logger.info(f"Successfully rolled back GitLab repository to commit {commit_sha[:7]}")

                    return {
                        "success": True,
                        "repository_url": repository_url,
                        "provider": "gitlab",
                        "rolled_back_to": commit_sha,
                        "new_commit_sha": new_commit_sha,
                        "branch": current_branch,
                        "message": f"Successfully rolled back to commit {commit_sha[:7]}",
                    }
                else:
                    return {
                        "success": True,
                        "repository_url": repository_url,
                        "provider": "gitlab",
                        "rolled_back_to": commit_sha,
                        "message": "No changes needed - already at the specified commit",
                        "no_changes": True,
                    }

        except Exception as e:
            logger.error(f"Failed to rollback GitLab repository: {e}", exc_info=True)
            raise RuntimeError(f"Failed to rollback GitLab repository: {str(e)}")

    def get_commit_history(
        self,
        repository_url: str,
        provider: Optional[str] = None,
        limit: int = 10,
    ) -> Dict[str, Any]:
        """
        Get commit history for a repository.

        Args:
            repository_url: URL of the repository
            provider: Git provider ('github' or 'gitlab')
            limit: Maximum number of commits to return

        Returns:
            Dictionary with commit history
        """
        provider = (provider or self.default_provider).lower()

        if provider == "github":
            return self._get_github_commit_history(repository_url, limit)
        elif provider == "gitlab":
            return self._get_gitlab_commit_history(repository_url, limit)
        else:
            raise ValueError(f"Unsupported git provider: {provider}")

    def _get_github_commit_history(
        self,
        repository_url: str,
        limit: int = 10,
    ) -> Dict[str, Any]:
        """Get commit history from a GitHub repository."""
        if not self.github_token:
            raise ValueError(
                "GITHUB_TOKEN environment variable is required for GitHub operations"
            )

        try:
            from github import Github

            github = Github(self.github_token)
            repo_path = repository_url.replace("https://github.com/", "").rstrip("/")
            repo = github.get_repo(repo_path)

            commits = []
            for commit in repo.get_commits()[:limit]:
                commits.append({
                    "sha": commit.sha,
                    "short_sha": commit.sha[:7],
                    "message": commit.commit.message,
                    "author": commit.commit.author.name if commit.commit.author else "Unknown",
                    "date": commit.commit.author.date.isoformat() if commit.commit.author else None,
                    "url": commit.html_url,
                })

            return {
                "success": True,
                "repository_url": repository_url,
                "provider": "github",
                "commits": commits,
                "total_count": len(commits),
            }

        except Exception as e:
            logger.error(f"Failed to get GitHub commit history: {e}", exc_info=True)
            raise RuntimeError(f"Failed to get GitHub commit history: {str(e)}")

    def _get_gitlab_commit_history(
        self,
        repository_url: str,
        limit: int = 10,
    ) -> Dict[str, Any]:
        """Get commit history from a GitLab repository."""
        if not self.gitlab_token:
            raise ValueError(
                "GITLAB_TOKEN environment variable is required for GitLab operations"
            )

        try:
            import gitlab

            gl = gitlab.Gitlab(self.gitlab_url, private_token=self.gitlab_token)
            gl.auth()

            project_path = repository_url.replace(f"{self.gitlab_url}/", "").rstrip("/")
            project = gl.projects.get(project_path)

            commits = []
            for commit in project.commits.list(per_page=limit):
                commits.append({
                    "sha": commit.id,
                    "short_sha": commit.short_id,
                    "message": commit.message,
                    "author": commit.author_name,
                    "date": commit.created_at,
                    "url": commit.web_url,
                })

            return {
                "success": True,
                "repository_url": repository_url,
                "provider": "gitlab",
                "commits": commits,
                "total_count": len(commits),
            }

        except Exception as e:
            logger.error(f"Failed to get GitLab commit history: {e}", exc_info=True)
            raise RuntimeError(f"Failed to get GitLab commit history: {str(e)}")


# Global instance
git_service = GitService()

