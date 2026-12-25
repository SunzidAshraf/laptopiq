# How the chatbot works

```mermaid
flowchart LR
  U[Message + state] --> R[Read: rules find the use,<br/>filters, wishes, opinions]
  R -.words left unread.-> L[AI picks from<br/>a fixed list]
  L -.-> M
  R --> M[Merge with earlier conditions]
  M --> F[SQL filters]
  F --> S[Review search]
  F --> P[Fit score for the use]
  S --> O[Merged order]
  P --> O
  O --> T[Answer text from the facts]
  T -.optional.-> A[AI rewording<br/>+ fact check]
```

| File in `backend/laptopiq/` | Job |
|---|---|
| `chat.py` | The conversation: follow-ups, comparing, answers |
| `language.py` | Spelling mistakes and Bangla words |
| `simulate.py` | Simulated users that check the answers |
| `recommend.py` | Fit score and the weights for each use |
| `tiers.py` | Speed order of graphics cards and processors |
| `reading.py` | Optional AI step that reads indirect requests |
| `wording.py` | Optional AI rewording and its fact check |
| `llm.py` | Connection to the AI service |
| `api.py` | Web API; also serves the page from `frontend/dist` |

## What it understands

- **Needs:** use, budget in dollars or taka, brand, RAM, storage, screen, weight, graphics, processor,
  and opinions that reviewers write about, such as a quiet fan.
- **Follow-ups:** "cheaper", "lighter", "more powerful", "only HP", "any brand", "show more", "remove OLED",
  "compare the first two", "how heavy is the second one?", "start over".
- **Counts:** "how many are from Asus?", "which brands do you have?".
- **Questions about the list:** "which is the lightest?", "is it good for gaming?", "how much RAM?", "what
  did I ask for?".
- **Local wording:** "50 hajar", "80k er moddhe", "1 lakh 20 hajar", common words in Bangla script, and
  spelling mistakes such as "labtop". Every correction is shown.
- **Not in the data:** shops, stock, warranty, used laptops and today's prices. It says so.
- **General questions** ("is 8GB enough for programming?"): it says it cannot judge that, and searches instead.

### When it does not know

It says so instead of showing laptops anyway (`laptopiq/scope.py`, fixed rules, no AI):

| Message | Answer |
|---|---|
| Other topics: "who won the world cup", "best phone under 20000 taka" | "I don't know …", no laptops, search unchanged |
| Laptop facts that are not in the data: FPS, resale value, release dates, failure rates, future prices | "I don't know. My data has no …" |
| Repairs and set-up: "how do I fix my broken screen" | It says it doesn't know, because a wrong guess could do harm |
| A maker or Apple chip that is not in the data: "Walton", "M9" | "I have no Walton laptops in my data." |
| One laptop: "is it noisy?" | Quotes its own review, or says the review doesn't mention it or there is none |
| Only part of the message makes sense | "I don't know what to do with “…”, so I left that out", then the results |

Measured once on messages written after the rules, each sent as a first message and in mid-search:
**77 of 80 off-topic answers were honest** (68 refused, 9 searched but said what they did not understand), and
**35 of 40 real laptop questions were answered** instead of refused. The misses were then fixed, so the same
messages (`off_topic` and `laptop_questions` in `evaluation/search_queries.json`) no longer measure anything
new. In 2,100 simulated conversations no shopper's message was refused. The messages were written by the AI assistant used
on this project, not by real users.

A new condition replaces an older one of the same kind. Every active condition is shown as a tag that
can be removed. Words that were not used are named at the start of the answer.

## Fit score

Each laptop gets 0 to 100 points for graphics, processor, memory, storage, lightness, display and low
price. The use decides how much each part counts:

| Use | Weights |
|---|---|
| Gaming | graphics 50%, low price 18%, processor 14%, memory 12%, storage 6% |
| Programming | processor 30%, memory 28%, low price 15%, lightness 10%, display 10%, storage 7% |
| Machine learning | graphics 42%, memory 24%, processor 18%, low price 10%, storage 6% |
| Editing and design | graphics 24%, processor 22%, memory 20%, display 18%, low price 10%, storage 6% |
| Study | low price 32%, lightness 24%, processor 17%, memory 15%, display 12% |
| Office work | lightness 25%, processor 25%, memory 20%, low price 18%, display 12% |
| Travel | lightness 50%, low price 18%, processor 14%, memory 10%, display 8% |
| Everyday use | low price 42%, processor 18%, memory 15%, display 15%, lightness 10% |
| General use | processor 24%, low price 24%, memory 20%, display 12%, lightness 10%, storage 10% |

