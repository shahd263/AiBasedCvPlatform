# -----------------------------------------------------------------------
# Backend — FastAPI + WeasyPrint + Playwright (Chromium)
# Targets Python 3.11 on Debian slim (arm64 + amd64).
# -----------------------------------------------------------------------
FROM python:3.11-slim-bookworm

# ---- System deps -------------------------------------------------------
# WeasyPrint needs Pango / Cairo / fontconfig.
# Playwright needs its own set of Chromium runtime libs.
RUN apt-get update && apt-get install -y --no-install-recommends \
        # WeasyPrint
        libpango-1.0-0 \
        libpangocairo-1.0-0 \
        libpangoft2-1.0-0 \
        libharfbuzz0b \
        libfontconfig1 \
        libglib2.0-0 \
        libcairo2 \
        libgdk-pixbuf2.0-0 \
        # Playwright / Chromium
        libnss3 \
        libnspr4 \
        libatk1.0-0 \
        libatk-bridge2.0-0 \
        libcups2 \
        libdrm2 \
        libdbus-1-3 \
        libxkbcommon0 \
        libxcomposite1 \
        libxdamage1 \
        libxfixes3 \
        libxrandr2 \
        libgbm1 \
        libasound2 \
        libatspi2.0-0 \
        libx11-6 \
        libxcb1 \
        libxext6 \
        # General utils
        curl \
        git \
    && rm -rf /var/lib/apt/lists/*

# ---- Python deps -------------------------------------------------------
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

# Install Playwright's bundled Chromium (uses the version pinned by playwright)
RUN playwright install chromium --with-deps

# ---- App source --------------------------------------------------------
COPY . .

# Uploads dir (will be mounted as a volume in compose)
RUN mkdir -p /app/uploads

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "info", "--reload"]
