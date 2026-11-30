# BookHub

A Django web app for searching books and keeping your own lists. Book data comes from the [Open Library](https://openlibrary.org/) search API. It also has a JSON API for the same features.

## Features
- Sign up, log in, log out, profile with picture and bio
- Search books through Open Library and view details
- Favorites
- Reading list with a status per book
- Ratings and reviews per book
- JSON endpoints under `/api/` for favorites, reading list, reviews and accounts (signup, login, logout, profile)
- Django admin

## Tech stack
Python, Django, Django REST Framework, PostgreSQL, Open Library API, HTML/CSS/JavaScript

## Project structure
- `bookhub/` books, favorites, reviews, reading list, API views
- `accounts/` auth and profiles
- `config/` project settings and URLs
- `templates/`, `static/`, `media/`

## Run locally
1. Install PostgreSQL and create a database named `BookHub`.
2. Set your own database user and password in `config/settings.py` (host localhost, port 5432).
3. Then:

```bash
python -m venv venv
source venv/bin/activate
pip install django djangorestframework pillow requests psycopg2-binary
python manage.py migrate
python manage.py runserver
```

The repo has no requirements file, so the packages above are installed by hand.

## Notes
Development project. Keep database credentials and `SECRET_KEY` out of the repo (use environment variables) before sharing or deploying.
