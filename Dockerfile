FROM python:3.10-slim
WORKDIR /app

# Set NO_PROXY to bypass proxying for internal GCP metadata calls
ENV NO_PROXY=metadata.google.internal,169.254.169.254

# Install git (required for git operations in git_service)
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ./app ./app
COPY ./api ./api
EXPOSE 8080
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8080}"] 