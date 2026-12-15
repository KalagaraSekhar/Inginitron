

import sys
from pathlib import Path
import statistics
import time

# Add the project root to Python's import path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.devpilot import run_agent


WARMUP_RUNS = 1
BENCHMARK_RUNS = 3

PROMPT = "List the top-level project files in this project."

messages = [{"role": "user", "content": PROMPT}]

for i in range(WARMUP_RUNS):
    print(f"Warmup {i + 1}/{WARMUP_RUNS}...")
    run_agent(messages)

latencies = []

for i in range(BENCHMARK_RUNS):
    print(f"\nBenchmark run {i + 1}/{BENCHMARK_RUNS}...")
    start = time.perf_counter()

    answer = run_agent(messages)

    elapsed = time.perf_counter() - start
    latencies.append(elapsed)

    print(f"Latency: {elapsed:.2f} seconds")
    print(f"Response type: {type(answer).__name__}")
    print(f"Response preview: {str(answer)[:250]}")

print("\n=== AGENT BENCHMARK SUMMARY ===")
print(f"Runs: {BENCHMARK_RUNS}")
print(f"Median latency: {statistics.median(latencies):.2f}s")
print(f"Minimum latency: {min(latencies):.2f}s")
print(f"Maximum latency: {max(latencies):.2f}s")
