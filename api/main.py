import os
import time
import json
import uuid
from datetime import datetime, timezone

import redis
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field


REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")

QUEUE_KEY = os.getenv("QUEUE_KEY", "jobs:queue")
PROCESSING_KEY = os.getenv("PROCESSING_KEY", "jobs:processing")
DEAD_KEY = os.getenv("DEAD_KEY", "jobs:dead")

MAX_QUEUE_DEPTH = int(os.getenv("MAX_QUEUE_DEPTH", "3000"))
MAX_BATCH_SIZE = int(os.getenv("MAX_BATCH_SIZE", "100"))

RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "100"))
RATE_KEY_PREFIX = "rate:ip:"


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def redis_client():
    return redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        decode_responses=True,
        socket_connect_timeout=5,
        health_check_interval=10,
        retry_on_timeout=True,
    )


r = redis_client()
app = FastAPI(title="Job Queue API", version="1.0")


class JobSubmitRequest(BaseModel):
    cpu_load: int = Field(ge=10, le=100)
    memory_mb: int = Field(ge=0, le=1000)
    duration_sec: int = Field(ge=1, le=300)
    batch_size: int = Field(ge=1, le=MAX_BATCH_SIZE)


@app.get("/health")
def health():
    try:
        r.ping()
        return {"status": "healthy", "redis": "connected"}
    except Exception:
        raise HTTPException(status_code=503, detail="Redis not reachable")


def rate_limit(request: Request):
    ip = request.client.host
    key = f"{RATE_KEY_PREFIX}{ip}:{int(time.time() // 60)}"
    count = r.incr(key)
    r.expire(key, 70)
    if count > RATE_LIMIT_PER_MIN:
        raise HTTPException(status_code=429, detail="Rate limit exceeded")


@app.post("/api/jobs/submit")
def submit_jobs(payload: JobSubmitRequest, request: Request):
    try:
        rate_limit(request)
    except redis.exceptions.RedisError:
        raise HTTPException(status_code=503, detail="Redis error")

    try:
        queue_depth = r.llen(QUEUE_KEY)
        if queue_depth > MAX_QUEUE_DEPTH:
            raise HTTPException(status_code=429, detail="Queue full, try later")
    except redis.exceptions.RedisError:
        raise HTTPException(status_code=503, detail="Redis error")

    # timeout = duration + buffer (prevents dumb requeue loops)
    timeout_sec = min(360, payload.duration_sec + 15)

    job_ids = []
    for _ in range(payload.batch_size):
        job_id = str(uuid.uuid4())
        job_ids.append(job_id)

        job = {
            "job_id": job_id,
            "type": "stress_test",
            "version": "1",
            "payload": {
                "cpu_load_percent": payload.cpu_load,
                "memory_mb": payload.memory_mb,
                "duration_sec": payload.duration_sec,
            },
            "retry_count": 0,
            "max_retries": 3,
            "created_at": now_iso(),
            "timeout_sec": timeout_sec,
        }

        r.lpush(QUEUE_KEY, json.dumps(job))

    return {"job_ids": job_ids, "queued": len(job_ids)}


@app.get("/api/system/stats")
def system_stats():
    try:
        return {
            "queue_depth": r.llen(QUEUE_KEY),
            "processing_depth": r.llen(PROCESSING_KEY),
            "dead_depth": r.llen(DEAD_KEY),
            "ts": now_iso(),
        }
    except redis.exceptions.RedisError:
        raise HTTPException(status_code=503, detail="Redis error")
