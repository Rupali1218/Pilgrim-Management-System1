# Streamlit Frontend – Local Setup

The original Django REST backend is preserved. Streamlit frontend is in `frontend/`.

## Terminal 1 – Django backend (project root, where manage.py is)

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Backend API: http://127.0.0.1:8000/api/

## Terminal 2 – Streamlit frontend (project root)

```powershell
venv\Scripts\activate
cd frontend
pip install -r requirements.txt
$env:API_BASE_URL="http://127.0.0.1:8000"
streamlit run streamlit_app.py
```

Frontend: http://localhost:8501

## Local demo accounts

- Admin: `admin` / `demo12345`
- Staff: `staff1` / `demo12345`
- Pilgrim: `ramesh` / `demo12345`
- Pilgrim: `sunita` / `demo12345`

These are development credentials only. Do not use them for public production deployment.

## Notes

- Start Django before Streamlit and keep both terminals running.
- Streamlit communicates with the existing Django REST API using token authentication.
- The current API's token-login response does not include a role. The frontend checks the staff-only reports endpoint to distinguish staff from pilgrim access.
- The existing document API accepts document metadata; file upload is not wired into this frontend.
- This package is prepared for local interview demonstration, not production deployment.
