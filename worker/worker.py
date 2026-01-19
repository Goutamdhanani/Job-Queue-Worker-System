import os
import time
import json
import signal
import sys
import threading
from datetime import datetime, timezone

import redis

from stress import cpu_burn, memory_hold

STOP = False


def handle_sigterm(signum, frame):
    global STOP
    STOP = True


signal.signal(signal.SIGTERM, handle_sigterm)
signal.signal(signal.SIGINT, handle_sigterm)

REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")

QUEUE_KEY = os.getenv("QUEUE_KEY", "jobs:queue")
PROCESSING_KEY = os.getenv("PROCESSING_KEY", "jobs:processing")
DEAD_KEY = os.getenv("DEAD_KEY", "jobs:dead")

REAPER_INTERVAL_SEC = int(os.getenv("REAPER_INTERVAL_SEC", "10"))
DEFAULT_TIMEOUT_SEC = int(os.getenv("DEFAULT_TIMEOUT_SEC", "60"))


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def log(level: str, msg: str, **fields):
    event = {"ts": now_iso(), "level": level, "msg": msg}
    event.update(fields)
    print(json.dumps(event), flush=True)


def reaper_loop(r: redis.Redis):
    """
    Requeue jobs stuck in jobs:processing for longer than timeout_sec.
    This makes the queue 'durable' during worker crashes.
    """
    while not STOP:
        try:
            items = r.lrange(PROCESSING_KEY, 0, -1)
            now = time.time()

            for job_json in items:
                try:
                    job = json.loads(job_json)
                except Exception:
                    # unparseable -> dead-letter it
                    r.lrem(PROCESSING_KEY, 1, job_json)
                    r.lpush(DEAD_KEY, job_json)
                    log("error", "reaper_dead_letter_unparseable")
                    continue

                job_id = job.get("job_id", "unknown")
                timeout_sec = int(job.get("timeout_sec", DEFAULT_TIMEOUT_SEC))

                started_at = job.get("processing_started_at")
                if started_at is None:
                    # not marked yet -> skip
                    continue

                try:
                    age = now - float(started_at)
                except Exception:
                    age = 0

                if age > timeout_sec:
                    # remove from processing and requeue updated job
                    r.lrem(PROCESSING_KEY, 1, job_json)

                    job["requeued_at"] = now_iso()
                    job["processing_started_at"] = None  # reset
                    r.lpush(QUEUE_KEY, json.dumps(job))

                    log("warn", "job_requeued_by_reaper", job_id=job_id, age_sec=int(age))

        except Exception as e:
            log("error", "reaper_error", err=str(e))

        time.sleep(REAPER_INTERVAL_SEC)


def main():
    r = redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        decode_responses=True,
        socket_connect_timeout=5,
        health_check_interval=10,
        retry_on_timeout=True,
    )

    # wait for redis readiness
    for _ in range(30):
        try:
            r.ping()
            log("info", "redis_connected")
            break
        except Exception as e:
            log("warn", "redis_not_ready", err=str(e))
            time.sleep(1)
    else:
        log("error", "redis_connection_failed")
        sys.exit(1)

    log("info", "worker_started")

    # start reaper in background
    t = threading.Thread(target=reaper_loop, args=(r,), daemon=True)
    t.start()
    log("info", "reaper_started")

    while not STOP:
        job_json = None

        try:
            # reliable pop: queue -> processing
            job_json = r.brpoplpush(QUEUE_KEY, PROCESSING_KEY, timeout=30)

            # no job arrived; normal idle
            if not job_json:
                continue

            job = json.loads(job_json)
            job_id = job.get("job_id", "unknown")

            log("info", "job_received", job_id=job_id)

            # mark processing start + timeout
            job["processing_started_at"] = time.time()
            job["timeout_sec"] = int(job.get("timeout_sec", DEFAULT_TIMEOUT_SEC))

            # replace processing entry with updated JSON
            r.lrem(PROCESSING_KEY, 1, job_json)
            job_json = json.dumps(job)
            r.lpush(PROCESSING_KEY, job_json)

            payload = job.get("payload", {})
            cpu = int(payload.get("cpu_load_percent", 10))
            mem = int(payload.get("memory_mb", 0))
            dur = int(payload.get("duration_sec", 1))

            # run stress work
            cpu_burn(cpu, dur)
            memory_hold(mem, dur)

            # ACK (remove from processing)
            r.lrem(PROCESSING_KEY, 1, job_json)
            log("info", "job_completed", job_id=job_id)

        except json.JSONDecodeError:
            # Bad job JSON -> discard
            if job_json:
                r.lrem(PROCESSING_KEY, 1, job_json)
            log("error", "invalid_job_json_discarded")

        except Exception as e:
            # Failure: retry or dead-letter
            if not job_json:
                log("error", "worker_error", err=str(e))
                time.sleep(1)
                continue

            try:
                job = json.loads(job_json)
            except Exception:
                # can't parse -> dead-letter raw
                r.lrem(PROCESSING_KEY, 1, job_json)
                r.lpush(DEAD_KEY, job_json)
                log("error", "job_moved_to_dead_unparseable", err=str(e))
                time.sleep(1)
                continue

            job_id = job.get("job_id", "unknown")
            retry_count = int(job.get("retry_count", 0))
            max_retries = int(job.get("max_retries", 3))

            job["retry_count"] = retry_count + 1
            job["last_error"] = str(e)
            job["updated_at"] = now_iso()
            job["processing_started_at"] = None

            # remove from processing so it doesn't stay stuck
            r.lrem(PROCESSING_KEY, 1, job_json)

            if retry_count < max_retries:
                r.lpush(QUEUE_KEY, json.dumps(job))
                log("warn", "job_retried", job_id=job_id, retry_count=job["retry_count"])
            else:
                r.lpush(DEAD_KEY, json.dumps(job))
                log("error", "job_dead_letter", job_id=job_id, retry_count=job["retry_count"])

            time.sleep(1)

    log("info", "worker_stopping")


if __name__ == "__main__":
    main()
