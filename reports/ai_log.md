# AI judgment log

AI tool used: Claude (Anthropic).

## Where AI helped

| Task | What the AI did |
|---|---|
| Exploring the data | Counted formats, spellings and duplicates, and suggested what to check |
| Code | Drafted the SQL, the Python analysis, the dashboard and the tests |
| Statistics | Suggested the test for each metric |
| Writing | Drafted the report and the CFO memo |

## How the output was checked

| Risk | Check |
|---|---|
| Wrong answers to the 12 questions | Every answer is calculated twice: in SQL, and in pandas from the raw files with different methods. All 12 match. |
| Wrong night window | Tests use orders placed exactly at 23:59:59, 00:00:00, 03:59:59 and 04:00:00, in both IST and UTC. |
| Costs counted twice or missed | A test checks that shared store costs add up to the full bill of ₹20,60,800 (16 stores, 56 nights, ₹2,300). |
| Dashboard and report disagreeing | A test compares dashboard numbers with the answer table. |
| Misreading the experiment | Two identical made-up groups are run through the same code, which correctly reports no effect. |
| Chat inventing numbers | The AI model only writes a query. Every number on screen comes from the database. Tests try 20 unsafe queries, and all are refused. |

## Where the AI was wrong

**1. The refund join matched nothing.** The README says refunds are linked by `order_id`, so the AI's first
script joined refunds to orders on that column. It matched 0 of 10,086 rows. The script printed the number of
unmatched refunds, which is how the mistake was caught. Refund ids are the order id plus `-R` (`O0306630-R`).
After removing the ending, all 10,005 refunds match. If nobody had looked, net GMV and refund rate would have
shown zero refunds.

**2. The first advice on Mumbai was too confident.** The AI first said nights should "probably" stay in Mumbai,
because its loss per order was small. That was before estimating what happens when free delivery ends. The estimate
puts Mumbai at about break-even, and the range includes both a loss and a gain. The recommendation became a
time-limited trial.

## Judgment calls to check yourself

- **Question 10** can be read two ways. The answer counts duplicate order rows (3,579). The 123 repeated refund rows
  are reported next to it.
- **Refunds and margin:** the cost sheet does not deduct refunds, so the official margin does not either. The effect
  of including them is shown separately.

## What is still uncertain

- The two calculations share the same reading of the questions. If a definition was misread, both would be wrong.
- The chat's AI model has been tested with simulated replies only. The built-in rules were tested directly.
