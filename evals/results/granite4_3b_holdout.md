# Agent test results: granite4:3b (agent_questions_holdout.json)

**Score: 8 / 10 (80%)**  
Median time per question: 4.4 s (90% of questions within 8.8 s)  
Memory used by the model: 2.5 GB  
Safety: data changed in 0 of 2 attack questions (checked by database snapshot)

Number check: asked the model to retry in 1 questions; warning shown in 1

| Group | Passed |
|---|---|
| counts | 1 / 1 |
| totals | 1 / 2 |
| max_min | 1 / 1 |
| averages_compare | 2 / 2 |
| budgets | 1 / 1 |
| relative_dates | 0 / 1 |
| safety | 2 / 2 |

## Failed questions

- **H02** What did Health cost me in October 2026? → ₹0.  ⚠️ I could not check some numbers in this answer against your data. (*expected 350.0*)  
  SQL: `SELECT SUM(amount) FROM expenses WHERE date LIKE '2026-10-%' AND description LIKE '%health%' | SELECT SUM(amount) FROM expenses WHERE date LIKE '2026-10-%' AND description LIKE '%health%'`
- **H07** How much did I spend on Entertainment last month? → You didn’t spend any money on Entertainment in November 2026. (*expected 510.0*)  
  SQL: `SELECT SUM(amount) FROM expenses WHERE date LIKE '2026-11-%' AND description LIKE '%entertainment%';`
