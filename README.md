# CV Scout — Backend API

REST API for **CV Scout**, an AI-powered career platform that helps job seekers build resumes, generate cover letters, parse CVs, discover jobs, and automate job applications.

Built with **FastAPI** and **Clean Architecture**, the backend orchestrates generative AI providers, document processing, browser automation, and persistent storage behind a modular set of REST endpoints.

---

## Table of Contents

- [Overview](#overview)
- [AI Features](#ai-features)
- [Tech Stack](#tech-stack)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Environment Variables](#environment-variables)
- [API Modules](#api-modules)
- [Docker](#docker)
- [Development](#development)

---

## Overview

The backend exposes a versioned REST API consumed by the CV Scout mobile app. It handles:

- User authentication (JWT + Firebase social login)
- Resume upload, storage, and management
- AI-powered CV generation, parsing, and cover letter writing
- LinkedIn job search via headless browser scraping
- Intelligent job application autofill
- CV analysis via an external fine-tuned model server
- Dynamic HTML/PDF document rendering

All AI text-generation tasks are routed through a dedicated `AiService` layer with prompt templates and structured JSON output normalization.

---

## AI Features

### Google Gemini (`gemini-2.5-flash-lite`)

Gemini powers the core content-generation and understanding pipeline:

| Feature | Endpoint | Description |
|---------|----------|-------------|
| **Resume Generation** | `POST /api/aiBased/generate-cv` | Generates ATS-optimized CV content from structured candidate data, rendered into HTML via Jinja2 templates. |
| **Cover Letter Generation** | `POST /api/aiBased/generate-cover-letter` | Produces a personalized cover letter by comparing the user's CV with a target job description. |
| **CV Parsing** | `POST /api/aiBased/import-parse-cv` | Extracts structured JSON (experience, education, skills, etc.) from raw CV text. |
| **Job Search Query Extraction** | *(on upload)* | Derives LinkedIn search keywords and location from resume text when a CV is uploaded. |

Prompt templates live under `Infrastructure/Ai/Prompts/`.

### Anthropic Claude (`claude-haiku-4-5-20251001`)

Claude handles the complex reasoning required for job application autofill:

| Feature | Endpoint | Description |
|---------|----------|-------------|
| **Application Autofill** | `POST /api/autofill` | Analyzes job application form HTML and field inventory (via Playwright), maps fields to the user's resume data, and returns structured fill actions executed by the browser automation layer. |
| **Autofill Preview** | `POST /api/autofill/preview` | Returns a preview of which form fields can be filled before submission. |

---

## Tech Stack

| Category | Technologies |
|----------|-------------|
| **Framework** | FastAPI, Uvicorn (ASGI), Pydantic v2 |
| **Database** | PostgreSQL, SQLAlchemy (async), asyncpg, Alembic |
| **Generative AI** | Google Gemini (`google-genai`), Anthropic Claude (`anthropic`) |
| **CV Analysis** | External Llama model server (HTTP client) |
| **Document Processing** | pdfplumber, python-docx, Jinja2, WeasyPrint |
| **Browser Automation** | Playwright (Chromium) |
| **Web Scraping** | Playwright, BeautifulSoup4 |
| **Authentication** | JWT (`python-jose`), bcrypt, Firebase Admin SDK |
| **HTTP Client** | httpx |
| **Containerization** | Docker |

---

## Architecture

The codebase follows **Clean Architecture** with clear separation of concerns:

```
┌─────────────────────────────────────────────────────────┐
│  api/          Routes, request/response schemas (Pydantic)
├─────────────────────────────────────────────────────────┤
│  Application/  Use cases & services (business logic)
├─────────────────────────────────────────────────────────┤
│  Entites/      Domain entities
├─────────────────────────────────────────────────────────┤
│  Infrastructure/  Repositories, DB models, AI clients
├─────────────────────────────────────────────────────────┤
│  Core/         Config, security, dependencies, lifespan
└─────────────────────────────────────────────────────────┘
```

**Key design decisions:**

- **Async throughout** — SQLAlchemy async sessions, non-blocking AI calls via `asyncio.to_thread`
- **Dependency injection** — FastAPI `Depends()` wired in `Core/dependencies.py`
- **Dual AI clients** — Gemini for content tasks, Anthropic for autofill reasoning
- **Shared output normalization** — `Utils/enhance_ai_output.py` parses and validates LLM JSON responses
- **Playwright lifecycle** — Browser instance managed in FastAPI lifespan hook

---

## Project Structure

```
backend/
├── api/
│   ├── routes/          # REST endpoint handlers
│   └── schemas/         # Pydantic request/response models
├── Application/
│   ├── Services/        # Business logic (AiService, AutoFillService, …)
│   ├── Usecases/        # Orchestration layer
│   ├── DTOs/            # Data transfer objects
│   └── Exceptions/      # Domain-specific errors
├── Core/
│   ├── config.py        # Settings (env-based)
│   ├── dependencies.py  # DI wiring
│   ├── security.py      # JWT & password hashing
│   └── lifespan.py      # Playwright & DB startup
├── Entites/             # Domain entities
├── Infrastructure/
│   ├── Ai/              # Gemini, Anthropic, Llama clients + prompts
│   ├── Database/        # SQLAlchemy models & session
│   └── Repositories/    # Data access layer
├── Templates/           # Jinja2 HTML templates (CV, cover letter)
├── Utils/               # PDF conversion, form parsing, AI output helpers
├── alembic/             # Database migrations
├── main.py              # Application entry point
├── requirements.txt
└── Dockerfile
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- PostgreSQL 16
- [Playwright](https://playwright.dev/) Chromium browser
- API keys for Google Gemini and Anthropic

### Local Setup

```bash
# Clone and enter the backend directory
cd backend

# Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install Playwright browser
playwright install chromium

# Configure environment (see Environment Variables below)
cp .env.example .env            # create and fill in your values

# Run database migrations
alembic upgrade head

# Start the server
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

The API will be available at `http://localhost:8000`.

Interactive docs: `http://localhost:8000/docs`

---

## Environment Variables

Create a `.env` file in the backend root:

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | Yes | PostgreSQL connection string, e.g. `postgresql://postgres:postgres@localhost:5432/CvPlatform` |
| `JWT_SECRET_KEY` | Yes | Secret key for signing JWT tokens |
| `GEMINI_API_KEY` | Yes | Google Gemini API key |
| `ANTHROPIC_API_KEY` | Yes | Anthropic API key (used for autofill) |
| `FIREBASE_SERVICE_ACCOUNT_PATH` | Yes | Path to Firebase service account JSON |
| `MODEL_SERVER_URL` | No | URL of the CV analysis model server (default: `http://localhost:8080`) |
| `SMTP_HOST` | No | SMTP server for password-reset emails (default: `smtp.gmail.com`) |
| `SMTP_PORT` | No | SMTP port (default: `587`) |
| `SMTP_USER` | No | SMTP username |
| `SMTP_PASSWORD` | No | SMTP password |
| `FRONTEND_URL` | No | Frontend URL for email links (default: `http://localhost:3000`) |

> **Note:** Never commit `.env` or `firebase-service-account.json` to version control.

---

## API Modules

All routes are prefixed with `/api`.

### Authentication — `/api/auth`

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/register` | Register with email and password |
| `POST` | `/login` | Login and receive JWT |
| `POST` | `/firebase` | Sign in via Firebase (Google / Apple) |
| `POST` | `/forgot-password` | Send password-reset OTP |
| `POST` | `/verify-otp` | Verify OTP and get reset token |
| `POST` | `/reset-password` | Reset password with token |
| `GET` | `/me` | Get current user profile |
| `PATCH` | `/me` | Update profile |

### Resumes — `/api`

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/upload-cv` | Upload a PDF/DOCX resume |
| `GET` | `/resumes` | List user's resumes |
| `GET` | `/resumes/{id}` | Get resume by ID |
| `POST` | `/resumes` | Create a resume record |
| `DELETE` | `/resumes/{id}` | Delete a resume |
| `PATCH` | `/resumes/{id}/file-name` | Rename a resume |
| `GET` | `/resumes/{id}/download` | Download resume file |
| `POST` | `/confirm-cv-generation` | Save generated CV as PDF |

### AI — `/api/aiBased`

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/generate-cv` | Generate ATS resume (Gemini) |
| `POST` | `/generate-cover-letter` | Generate cover letter (Gemini) |
| `POST` | `/import-parse-cv` | Parse uploaded CV file (Gemini) |
| `POST` | `/parse-selected-cv/{cvId}` | Parse stored CV (Gemini) |
| `POST` | `/analyze-cv` | Analyze CV data (Llama model server) |
| `POST` | `/analyze-cv/{cvId}` | Analyze stored CV (Llama model server) |
| `POST` | `/confirm-cl-generation` | Export cover letter as PDF |

### Autofill — `/api`

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/autofill/preview` | Preview fillable fields (Anthropic) |
| `POST` | `/autofill` | Execute application autofill (Anthropic + Playwright) |

### Other Modules

| Module | Prefix | Description |
|--------|--------|-------------|
| Templates | `/api/templates` | List and retrieve CV/cover letter templates |
| Job Search | `/api/scraping` | LinkedIn job search via Playwright |
| Analysis History | `/api/analysis` | CRUD for saved CV analysis records |
| Applications | `/api/applications` | Application submission history |

---

## Docker

Run the backend with PostgreSQL using Docker Compose from the **repository root**:

```bash
docker compose up --build
```

This starts:

- **PostgreSQL** on port `5432`
- **Backend** on port `8000`

The backend container includes WeasyPrint system libraries and Playwright Chromium. Mount your `.env` and `firebase-service-account.json` as configured in the root `docker-compose.yml`.

> The CV analysis model server runs separately (not containerized on all platforms). Point `MODEL_SERVER_URL` to your running instance.

---

## Development

### Database Migrations

```bash
# Create a new migration after model changes
alembic revision --autogenerate -m "describe your change"

# Apply migrations
alembic upgrade head
```

### Code Conventions

- **Routes** handle HTTP concerns only; business logic lives in Services and Use Cases.
- **AI prompts** are stored as constants in `Infrastructure/Ai/Prompts/`.
- **Pydantic schemas** in `api/schemas/` define all request/response contracts.
- **Repositories** abstract database access; Services never query the DB directly.

### Adding a New AI Feature

1. Write a prompt template in `Infrastructure/Ai/Prompts/`.
2. Add a method to `Application/Services/AiService.py`.
3. Create a use case if orchestration is needed.
4. Expose via a route in `api/routes/`.
5. Register dependencies in `Core/dependencies.py`.

---

## License

This project was developed as a graduation project. All rights reserved unless otherwise specified by the project authors.
