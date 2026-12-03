# syntax=docker/dockerfile:1
# Pilou · agent d'analyse financière : serveur web + agent + modèles de rapport
# (interface React dans le dossier Stark/)

# Même image Python pour la construction et l'exécution (l'environnement est copié de l'une à l'autre)
ARG PYTHON_IMAGE=public.ecr.aws/docker/library/python:3.12.8-slim-bookworm

# ---------- 1. Interface React compilée (dossier Stark/) ----------
FROM public.ecr.aws/docker/library/node:22.12-alpine AS frontend
WORKDIR /front
COPY Stark/package.json Stark/package-lock.json ./
RUN npm ci
COPY Stark/ ./
RUN npm run build

# ---------- 2. Environnement Python (outils de compilation uniquement ici) ----------
FROM ${PYTHON_IMAGE} AS python-deps

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# requirements.lock est facultatif : utilisé s'il existe (versions exactes de toutes les dépendances)
COPY requirements.txt requirements.lock* ./
RUN pip install --no-cache-dir pip==24.3.1 \
    && if [ -f requirements.lock ]; then \
         pip install --no-cache-dir -r requirements.txt -c requirements.lock; \
       else \
         pip install --no-cache-dir -r requirements.txt; \
       fi

# ---------- 3. Image finale, légère ----------
FROM ${PYTHON_IMAGE}

# OCR des PDF scannés, police légère des rapports, DejaVu pour ▲ ▼ ●
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ocrmypdf tesseract-ocr-fra tesseract-ocr-eng tesseract-ocr-deu \
        fonts-lato fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Environnement virtuel déjà rempli, activé en permanence par le PATH
COPY --from=python-deps /opt/venv /opt/venv
ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Utilisateur non root avec ton UID : les fichiers créés dans le dossier monté t'appartiennent
ARG UTILISATEUR_UID=1000
RUN useradd --create-home --uid ${UTILISATEUR_UID} pilou

# Interface hors de /app, pour qu'elle ne soit pas masquée par le montage ./:/app
COPY --from=frontend /front/dist /opt/frontend

WORKDIR /app
RUN chown pilou:pilou /app
COPY --chown=pilou:pilou . .

ENV DOSSIER_FRONTEND=/opt/frontend \
    MPLCONFIGDIR=/home/pilou/.cache/matplotlib

USER pilou
# Cache des polices de matplotlib construit une fois pour toutes
RUN python -c "import matplotlib.pyplot"

EXPOSE 8000
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]