import multiprocessing
import os

bind = os.environ.get("GUNICORN_BIND", "unix:/run/edtech/gunicorn.sock")
workers = int(os.environ.get("GUNICORN_WORKERS", min(max(multiprocessing.cpu_count() * 2 + 1, 2), 5)))
umask = 0o007
timeout = 30
graceful_timeout = 20
max_requests = 1000
max_requests_jitter = 100
accesslog = "-"
errorlog = "-"
capture_output = True
