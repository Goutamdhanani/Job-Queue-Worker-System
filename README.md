

# Job Queue Worker System (Redis + FastAPI + K8s + HPA)

A production-style **Redis-backed job processing system** built to showcase **DevOps + Kubernetes** skills:
- Job queue durability (no silent drops)
- Horizontal scaling via **HPA**
- Observable behavior under load
- Failure handling + recovery patterns

This is not a “business app”. It’s an infra + systems demo.

---

## ✅ What This Project Proves (Interview Mode)

You can explain and demonstrate:

- **Queue-based async processing** (API + Redis + workers)
- **Kubernetes deployments** (stateless + stateful workloads)
- **Autoscaling with HPA** based on real CPU metrics
- **Failure mode awareness**
  - worker crashes
  - stuck jobs
  - retry + requeue behavior
- **Ops hygiene**
  - config via env
  - secrets in K8s
  - clean routing through Traefik Ingress

---

## 🧱 Architecture

```

Browser (UI)
|
|  /job-system/
v
Frontend (Nginx)
|
|  /job-system/api/*
v
FastAPI API (2 replicas)
|
v
Redis (StatefulSet + PVC)
|
v
Workers (Deployment + HPA)

````

Hosted under **/job-system/** so your main website on `/` doesn’t get hijacked.

---

## 🎯 Success Criteria (Measurable Targets)

| Metric | Target |
|------:|:-------|
| HPA scale-up | 1 → 6 workers under load |
| Queue durability | No job loss on worker restart |
| System recovery | Works after worker restart / redis reconnect |
| UI refresh rate | Live stats refresh every ~5s |
| Scale-down | Returns to 1 worker after load ends |

---

## 📦 Components

### 1) Frontend (static)
Location: `frontend/index.html`

- Pure HTML + CSS + JS (no build step)
- Job submit form (CPU/mem/duration/batch)
- Live stats display
- Auto-reset inputs after submit + idle reset

URL:
- `http://<SERVER_IP>/job-system/`

---

### 2) API (FastAPI)
Location: `api/main.py`

Endpoints:
- `GET /health`
- `POST /api/jobs/submit`
- `GET /api/system/stats`

Runs behind Ingress as:
- `/job-system/api/...`
- `/job-system/health`

---

### 3) Redis
Location: `k8s/redis/`

- Single instance Redis
- PVC-backed StatefulSet
- Password protected via K8s Secret

✅ Demo tradeoff:
Single Redis instance is a SPOF (acceptable for this project).

---

### 4) Worker
Location: `worker/worker.py`

- Pops jobs from Redis queue
- Executes stress jobs (CPU + memory + time)
- Handles stuck job requeue via a reaper loop
- Logs in structured JSON

---

## 🚀 Quick Start (Kubernetes)

### 1) Check everything is running
```bash
kubectl -n job-system get pods
kubectl -n job-system get svc
kubectl -n job-system get ingress
````

### 2) Open UI

```txt
http://<SERVER_IP>/job-system/
```

### 3) Test API

```bash
curl -s http://<SERVER_IP>/job-system/health
curl -s http://<SERVER_IP>/job-system/api/system/stats
```

---

## 📈 Autoscaling (HPA)

### Check HPA

```bash
kubectl -n job-system get hpa
kubectl top pods -n job-system
```

### Trigger scale up (recommended load)

In UI submit:

* CPU: **95**
* Memory: **100 MB**
* Duration: **30 sec**
* Batch: **20**

Watch scaling:

```bash
watch -n 2 "kubectl -n job-system get hpa; echo '---'; kubectl -n job-system get pods -l app=worker"
```

Expected:

* Worker replicas scale up (ex: 1 → 6)
* After load ends, scales down back to 1

---

## 🧨 Clearing Stuck Jobs (Redis Queue Reset)

If you accidentally created zombie jobs (example: bad timeout), reset queues:

```bash
kubectl -n job-system scale deployment/worker --replicas=0
kubectl -n job-system exec -it redis-client -- bash
```

Inside:

```redis
redis-cli -h redis
AUTH <REDIS_PASSWORD>

DEL jobs:queue
DEL jobs:processing
DEL jobs:dead
exit
```

Then restart workers:

```bash
kubectl -n job-system scale deployment/worker --replicas=1
```

---

## 🔐 Security Notes

Implemented:

* Redis password via K8s Secret
* No public Redis service
* Containers run as non-root (API image)

Not implemented (documented limitation):

* Auth on API endpoints (JWT/API key)
* HA Redis (Sentinel/Cluster)
* Tracing (OpenTelemetry)
* Dedicated logging stack (Loki/ELK)

---



---

## 🛠️ Tech Stack

* **FastAPI** (API)
* **Redis** (queue)
* **Python workers** (job execution)
* **Kubernetes (k3s)** (deployment)
* **Traefik Ingress** (routing)
* **HPA + metrics-server** (autoscaling)

---



---



---



```

---

```
