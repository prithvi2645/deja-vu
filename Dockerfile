# Deja Vu in one container: builds the interface, then serves it and the engine together.
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY dejavu/requirements.txt dejavu/requirements.txt
RUN pip install --no-cache-dir -r dejavu/requirements.txt
COPY dejavu/ dejavu/
COPY load_seeds.py seeds.json dejavu_cli.py ./
COPY --from=web /web/dist web/dist
ENV DEJAVU_DB=/data/dejavu.db
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "dejavu.main:app", "--host", "0.0.0.0", "--port", "8000"]
