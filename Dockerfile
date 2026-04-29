FROM docker.1ms.run/library/python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app/project

COPY project/requirements.txt ./requirements.txt

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY project/ ./

EXPOSE 8000

CMD sh -c "python manage.py migrate --noinput && exec daphne -b 0.0.0.0 -p 8000 bigHW.asgi:application"