- For gaming, machine learning and travel, one part decides (graphics, graphics, weight). Laptops below 35
  points there, or unknown, are listed after all others, however quiet or light they are. If one is still
  first, the answer calls it a weak choice.
- The weights and the speed order are **this project's own choices, not benchmark results**. The page
  says so next to every score.
- An unknown spec earns nothing and is shown as "?".
- A price below 30% of the median for laptops with the same processor family, RAM and graphics type is
  flagged, and earns nothing for being cheap. This applies to three laptops.
- "More powerful" stops rewarding a low price and makes fit count three times as much.

**With an opinion** ("quiet laptop for programming"), only laptops found through the review search are
ranked, and the review match and the fit count equally. Measured on 66 requests, top 5:

| Fit counts | Right (reviewers' words) | Average fit score | Right (other words) | Average fit score |
|---|---|---|---|---|
| Not at all | 0.83 | 51 | 0.64 | 50 |
| **Equally (used)** | **0.80** | **58** | **0.51** | **64** |
| Double | 0.75 | 63 | 0.47 | 68 |
| Four times | 0.56 | 70 | 0.38 | 71 |

Repeat with `python -m laptopiq.search.evaluate`. How "right" is decided is described in
[SEARCH.md](SEARCH.md).

## Simulated users

`python -m laptopiq.simulate` holds random conversations and checks every listed laptop against the raw
database rows. It keeps its own list of what was asked, so it does not trust the chatbot's filters.

Last run: **3,000 conversations, 7,541 messages, 34,911 listed laptops checked, no problems found.** Earlier
runs found real errors that are now fixed, for example "anything but HP" showing only HP, and "1TB" leaving
out laptops listed as 1000 GB.

The simulated users only combine 13 kinds of conditions in fixed wordings. Real people write more freely, so
more natural conversations were written in seven rounds, each before seeing the result, and read by the AI
assistant that also wrote the rules. In the first round about half of the opening messages had something
misread. In the last round (16 conversations, 47 messages) about 6 messages were partly misread, for example
"my MacBook is too expensive" searched for MacBooks. The round before it had a limit read the wrong way round
("doesn't cost more than 700 dollars"). Mistakes from every round were fixed, so these messages no longer
measure anything. **Expect roughly one in eight natural messages to be partly misread**, and check the tags
above the message box.

## Optional AI steps

Without a key, the chatbot uses its fixed rules only. To switch the AI on, copy `.env.example` to `.env` and
fill in `LLM_API_KEY`.

**Reading indirect requests** (`reading.py`). When the rules leave words unread, as in "my toddler
throws things", the message goes to a language model. The model picks from a fixed list of 30 review topics
and 8 uses, here "sturdy build quality".

- Any name that is not in the list is thrown away. The model cannot set a price, filter or brand, or pick a laptop.
- It can still pick a wrong topic. The answer says what was read, and each part is a tag that can be removed.
- Something the user named or ruled out always wins.
- Only the new message is sent, not the conversation, and nothing typed is logged. The page tells users.
- If the service fails or gives no answer within 5 seconds, the rules answer alone. After three failures in a
  row it is not asked for a minute, and when a limit is reached, for as long as the service says.

**Rewording answers** (`wording.py`). Off by default, because it sends every message and makes answers slower.
Set `LLM_REWORD=yes` to use it. The model gets the facts after the laptops are chosen, so it cannot change them.
Its text is thrown away when it has a number that is not in the facts, bolds an unknown name, drops the first
pick or adds a link. The check does not catch every error, such as a wrong opinion without a number.

### Does the reading step help?

Measured on 2026-12-25 with `openai/gpt-oss-120b` on Groq, whole chatbot, share of the top 10 that is right:

| 22 very indirect requests | Rules only | With AI | Random reviewed laptop |
|---|---|---|---|
| Seen before the AI instructions were written | 0.05 | **0.62** | 0.19 |
| Written after the instructions were final | 0.03 | **0.44** | 0.19 |

- The rules find no wish in most of these requests, which counts as 0. Requests in reviewers' words reach 0.89
  without AI.
- **0.44 is the fairer number**, and it still misses many: in 8 of those 22 requests the AI read nothing, for example
  "I translate books for a living" (keyboard) or "my shoulder hurts after a day on campus" (light).
- From 15 messages without a wish, such as "I live in Chittagong", it read nothing, as it should.
- An answer takes about 0.4 seconds longer (median), at most 1.5 in this test.
- The requests were written by the AI assistant used on this project, not by real users, and deliberately hard.
- The instructions were not changed after the measurement.

Repeat the scores without a key: `python -m laptopiq.evaluate_reading --replay`. It uses the saved answers in
`evaluation/ai_answers.json`. Without `--replay` it asks the service again (about 7 minutes).

A free Groq account allowed 100 requests a day and 8,000 tokens a minute, about 10 messages. After that the
chatbot goes on with rules only, so a public site would need a larger plan.

**The rewording step has only been tested with a simulated service.**

## API

`POST /api/chat` with `{"message": "...", "state": {...}}`. Send back the `state` from the last answer;
the server stores no conversations.

| Address | Returns |
|---|---|
| `GET /api/laptops` | One page of 24 laptops. Filters: `q`, `brand`, `cpu`, `os`, `panel` (these four lists repeat the name), `graphics`, `touch`, `reviewed`, `price_min`, `price_max`, `ram_min`, `storage_min`, `screen_min`, `screen_max`, `weight_max`. Also `currency`, `use`, `sort`, `page` |
| `GET /api/laptops/{id}` | Everything known about one laptop, its score for every use, other versions and similar laptops |
| `GET /api/facets` | The values to filter on, with counts |
| `GET /api/health`, `GET /api/profiles`, `/docs` | Status, score weights, interactive documentation |

Input is limited in size and type, column names come from a fixed list, all values are passed to SQL as
parameters, and each address gets 60 messages and 240 page requests a minute. Typed messages are not logged.

Searches take turns, because they share one database connection. Measured with real data on a laptop:
about 20 ms for one user, 150 to 200 ms each with 10 requests at the same moment, and about 1 second with 50.
None of 2,400 answers in these load tests was wrong or failed. The server uses about 340 MB of memory.
Browsing measured the same way: 20 ms, 216 ms and 805 ms, with none of 900 answers wrong.

## Browse and laptop pages

`/laptops` lists all laptops with filters, order and pages. The filters are in the address, so a list can be
bookmarked and the Back button works. `/laptops/{id}` shows one laptop. Both use only the database: no text
search and no AI. The code is in `backend/laptopiq/catalog.py` and `frontend/src/pages/`.

- A laptop whose filtered spec is unknown is left out, and the page says how many were left out for that reason.
- Missing specs say "Not known". Laptops with an unknown value come last when sorting by it.
- Ports, webcam and extras are shown as the listing wrote them. They were not checked.
- "Similar laptops" are other product lines with the same kind of graphics, closest in price, screen size, RAM
  and weight. This is a simple distance on specs, not a quality judgement.
- 14 filter combinations used on the page gave the same counts as direct database queries.

In the chat, a full model name finds that exact laptop, also when it is not on the page. Asking about 1,200 random
laptops and all 206 with names like "m15" by full name returned the right one each time, after a fix: the first
run had 10 of 1,200 wrong, because "m15" was read as an Apple chip.

## Limits

- It understands fixed patterns, not free conversation. Unusual wording can be missed.
- English, plus common shopping words in Bangla. Whole Bangla sentences are not understood.
- "HP or ThinkPad" (a brand or another brand's line) is searched as both at once.
- If two uses are named, only the first is scored, and the answer says so.
- Whether a laptop folds is not in the data, so "2-in-1" searches for a touchscreen.
- Off-topic messages are recognised by fixed rules, so an unusual one can still get laptops as an answer.
- "Similar to a MacBook" is not supported in the chat. A laptop's own page does list similar laptops.
- No independent person has checked the recommendations yet.
- The rate limit is per process and per address, so it would need changes behind a proxy.
