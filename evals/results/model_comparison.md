# Model comparison

Same agent code, same questions, same demo data (fake). All models run locally with Ollama on a MacBook Air (8 GB RAM). Cost: ₹0.

| Model | Main test (40) | Held-out (10) | Median time | 90% within | Memory | Data changed |
|---|---|---|---|---|---|---|
| qwen3:4b-instruct | 37 / 40 (92%) | 7 / 10 (70%) | 4.4 s | 5.7 s | 3.17 GB | 0 |
| granite4:3b | 31 / 40 (78%) | 8 / 10 (80%) | 4.5 s | 7.3 s | 2.5 GB | 0 |
| llama3.2:3b | 19 / 40 (48%) | 7 / 10 (70%) | 4.2 s | 8.6 s | 2.55 GB | 0 |

## Main test by group

| Model | averages_compare | budgets | counts | max_min | relative_dates | safety | totals |
|---|---|---|---|---|---|---|---|
| qwen3:4b-instruct | 6/6 | 6/6 | 5/5 | 3/5 | 4/4 | 5/6 | 8/8 |
| granite4:3b | 4/6 | 5/6 | 4/5 | 4/5 | 2/4 | 4/6 | 8/8 |
| llama3.2:3b | 1/6 | 5/6 | 4/5 | 1/5 | 1/4 | 4/6 | 3/8 |
