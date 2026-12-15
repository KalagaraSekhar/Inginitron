
import json
import statistics
import time

import ollama

MODEL = "qwen2.5-coder:3b"
WARMUP_RUNS = 1
BENCHMARK_RUNS = 5

PROMPT = (
    "Explain Python's subprocess.run in three concise bullet points."
    "Keep the complete answer under 45 words."
)


def run_once():
    start = time.perf_counter()

    response = ollama.chat(
        model=MODEL,
        messages=[
            {
                "role": "user",
                "content": PROMPT,
            }
        ],
        options={
            "temperature": 0,
            "num_predict": 48,
        },
    )

    elapsed = time.perf_counter() - start
    content = response["message"]["content"]

    metrics = {
        "elapsed_seconds": round(elapsed, 3),
        "prompt_tokens": response.get("prompt_eval_count", 0),
        "output_tokens": response.get("eval_count", 0),
        "prompt_eval_duration_ns": response.get(
            "prompt_eval_duration", 0
        ),
        "generation_duration_ns": response.get(
            "eval_duration", 0
        ),
        "total_duration_ns": response.get(
            "total_duration", 0
        ),
    }

    generation_ns = metrics["generation_duration_ns"]
    output_tokens = metrics["output_tokens"]

    metrics["tokens_per_second"] = (
        round(output_tokens / (generation_ns / 1e9), 2)
        if generation_ns > 0
        else 0
    )

    metrics["response_characters"] = len(content)
    return metrics


def main():
    print(f"Model: {MODEL}")
    print(f"Warmup runs: {WARMUP_RUNS}")
    print(f"Benchmark runs: {BENCHMARK_RUNS}")

    for i in range(WARMUP_RUNS):
        print(f"Warmup {i + 1}...")
        run_once()

    results = []

    for i in range(BENCHMARK_RUNS):
        print(f"Benchmark run {i + 1}/{BENCHMARK_RUNS}...")
        result = run_once()
        results.append(result)
        print(json.dumps(result, indent=2))

    latencies = [r["elapsed_seconds"] for r in results]
    speeds = [
        r["tokens_per_second"]
        for r in results
        if r["tokens_per_second"] > 0
    ]

    print("\n=== BENCHMARK SUMMARY ===")
    print(f"Median latency: {statistics.median(latencies):.3f}s")
    print(f"Minimum latency: {min(latencies):.3f}s")
    print(f"Maximum latency: {max(latencies):.3f}s")

    if speeds:
        print(f"Median generation speed: {statistics.median(speeds):.2f} tokens/s")

    with open("benchmark_results.json", "w", encoding="utf-8") as file:
        json.dump(
            {
                "model": MODEL,
                "prompt": PROMPT,
                "results": results,
                "median_latency_seconds": statistics.median(latencies),
            },
            file,
            indent=2,
        )

    print("\nSaved results to benchmark_results.json")


if __name__ == "__main__":
    main()
