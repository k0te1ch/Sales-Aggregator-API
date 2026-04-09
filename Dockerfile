FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir poetry

COPY pyproject.toml poetry.lock /app/
RUN poetry config virtualenvs.create false && \
    poetry install --no-interaction --no-ansi --no-directory

COPY . /app

# Создаём non-root пользователя и каталоги для volumes с правильным владельцем
# ВАЖНО: mkdir + chown должны выполняться ПОСЛЕ useradd, иначе named volumes
# при первом монтировании скопируют права root и writes будут падать с EACCES
RUN useradd -m -u 1000 app && \
    mkdir -p /app/logs /app/data && \
    chown -R app:app /app

USER app

VOLUME ["/app/logs", "/app/data"]

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
