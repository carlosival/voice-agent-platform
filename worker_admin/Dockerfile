FROM python:3.11-slim

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Python deps
COPY worker_admin/requirements.txt .


RUN pip install --user --no-cache-dir torch torchaudio \
    --index-url https://download.pytorch.org/whl/cpu

# Upgrading pip first handles large wheel extractions much more efficiently
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy the shared folder and the API gateway application
COPY src/clients/ ./src/clients/
COPY src/services/agent ./src/services/agent
COPY src/services/user ./src/services/user
COPY src/services/public_key ./src/services/public_key
COPY src/services/tool ./src/services/tool
COPY src/services/agent_identity ./src/services/agent_identity
COPY src/services/agent_config/ ./src/services/agent_config/
COPY src/persistence/ ./src/persistence/ 
COPY src/utils/ ./src/utils/ 
COPY src/cli/ ./src/cli/


# Worker Files
COPY worker_admin/admin_runner.py .


# Debug port
EXPOSE 5678

# Updated to match the new workdir path
#ENV PYTHONPATH="/app"
#CMD ["python", "worker.py"]

ENV PYTHONPATH="/app"
ENV PYTHONUNBUFFERED=1

ENTRYPOINT ["python", "/app/admin_runner.py"]