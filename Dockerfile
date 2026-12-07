FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    HOME=/tmp \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ecs_scheduler ./ecs_scheduler
COPY aliyun-ecs-scheduler.py config.yaml ./

RUN addgroup -S -g 10001 scheduler \
    && adduser -S -u 10001 -G scheduler scheduler \
    && mkdir -p /app/logs \
    && chown -R scheduler:scheduler /app

USER scheduler

CMD ["python", "aliyun-ecs-scheduler.py", "--config", "/app/config.yaml"]
