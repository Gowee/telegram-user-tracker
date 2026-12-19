FROM python:3.12-slim

RUN groupadd -r tut && useradd -r -g tut tut
RUN pip install --no-cache-dir poetry
WORKDIR /app
VOLUME ["/app/session"]
COPY pyproject.toml poetry.lock ./
RUN poetry config virtualenvs.create false && \
    poetry install --only main --no-interaction --no-ansi --no-root
COPY . .
RUN chown -R tut:tut /app
USER tut
RUN chmod +x entrypoint.sh
ENTRYPOINT ["/app/entrypoint.sh"]
