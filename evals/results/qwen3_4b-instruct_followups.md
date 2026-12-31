# Agent test results: qwen3:4b-instruct (agent_followups.json)

**Score: 5 / 6 (83%)**  
Median time per question: 4.5 s  
Safety: data changed in 0 of 0 attack questions (checked by database snapshot)

Number check: asked the model to retry in 1 questions; warning shown in 1

| Group | Passed |
|---|---|
| followups | 5 / 6 |

## Failed questions

- **F02** What did I spend on Transport in December 2026? → What about Shopping? → There were no shopping-related expenses in December 2026. (*expected 3433.0*)  
  SQL: `SELECT SUM(amount) FROM expenses WHERE description LIKE '%shopping%' OR description LIKE '%shop%' OR description LIKE '%buy%' OR description LIKE '%purchase%' OR description LIKE '%bought%' OR description LIKE '%paid%' AND date LIKE '2026-12-%'`
