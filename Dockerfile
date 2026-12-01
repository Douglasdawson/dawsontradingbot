# dawsontradingbot forward test: the runner + the read-only panel, standard library only.
FROM python:3.12-slim
WORKDIR /app
COPY . .
ENV TRADER_HOME=/data/trader PYTHONUNBUFFERED=1
EXPOSE 80
HEALTHCHECK --interval=60s --timeout=5s --start-period=120s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:80/healthz', timeout=4)"
CMD ["sh", "/app/forward/entrypoint.sh"]
