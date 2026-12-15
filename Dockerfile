FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /opt/que-veure
RUN groupadd --gid 10001 watchlist && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin watchlist && install -d -m 0700 -o 10001 -g 10001 /data
COPY app/ ./app/
COPY web/ ./web/
USER 10001:10001
EXPOSE 8080
CMD ["python", "-m", "app", "serve", "--data-dir", "/data", "--host", "0.0.0.0", "--port", "8080"]
