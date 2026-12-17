# CareerForge AI — Full-stack MVP

React + Vite frontend and Django REST Framework backend for an African-first AI CV and job-application platform.

## Features
- Accounts and JWT authentication
- Persistent career profile (education, experience, skills, projects, certifications, languages, references)
- AI-assisted targeted CV and application-letter generation
- CV and letter library
- PDF and DOCX export
- Free exports watermarked server-side; active subscribers get clean exports
- Admin dashboard and starter CV templates
- SQLite local development; PostgreSQL through `DATABASE_URL` for deployment

## Requirements
Python 3.11+, Node.js 20+. PostgreSQL is optional locally.

## Windows setup
Backend (Command Prompt):
```bat
cd backend
py -3.12 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_templates
python manage.py createsuperuser
python manage.py runserver
```
Frontend (another Command Prompt):
```bat
cd frontend
npm install
copy .env.example .env
npm run dev
```
Open http://localhost:5173. Backend API: http://127.0.0.1:8000/api. Admin: http://127.0.0.1:8000/admin.

Add `OPENAI_API_KEY` to `backend/.env` to enable real AI generation. Without it, the backend returns a clearly labelled demo draft so you can test the rest of the system. The model is already pretrained; no training from scratch is required.

## Important production work
This is a substantial working MVP foundation, not a security-audited production launch. Real payment checkout is not connected. The subscription page includes a development-only activation helper when Django `DEBUG=True`. Before launch, implement a provider-specific checkout and signed webhook verification (e.g. Flutterwave); never trust payment status sent by the browser. Also configure HTTPS, strong secrets, email verification, backups, logging, rate limits, privacy/terms, retention rules, production CORS/hosts and test all exports.

## API
`POST /api/auth/register/`, `POST /api/auth/token/`, `GET/PATCH /api/profile/`, `GET/POST /api/cvs/`, `GET/PATCH/DELETE /api/cvs/<id>/`, `POST /api/ai/generate-cv/`, `POST /api/ai/generate-letter/`, `GET/POST /api/letters/`, `GET /api/subscription/`, `GET /api/cvs/<id>/export/?format=pdf|docx`, `GET /api/letters/<id>/export/?format=pdf|docx`.

All document/profile querysets are scoped to the authenticated owner. AI instructions prohibit fabricating credentials, experience or achievements. Users should review generated documents before applying.
