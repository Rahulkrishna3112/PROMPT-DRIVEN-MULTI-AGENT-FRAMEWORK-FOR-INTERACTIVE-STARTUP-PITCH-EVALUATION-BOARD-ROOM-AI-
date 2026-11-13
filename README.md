
# BoardRoom AI

An AI-powered multi-agent platform for interactive startup pitch evaluation and investment decision support.

## Overview

BoardRoom AI analyses startup pitches through specialised AI agents representing different perspectives, helping generate structured startup evaluations.

## Key Features

- Multi-agent startup evaluation.
- Specialised CTO, Investor and Moderator agents.
- Eight evaluation parameters.
- Weighted Investment Readiness Score.
- Three investment classifications:
  - INVEST
  - NEEDS FURTHER VALIDATION
  - NOT INVEST
- Contextual knowledge retrieval using ChromaDB.
- Google OAuth authentication.
- Structured evaluation reports and PDF generation.

## Technology Stack

- Python
- FastAPI
- React 19
- Vite
- OpenAI API
- ChromaDB
- Google OAuth
- ReportLab

## Investment Readiness Classification

| Score | Decision |
|---|---|
| 70 and above | INVEST |
| 50–69 | NEEDS FURTHER VALIDATION |
| Below 50 | NOT INVEST |

## Project Structure

```text
agents/
backend/
frontend/
prompts/
rag/
workflows/
ev_metrics.py
requirements.txt
```

## Installation

### Backend

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file using `.env.example` and configure your API credentials.

Start the backend:

```bash
cd backend
uvicorn api:app --reload --port 8000
```

### Frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

## Comparative Evaluation

`ev_metrics.py` calculates descriptive score statistics and decision-level agreement using two recorded startup cases.

## Project Status

Completed end-to-end project / MVP.

## Disclaimer

BoardRoom AI is an AI-assisted decision-support tool and does not provide financial advice.
