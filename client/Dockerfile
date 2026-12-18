FROM python:3.13-alpine@sha256:b47659d21a60135f52f162f9a9234784dcef99bdbaf6cd57c8486bfd0eddb29d
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /opt/worldkeeper
COPY requirements.txt .
RUN apk upgrade --no-cache && pip install --no-cache-dir -r requirements.txt \
 && pip uninstall -y pip setuptools wheel \
 && rm -rf /usr/local/lib/python3.13/ensurepip \
 && addgroup -g 1000 worldkeeper && adduser -D -u 1000 -G worldkeeper worldkeeper
COPY worldkeeper worldkeeper
USER 1000:1000
CMD ["python","-m","worldkeeper.web"]
