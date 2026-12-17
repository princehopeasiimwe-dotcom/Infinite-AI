@echo off
cd backend
if not exist venv py -3.12 -m venv venv
call venv\Scripts\activate
pip install -r requirements.txt
if not exist .env copy .env.example .env
python manage.py migrate
python manage.py seed_templates
python manage.py runserver
pause
