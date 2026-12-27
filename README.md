# Zippto Night Owl

Are late-night grocery orders making or losing money? An analysis of 16 weeks of orders and a randomised free-delivery test.
India AI Open, Round 2, Data Analyst (Gen AI).

## The answer

- **Nights lose money:** −₹21.52 per order and −₹6.32 lakh in 8 weeks. Day orders make ₹97.17 each.
- **Free delivery raised night orders by 14.9%**, but cut night margin by ₹12.48 per user. The lift faded to zero by week 8.
- **Recommendation:** end free delivery, keep Bengaluru, run a paid trial in Mumbai, and pause Gurugram and Hyderabad.

## Where to find each requirement

| Requirement | Where |
|---|---|
| M1 Data quality | `data/quality_log.csv`, `sql/02_clean.sql`, report section 1 |
| M2 Unit economics | `sql/03_margin.sql`, report section 2 |
| M3 The 12 questions | `reports/answer_table.csv`, `sql/questions/` |
| M4 Experiment | `src/experiment.py`, report section 4 |
| M5 Dashboard | `app/` |
| M6 CFO memo | Page 1 of `reports/report.pdf`, and on its own in `reports/cfo_memo.pdf` |
| M7 AI judgment | `reports/ai_log.md` |
| Bonus: habit, forecast, chat | `src/habit.py`, `src/forecast.py`, `app/ask.py` |

The full report is `reports/report.pdf`.

## Run the dashboard

```
pip install -r requirements.txt
streamlit run app/dashboard.py
```

The dashboard reads the small files in `data/`, so the raw dataset is not needed.

## Rebuild everything

1. Download the dataset and unzip it into `data/raw/`, so that `data/raw/orders.csv` exists.
2. Run:

```
pip install -r requirements-dev.txt
python src/run_all.py
pytest
```

## How it works

```
data/raw  ->  sql/01_load  ->  sql/02_clean  ->  sql/03_margin  ->  sql/questions/q01..q12
                                                      |
                                                      v
                              src/experiment.py, habit.py, forecast.py  ->  data/ (small result files)
                                                                               |
                                                                               v
                                                              app/ (dashboard)   src/reports.py (PDFs)
```

`src/check_answers.py` calculates the 12 answers a second time in pandas, from the raw files, and the two versions must match.

## The chat's AI key (optional)

The chat works without a key, using built-in rules. To let a Gemini model write the queries, add this to Streamlit's
secrets. Never put a key in the code.

```
GEMINI_API_KEY = "your key"
```

It uses `gemini-3.8-flash`, then `gemini-3.5-flash-lite` if the first is busy. To try another model first, add a `GEMINI_MODEL` line.

## Main definitions

- **Night:** 00:00 to 03:59:59 IST. **Launch:** 28 September 2026, 00:00 IST, the first day of week 9.
- **Margin** = 22% × (GMV − discount) + delivery fee − rider − ₹7 packaging − share of the ₹2,300 night store cost.
- Refunds are not deducted from margin, because the cost sheet does not deduct them. The report shows the effect of including them.
