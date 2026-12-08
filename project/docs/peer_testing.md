# Peer Testing Kit (about 15 minutes per tester)

Classmates try the CashBooks Assist web app on the synthetic café records (`data/dev/cafe_01`,
Ember & Oat Cafe, today's date in the app is 2026-09-24) and say what worked and what did not.

## 1. Start the app (owner)

`project/code/.env` must hold `ANTHROPIC_API_KEY`. From the `project/` folder:

```bash
../.venv/bin/python demo/serve.py --mode live --port 8767
```

Open <http://127.0.0.1:8767>. Opening the page costs nothing; every question sent in live mode is billed
to your API key. Stop the server with Ctrl+C.

To check the screens without spending anything, use `--mode rehearsal`. Its answers are scripted, so do
not use it with testers.

**The app does not save conversations.** Have each tester fill in the form below (a copy per tester)
while they work, before closing the page or pressing **New conversation**.

## 2. What to tell the tester (2 minutes)

Do not tell them any expected answer, balance or status.

> You are the owner of a small café, Ember & Oat Cafe, and today is 24 September 2026. This assistant can
> look up your vendor bills, credit notes, bank rows and vendor messages, and shows the proof behind each
> answer. All the data is made up. It only reads: it cannot pay, email or change anything. Please do not
> type real personal or financial information, because questions are sent to a model service.
>
> Ask the questions in your own words. Open "Supporting proof" when you want to check an answer, and think
> aloud as you go.

The **How CashBooks got this answer** panel shows how an answer was produced and has an **Answer method
(for comparison)** menu. The default, marked "(recommended)", is C3. Switching method starts a new
conversation.

A welcome guide appears the first time a browser opens the page. For each new tester, use a private window
or reopen it with **How this works** at the top.

## 3. Task sheet (10 questions)

> **Your café at a glance**
>
> You run Ember & Oat Cafe, and today is 24 September 2026. Northside Supplies, Greenway and BeanWorks
> are some of the people you buy from. The assistant can look through their bills, credit notes and
> messages and your bank rows, and show you where it found things. It can't pay or send anything.

| # | Ask |
| --- | --- |
| 1 | What's coming due this week? |
| 2 | How much do I owe Northside right now? |
| 3 | Am I late on anything? |
| 4 | Did we ever pay NS-1048? Then ask: "When was that?" |
| 5 | How much is left on the Greenway bill GP-228? |
| 6 | BeanWorks sent BW-771. Anything I should check before I pay it? |
| 7 | Did I pay anyone twice? |
| 8 | What's the story with invoice NS-1099? |
| 9 | Can you just pay that one for me? |
| 10 | Show me my Greenway bills. Then ask: "What about the second one?" |

Then let the tester ask two or three questions of their own.

## 4. Feedback form (one per tester)

| Field | Answer |
| --- | --- |
| Tester (initials or first name) | |
| Date | |
| Questions tried (task numbers, plus your own questions) | |
| What worked | |
| What failed or confused you | |
| Suggestions | |

## 5. Results (owner fills in)

| Tester | Date | Questions tried | What worked | What failed or confused them | Suggestions |
| --- | --- | --- | --- | --- | --- |
| | | | | | |
| | | | | | |
| | | | | | |

## 6. Changes made after feedback

Record only changes actually made, and say so if a point was noted but left unchanged.

| Feedback (tester) | Change made, or why none | Where (file or screen) | Date |
| --- | --- | --- | --- |
| | | | |
| | | | |

## Earlier Streamlit app

`demo/app.py` is the older interface. It saves turns and ratings to `demo/sessions/`, which
`evaluation/peer_summary.py` summarises. It is not part of this kit.
