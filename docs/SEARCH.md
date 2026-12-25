# How the search works

A request such as *"quiet 14 inch laptop under $900 with 16GB RAM"* is handled in four steps.

1. **Read.** Fixed rules turn numbers and names into filters. What is left ("quiet") is searched as text.
   Everyday phrases are first put in reviewers' words: "no noise in the library" becomes "quiet".
2. **Filter.** SQL keeps only laptops that meet every filter.
3. **Rank.** Word search and meaning search each order the remaining laptops, and the orders are merged.
4. **Explain.** The result says which filters were used, what was assumed, and what is not known.

No language model is involved in the search, so the same request always gives the same result.

| File in `backend/laptopiq/search/` | Job |
|---|---|
| `query.py` | Request to filters, wishes and search text |
| `concepts.py` | Everyday phrases in reviewers' words |
| `filters.py` | Filters to SQL, nearest options when nothing matches |
| `vectors.py` | Meaning vectors, made once and stored |
| `engine.py` | Runs the steps and merges the rankings |
| `evaluate.py` | Measures the methods against each other |

## Rules

- **Numbers are never decided by similarity.** Price, RAM, size and weight are only checked by SQL.
- **Unknown never counts as a match.** Those laptops are left out and counted, so the user can be told.
- **Vague words are wishes, not filters.** "Light" and "cheap" move laptops up and never remove one.
- **Complaints are never searched.** "Loud fan" and "quiet fan" look alike to a computer, so only what
  reviewers praised is indexed. Cons can still be shown.
- **Quoted praise is copied word for word** from the laptop's own review.
- **Finding is not recommending.** The order shows how well a laptop matches the words. How well it suits
  a use is scored separately, see [the chatbot](CHATBOT.md).

## Merging

Each ranking gives a laptop `1 / (60 + position)`, and the points are added (reciprocal rank fusion).
Word search counts only when a review contains **every** word of the text. Otherwise meaning search
decides alone. Without vectors, word search accepts any of the words.

Only one laptop per product line is listed. The others are counted as similar models.

## Results

Run `python -m laptopiq.search.evaluate` to repeat them. The requests are in
`evaluation/search_queries.json`.

**Spec requests** (12, such as "RTX 4060 laptop under $1300"): share of the top 10 that meets every condition.

| Method | Meets every condition |
|---|---|
| Word search only | 22% |
| **Filters + ranking (used)** | **100%** |

**Opinion requests** (such as "quiet fans"): share of the top 10 that is right (precision at 10). Each
request was written in the reviewers' words ("direct") and in other words ("reworded").

| Method | Direct | Everyday, known phrases | Everyday, new indirect phrases |
|---|---|---|---|
| Word search only | 0.86 | 0.26 | 0.15 |
| Meaning search only | 0.73 | 0.36 | 0.33 |
| Both merged | 0.89 | 0.36 | 0.33 |
| **Merged + everyday phrases (used)** | **0.89** | **0.63** | **0.34** |
| A random reviewed laptop | 0.19 | 0.19 | 0.19 |

Each column has 22 requests on the same 22 topics.

A full search takes about 15 to 20 ms (median) on a laptop processor, without network calls.

**How to read this**

- **The phrase list only helps with phrases it knows.** The "known" requests were written just before the list, by
  the same author, and share words with it. The "new" ones were written after the list was final, and the list
  was not changed afterwards. There the gain is close to nothing.
- The new requests are very indirect, such as "my baby wakes up easily so it can't hum" for quiet fans. Real
  requests will be a mix, so expect a result between the two columns.
- On two older sets of reworded requests, known when the list was written, the scores are 0.68 and 0.64
  (0.51 and 0.35 without the list).
- The merging rule was chosen on 12 of the requests. The other 10 were written afterwards to check it.
- Plain word search that accepts any word scored 0.89 on the direct requests, but still 0.25 on reworded
  ones. The gain from merging is that one method handles both kinds.
- Indirect wording is the weak point of this search. The optional AI step in
  [the chatbot](CHATBOT.md) is meant for this. These numbers are without it.
- About 1 in 10 results for direct requests, and 1 in 5 for indirect ones, are also criticised for the same
  point in the review.
- "Right" is decided by patterns on the pros and cons, not by a person. The requests and patterns were
  written by the AI assistant used on this project. Praise the patterns miss counts as wrong.
- Spec requests use the same definitions in the test and in the rules, for example that "14 inch" means
  13.7 to 14.7. The 100% shows that filters are applied correctly, not that every request is understood.

## Limits

- Only 1,894 of the 8,462 laptops have a review, and those cost about $2,000 on average. Requests about
  noise, comfort or battery life can only find those laptops.
- Prices are from the dataset and are not current. Taka is converted at an assumed 122 per dollar.
- "RTX 4060 or better" uses this project's own order of NVIDIA cards, and "similar to a MacBook" is not
  supported yet. Both are said in the result.
- Battery life in hours is not in the data, only capacity in Wh for reviewed laptops.
- The rules read English. Unusual wording can be missed, which is why the filters are shown.
- A warning appears when no review is close to the request, but some nonsense still passes it.
