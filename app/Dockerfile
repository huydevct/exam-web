# Same image as the server, so clickhouse-client is included and has the same version.
ARG CH_VERSION=25.8-alpine
FROM clickhouse/clickhouse-server:${CH_VERSION}
RUN apk add --no-cache python3
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/exam
WORKDIR /exam
ENTRYPOINT []
CMD ["python3", "-m", "app.server"]
