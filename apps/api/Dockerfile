FROM python:3.12-slim
WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir --no-deps -r requirements.lock && pip check
ENV PYTHONDONTWRITEBYTECODE=1
USER 65534
