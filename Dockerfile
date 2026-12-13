FROM node:24-alpine AS ui
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci --no-audit
COPY web/ .
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m hub
COPY service/ service/
COPY --from=ui /ui/dist/ web/dist/
USER hub
EXPOSE 8000
CMD ["uvicorn","service.main:app","--host","0.0.0.0","--port","8000"]
