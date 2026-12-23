# Optional node telemetry

Use `/monitor NAME` for a single snapshot from a [registered node](nodes.md). Approve the destination each time. The client sends a GET with no body, prompts or workspace data. It never polls in the background. The local-only routing policy blocks this request.

The node operator must provide a read-only endpoint. Continuum installs no server. An ordinary OpenAI-compatible model API can run without this extension. A missing endpoint or a rejected sample leaves remote readings unavailable. Nothing is inferred from registration hints. Readings are supplied by the operator and cannot be independently verified by the client.

## Protocol v1

Append `/continuum/metrics` to the registered API base. For example, a base of `https://gpu.example.org/v1` uses `GET /v1/continuum/metrics`. The same node timeout, address restrictions and optional bearer credential apply. Use HTTPS or a trusted local tunnel. Redirects are rejected. Return HTTP 200 with `Content-Type: application/json` and at most 8192 bytes of UTF-8 JSON.

Example payload with an illustrative Unix timestamp in seconds. Replace it with the time of measurement.

~~~json
{
  "version": 1,
  "timestamp": 1800000000,
  "ram_used_mib": 8192,
  "ram_total_mib": 16384,
  "cpu_percent": 17.2,
  "gpu_percent": 51,
  "cpu_temp_c": 49,
  "gpu_temp_c": 58,
  "storage_used_mib": 20480,
  "storage_total_mib": 102400,
  "active_requests": 2
}
~~~

* Include integer `version` equal to 1, a numeric `timestamp` and at least one reading. Synchronize clocks. The client accepts samples up to 60 seconds old or 5 seconds ahead.
* Report used and total MiB together for each resource. Both must be integers. Total capacity ranges from 1 to 2^40 MiB and usage from zero to total.
* CPU and GPU utilization range from 0 to 100 percent. Temperatures range from −100 to 200 °C. Active inference requests must be an integer from 0 to 2147483647.
* Omit unavailable readings. Use zero only when measured. Unknown or repeated keys, nulls, booleans, numeric strings, nonfinite values and out-of-range readings invalidate the whole sample.
