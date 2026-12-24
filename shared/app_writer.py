"""
app_writer.py — Unified writer for app_access.log.

Writes three record types to a single NDJSON file, differentiated by 'type':
  - 'log'    : Application access log entries
  - 'trace'  : Multi-span trace records (http > auth > db_query > cache > response)
  - 'metric' : Application-layer metrics (no host-level metrics)

All records share: hostname, timestamp, trace_id, traffic_mode, synthetic=true.

Logstash splits and routes by 'type' field to appropriate Elastic indices.

Timezone:
  Default: UTC (timestamp ends in +0000 or Z)
  Local:   Pass tz=datetime.now().astimezone().tzinfo for system local timezone

Usage:
  writer = AppWriter(output_dir, app_name, hostname)
  writer = AppWriter(output_dir, app_name, hostname, tz=local_tz)
  writer.write_log(record_dict)
  writer.write_trace_span(span_dict)
  writer.write_metric(metric_dict)
  writer.flush()
  writer.close()
"""

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

FLUSH_LINES = 100
FLUSH_INTERVAL_SEC = 1.0


class AppWriter:
    def __init__(self, output_dir, app_name, hostname, tz=None):
        self._path = Path(output_dir) / "app_access.log"
        self._app_name = app_name
        self._hostname = hostname
        self._tz = tz if tz is not None else timezone.utc
        self._fh = open(str(self._path), "a", encoding="utf-8", buffering=8192)
        self._line_count = 0
        self._last_flush = time.monotonic()

    def _now_iso(self):
        dt = datetime.now(self._tz)
        base = dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]
        offset = dt.strftime("%z")
        return base + (offset if offset else "+0000")

    def _base(self, record_type, trace_id, traffic_mode):
        return {
            "type": record_type,
            "hostname": self._hostname,
            "app": self._app_name,
            "timestamp": self._now_iso(),
            "trace_id": trace_id,
            "traffic_mode": traffic_mode,
            "synthetic": True
        }

    def _write(self, record):
        self._fh.write(json.dumps(record, separators=(",", ":")) + "\n")
        self._line_count += 1
        now = time.monotonic()
        if self._line_count >= FLUSH_LINES or (now - self._last_flush) >= FLUSH_INTERVAL_SEC:
            self._fh.flush()
            self._line_count = 0
            self._last_flush = now

    def write_log(self, trace_id, traffic_mode, session_id, user_id,
                  method, path, status, duration_ms, region,
                  device_type, event_type, request_id):
        record = self._base("log", trace_id, traffic_mode)
        record.update({
            "request_id": request_id,
            "session_id": session_id,
            "user_id": user_id,
            "method": method,
            "path": path,
            "status": status,
            "duration_ms": duration_ms,
            "region": region,
            "device_type": device_type,
            "event_type": event_type
        })
        self._write(record)

    def write_trace_span(self, trace_id, traffic_mode, span_id,
                         parent_span_id, span_type, duration_ms,
                         status, error_message=None):
        record = self._base("trace", trace_id, traffic_mode)
        record.update({
            "span_id": span_id,
            "parent_span_id": parent_span_id,
            "span_type": span_type,
            "duration_ms": duration_ms,
            "status": status
        })
        if error_message:
            record["error_message"] = error_message
        self._write(record)

    def write_metric(self, trace_id, traffic_mode, metrics_dict):
        record = self._base("metric", trace_id, traffic_mode)
        record.update(metrics_dict)
        self._write(record)

    def flush(self):
        self._fh.flush()

    def close(self):
        self._fh.flush()
        self._fh.close()
