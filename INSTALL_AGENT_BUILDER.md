# Installing Vertex AI Agent Builder Support

## Why `agent_engines` is not available

The `agent_engines` module is an optional component of the `google-cloud-aiplatform` package. It requires:
1. Installing the package with the `[agent_engines]` extra
2. Version 1.112.0 or higher (due to API changes)

## Installation Steps

### Option 1: Update requirements.txt (Recommended)

The `requirements.txt` has been updated to include:
```
google-cloud-aiplatform[agent_engines]>=1.112.0
```

Then install:
```bash
pip install -r requirements.txt
```

### Option 2: Install directly

```bash
pip install 'google-cloud-aiplatform[agent_engines]>=1.112.0'
```

### Option 3: Install with all optional dependencies

```bash
pip install 'google-cloud-aiplatform[agent_engines,adk,langchain,ag2,llama_index]>=1.112.0'
```

## Verify Installation

After installation, verify that `agent_engines` is available:

```python
try:
    from vertexai import agent_engines
    print("✓ agent_engines is available")
except ImportError:
    try:
        from vertexai.preview import agent_engines
        print("✓ agent_engines (preview) is available")
    except ImportError:
        print("✗ agent_engines is not available")
```

## API Changes in v1.112.0+

The API changed from:
```python
# Old API (pre-1.112.0)
from vertexai.preview import agent_engines
agent_engines.create(...)
```

To:
```python
# New API (1.112.0+)
import vertexai
from vertexai import agent_engines
client = vertexai.Client(project="...", location="...")
client.agent_engines.create(...)
```

The code has been updated to handle both API patterns automatically.

## Fallback Behavior

If `agent_engines` is not available, the system will:
1. Package the agent code
2. Store it in the database
3. Return deployment instructions
4. Allow manual deployment via Vertex AI Console

This ensures the system works even without `agent_engines` installed.

## Troubleshooting

### Issue: "agent_engines not available" after installation

1. Check the installed version:
   ```bash
   pip show google-cloud-aiplatform
   ```
   Should show version >= 1.112.0

2. Reinstall with the extra:
   ```bash
   pip uninstall google-cloud-aiplatform
   pip install 'google-cloud-aiplatform[agent_engines]>=1.112.0'
   ```

3. Restart your Python environment/server

### Issue: Import errors

Make sure you're using the correct import:
```python
# Try these in order:
from vertexai import agent_engines  # New API
from vertexai.preview import agent_engines  # Preview API
from google.cloud.aiplatform import agent_engines  # Old API
```

## Additional Resources

- [Vertex AI Agent Builder Documentation](https://cloud.google.com/vertex-ai/generative-ai/docs/agent-engine/deploy)
- [Agent Engine Migration Guide](https://cloud.google.com/agent-builder/deprecations/agent-engine-migration)
- [Python SDK Reference](https://cloud.google.com/python/docs/reference/aiplatform/latest)

