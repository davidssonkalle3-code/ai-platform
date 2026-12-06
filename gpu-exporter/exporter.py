import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer

FIELDS = [
    ("utilization.gpu", "nvidia_gpu_utilization_percent"),
    ("memory.used", "nvidia_gpu_memory_used_mib"),
    ("memory.total", "nvidia_gpu_memory_total_mib"),
    ("temperature.gpu", "nvidia_gpu_temperature_celsius"),
    ("power.draw", "nvidia_gpu_power_watts"),
]

def collect():
    q = "index,name," + ",".join(f for f, _ in FIELDS)
    try:
        out = subprocess.run(
            ["nvidia-smi", f"--query-gpu={q}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True).stdout
    except Exception:
        return "nvidia_smi_up 0\n"
    lines = ["nvidia_smi_up 1"]
    for row in out.strip().splitlines():
        parts = [p.strip() for p in row.split(",")]
        idx, name, vals = parts[0], parts[1], parts[2:]
        for (_, metric), v in zip(FIELDS, vals):
            try:
                lines.append(f'{metric}{{gpu="{idx}",name="{name}"}} {float(v)}')
            except ValueError:
                pass  # t.ex. [N/A]
    return "\n".join(lines) + "\n"

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = collect().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a):
        pass

HTTPServer(("0.0.0.0", 9835), H).serve_forever()
