# Gehärtete Basis-Images von Docker (Docker Hardened Images), wie bei bloodhound-F14.
# Kostenlos, brauchen aber einmalig eine Anmeldung: docker login dhi.io
FROM dhi.io/uv:0-debian13 AS uv

# Bauen: hat eine Shell und läuft als root, kommt nicht ins fertige Image
FROM dhi.io/python:3.12-debian13-dev AS build
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never
COPY --from=uv /usr/local/bin/uv /usr/local/bin/uv
COPY requirements.txt .
RUN uv venv --python /usr/bin/python3.12 /opt/venv \
    && uv pip install --python /opt/venv/bin/python -r requirements.txt
RUN mkdir -p /dirs/data

# Fertiges Image: ohne Shell und Paketmanager, läuft als Nutzer nonroot (65532)
FROM dhi.io/python:3.12-debian13
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH
WORKDIR /srv
COPY --from=build /opt/venv /opt/venv
COPY --from=build --chown=65532:65532 /dirs/ /
COPY . .
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
