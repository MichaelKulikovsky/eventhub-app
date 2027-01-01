FROM mongo:7 AS mongo

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

# mongodump needs the Kerberos library. Running it here fails the build if anything is missing
COPY --from=mongo /usr/bin/mongodump /usr/local/bin/mongodump
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgssapi-krb5-2 \
    && rm -rf /var/lib/apt/lists/* \
    && mongodump --version

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backup.py .

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser
USER 10001

CMD ["python", "backup.py"]
