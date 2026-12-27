# AI judgment log

AI tools used: Claude (Anthropic) for the build, and Gemini (Google) inside the dashboard's chat.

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

## Manual checks on the live site

- **Night figures:** with the filter set to "Night, 12 to 4 AM", the live dashboard shows 29,343 orders, −₹21.52 margin per
  order, ₹475.08 average order value, 85.7% repeat rate and 80.3% on time. These match the answer table.
- **AI chat:** asked "Which 3 stores had the most night orders in November?", Gemini's query returned SBEN01 (982),
  SBEN00 (963) and SBEN03 (925). A separately written query gives the same numbers.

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

**3. The chat passed its tests but failed on the live site.** The AI had tested the chat only with simulated replies. With
a real key, the first question failed, and the code hid the reason. After that was fixed, Gemini replied but gave no
usable answer. The instructions written for it never said which dates the data covers. They now include the
dates, the cities and two examples, and the same question gets the right answer. The code also shows why a call failed.

## Judgment calls

- **Question 10** can be read two ways. The answer counts duplicate order rows (3,579). The 123 repeated refund rows
  are reported next to it.
- **Refunds and margin:** the cost sheet does not deduct refunds, so the official margin does not either. The effect
  of including them is shown separately.

## What is still uncertain

- The two calculations share the same reading of the questions. If a definition was misread, both would be wrong.
- Gemini has been checked by hand on one real question. It can still misread others, so the chat always shows its query.
