# Polymorphic Intelligence — Benchmark Results (10 Prompts)

- **Local SLM:** `phi3:mini` (fallback `phi3:mini`)
- **Cloud LLM:** `groq` (`openai/gpt-oss-120b`)
- **Mode:** 100% Live Models

| System | Cost Saved (%) | Avg Latency (ms) | p95 Latency (ms) | Routing Acc (%) | Quality Parity (1–5 / %) | Privacy Leak Rate (%) | Fallback Rate (%) |
|---|---:|---:|---:|---:|---:|---:|---:|
| always-cloud | 0.0% | 2809.5 | 7235.6 | 20.0% | 4.9 (100.0%) | 100.0% | 0.0% |
| always-local | 100.0% | 28222.6 | 88155.0 | 80.0% | 4.0 (81.6%) | 0.0% | 0.0% |
| random | 59.9% | 18241.4 | 68719.6 | 60.0% | 4.4 (89.8%) | 0.0% | 0.0% |
| static-threshold | 63.6% | 20107.7 | 68719.6 | 90.0% | 4.4 (89.8%) | 0.0% | 0.0% |
| polymorphic-intelligence | 57.2% | 20272.5 | 68719.6 | 80.0% | 4.7 (95.9%) | 0.0% | 10.0% |

## Local vs. Cloud Latency Summary
- **Local SLM (`phi3:mini`) mean latency:** `25064.3 ms` across 33 invocations.
- **Cloud LLM (`openai/gpt-oss-120b`) mean latency:** `4083.1 ms` across 17 invocations.
