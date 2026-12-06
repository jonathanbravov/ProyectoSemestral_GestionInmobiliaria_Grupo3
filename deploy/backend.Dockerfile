FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY frontend/ /app/frontend/
COPY db/ /app/db/
COPY deploy/backend-entrypoint.sh /usr/local/bin/swgi-entrypoint
RUN chmod +x /usr/local/bin/swgi-entrypoint && mkdir -p /data/documentos
EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/swgi-entrypoint"]
