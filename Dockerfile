FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml requirements.lock ./
COPY src/ ./src/
RUN python -m pip install --no-cache-dir -r requirements.lock && python -m pip install --no-deps .
COPY config/ ./config/
COPY tests/ ./tests/
RUN python -m pytest -q
RUN useradd --uid 10001 --create-home quantum && mkdir -p /app/artifacts /app/data/processed && chown -R quantum:quantum /app
USER quantum
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "-m", "quantum"]
CMD ["doctor"]
