# LaptopIQ

[![Tests](https://github.com/SunzidAshraf/laptopiq/actions/workflows/tests.yml/badge.svg)](https://github.com/SunzidAshraf/laptopiq/actions/workflows/tests.yml)

A chatbot that helps you choose a laptop. Describe what you need in your own words, and it finds matches
among 8,462 laptops, explains each one, and follows up on "cheaper" or "compare the first two". You can also
browse all laptops with filters, and open a full page for each one.

**[Try the live app](https://laptopiq-demo.onrender.com/)** (free hosting: if it is asleep, it takes about a minute to start).

![Demo: asking for a gaming laptop, following up, comparing, browsing and asking about one laptop](docs/images/demo.gif)

The same demo as a [sharper video to download](docs/demo.mp4) (69 seconds, no sound needed).

| Ask in your own words | Compare in the chat |
|---|---|
| ![The chatbot answers "gaming laptop under $1000" with a first pick, prices and scores](docs/images/chat.png) | ![Two laptops side by side in the chat](docs/images/compare.png) |
| **Browse with exact filters** | **One laptop, with every score** |
| ![The list of laptops with filters for budget, brand and RAM](docs/images/browse.png) | ![The page of one laptop with its specs and the reasons for its score](docs/images/laptop.png) |

**Status:** working, with a live app. The live app shows short labels, such as "quiet", in place of the
review text, and runs without an AI model ([how the demo is made](docs/DEMO.md)). Prices come from the dataset and are not today's prices.

## How it works

```mermaid
flowchart TB
  chat["<b>Chat page</b>"] --> read["Read the message with fixed rules"]
  read -- not in the data --> honest["Say so: 'I don't know'"]
  read -. words the rules can't read .-> ai["AI model (optional)"]
  ai -. picks from a fixed list .-> filters
  read --> filters["Exact filters (SQL)"]
  browse["<b>Browse and laptop pages</b>"] --> filters
  data[("8,462 laptops (SQLite)")] --> filters
  filters --> search["Review search: words + meaning"]
  filters --> score["Score with reasons"]
  search --> answer["<b>Answer</b>, written from the facts"]
  score --> answer
```

The server is Python with FastAPI, the pages are React with TypeScript. Browsing uses only the filters and scores.

- **Conditions are exact.** Budget, RAM and other specs are SQL filters, never decided by similarity.
- **Facts are copied, not generated.** Prices, specs and scores come from the data or from fixed formulas.
- **The AI model is optional.** It can read indirect requests, but never chooses a laptop or sets a price.
- **It says when it does not know,** also about specs that are missing in the data.

## Start the chatbot

After the steps under "Build the clean dataset" and "Search" (once), build the page (once, needs Node.js):

```powershell
cd frontend
npm install
npm run build
```

Then start it and open http://localhost:8000:

```powershell
cd backend
.venv\Scripts\python -m laptopiq.api
```

See [how the chatbot works](docs/CHATBOT.md), including its limits.

## Build the clean dataset

Requires Python 3.11 or newer and the original `imputed_dataset.csv`, which is not included here.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m laptopiq.data.build --input "path\to\imputed_dataset.csv"
```

Output goes to `data/processed/`:

| File | Content |
|---|---|
| `laptopiq.db` | SQLite database for the app, with indexes and full-text search |
| `laptops.parquet`, `laptops.csv` | Clean catalogue, without review text |
| `reviews.parquet` | Reviews that belong to their own laptop |
| `removed.csv` | Merged duplicates and the listing each was merged into |
| `quality_report.json` | What was dropped or repaired, and coverage per column |

The build checks the data before writing anything: allowed ranges, contradictory specs, missing
required fields and minimum coverage. If a check fails, it stops and keeps the previous database.

SQLite suits a read-mostly catalogue of this size and needs no server. The schema is plain SQL, but
the full-text index is SQLite-specific and would need replacing in a move to PostgreSQL.

## Search

Prepare meaning search once (about 1 minute; the first run also downloads a 67 MB model), then try it:

```powershell
cd backend
.venv\Scripts\python -m laptopiq.search.vectors --kind reviews --download
.venv\Scripts\python -m laptopiq.search "quiet 14 inch laptop under 900 dollars with 16GB RAM"
```

Numbers and names become exact filters. The other words are matched against what reviewers praised, by
word and by meaning. The result shows every filter that was used, and how many laptops were left out
because a spec is unknown. See [how the search works](docs/SEARCH.md).

## Test

```powershell
cd backend
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m laptopiq.simulate
cd ..\frontend
npm test
```

`laptopiq.simulate` acts as many users and checks every answer against the database.
GitHub runs the tests, the style check and the page build on every push. The simulation needs the dataset, so
it only runs on your own computer.

## Results

| Measured | Result |
|---|---|
| Listed laptops that break a condition, in 3,000 simulated conversations | 0 of 34,911 |
| Top 10 that is right, in reviewers' words | 89% |
| Top 10 that is right, in everyday phrases it knows | 63% |
| Top 10 that is right, in new very indirect wording, whole chatbot | 3% with rules only, 44% with the optional AI step |
| Answer time, one user | about 20 ms |

How these were measured, and what they do not show: [search](docs/SEARCH.md) and
[chatbot](docs/CHATBOT.md).

## Documentation

- [Initial project audit](docs/INITIAL_PROJECT_AUDIT.md)
- [Data dictionary](docs/DATA_DICTIONARY.md)
- [How the chatbot and the browse pages work, with scoring and API](docs/CHATBOT.md)
- [How the search works, with results](docs/SEARCH.md)

## Dataset and license

I got the starting dataset from four students at East West University, who made it for their CSE488 course
project. I was not part of that team, and I use the dataset with their permission. Thank you to them for sharing
it. It combines Notebookcheck reviews with a public list of laptop offers.

The code in this repository is new. I wrote it individually, with AI assistance.

The dataset is not included, because it contains third-party review text. The code is under the
[MIT license](LICENSE), which does not cover the dataset or the laptop data shown in the screenshots and demo.
