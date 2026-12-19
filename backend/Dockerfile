FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# Windows editors can save shell scripts with CRLF line endings, which breaks them on Linux.
RUN sed -i 's/\r$//' docker-entrypoint.sh && chmod +x docker-entrypoint.sh

# Collect static files at build time (a throwaway key is fine here; nothing is signed with it).
RUN SECRET_KEY=build-only-not-used-at-runtime DEBUG=False python manage.py collectstatic --noinput

RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000
CMD ["./docker-entrypoint.sh"]