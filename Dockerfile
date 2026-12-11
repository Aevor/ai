FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 \
    PORT=11434

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy service source code
COPY models/ models/
COPY prompts/ prompts/
COPY services/ services/

# Expose default service port (matches Aevor Platform default AI_SERVICE_URL: http://localhost:11434)
EXPOSE 11434

# Probe the actual configured port without contacting Gemini.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD ["python", "-c", "import os, urllib.request; port=os.getenv('AI_SERVICE_PORT', os.getenv('PORT', '11434')); urllib.request.urlopen('http://127.0.0.1:'+port+'/v1/health', timeout=3).close()"]

# Run the FastAPI server
CMD ["python", "-m", "services.main"]
