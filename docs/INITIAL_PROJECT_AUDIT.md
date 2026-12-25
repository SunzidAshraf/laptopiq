# Initial Project Audit

Audit date: 23 December 2026. Figures were measured from the files.

## 1. What was audited

| File | Content |
|---|---|
| `scrape.ipynb` | Collects laptop specs and reviews from Notebookcheck |
| `Data_Cleaning.ipynb` | Cleans, merges, deduplicates and imputes the data (Spark) |
| `vector_db_ann_retrieval_final.ipynb` | Chunking, embeddings, Qdrant, benchmark of five FAISS indexes |
| `imputed_dataset.csv` | Final dataset, 71 MB |
| `CSE488_Final_Project_Report` | Course project report (PDF and DOCX) |

**Origin.** The dataset was made by four other students for their CSE488 course project, and is used with their
permission. It combines Notebookcheck reviews with
a public laptop listing dataset (prices in Indian rupees). LaptopIQ's application code is new.
The original files are read-only inputs and are not modified.

## 2. Existing architecture

```mermaid
flowchart LR
  A[Notebookcheck scrape<br/>2,088 rows] --> C[Clean and merge<br/>10,098 rows]
  B[Public listings<br/>8,198 rows] --> C
  C --> D[Deduplicate<br/>MinHash LSH]
  D --> E[KNN imputation]
  E --> F[(imputed_dataset.csv<br/>8,485 rows)]
  F --> G[127,996 text chunks]
  G --> H[BGE-base embeddings]
  H --> I[Qdrant]
  H --> J[Five FAISS indexes]
```

**Still needed for LaptopIQ:** structured search, a database, an API, a recommendation engine,
conversation, a frontend, and any test of whether recommendations are relevant.

## 3. Dataset overview

- 8,485 rows and 27 columns; ids are unique.
- 1,894 laptops come from Notebookcheck (ids below 411111), 6,591 from the public listings.
- 82 brands after merging spellings. Largest: Asus 1,857, Lenovo 1,811, HP 1,521, Dell 858, Acer 814
  (counts after cleaning).
- Operating systems: Windows 92%; DOS, ChromeOS, macOS, Linux and others make up the rest.
- No image, product link, stock status or release date columns.

**Prices** are in USD, converted at fixed rates (EUR x 1.16, INR x 0.010) and rounded to the nearest
5. They are launch or listing prices, not current ones. The original currency amount is gone.

## 4. Data quality problems and what was done

| # | Problem | Size | Treatment in LaptopIQ |
|---|---|---|---|
| 1 | Reviews copied from a similar laptop and not marked | 3,243 of 5,137 reviews (63%) | Removed; only a laptop's own review is kept |
| 2 | System RAM appended to GPU names, so it reads as video memory | All public listings | Split off the GPU name |
| 3 | RAM imputed although it was known | 153 rows; the imputed value was wrong in 57 | Real value recovered |
| 4 | Two different RAM sizes stated | 54 rows | Lower value used, marked `conflicting` |
| 5 | Brightness mostly imputed for public listings | 4,341 rows | Dropped unless the text states it |
| 6 | Specs copied from the other source | 57 storage, 253 camera, 19 battery | Set to unknown |
| 7 | Numbers showing imputation rounding noise | 19 prices, 43 weights, 74 dimensions | Set to unknown |
| 8 | Impossible dimensions (mixed units or axis order) | 203 rows | Set to unknown |
| 9 | AMD processors listed with Intel graphics, which cannot exist | 8 rows | GPU set to unknown |
| 10 | Small public listings at about 3 kg | 5 rows | Weight set to unknown |
| 11 | Same model, RAM and storage listed twice | 23 rows | Merged, logged in `removed.csv` |

LaptopIQ writes its own search text from the cleaned columns and does not reuse the course project's code.

## 5. Which data suits which kind of search

| Use | Fields |
|---|---|
| **Structured** (exact filters) | price, brand, CPU maker/family/generation, GPU type, RAM, storage, screen size, resolution, weight, OS |
| **Structured, partial coverage** | refresh rate, panel type, touchscreen, brightness, battery capacity, video memory, core count |
| **Semantic** (meaning) | own summary, pros, cons and review; a description generated from verified specs |
| **Display only** | connectivity, camera, extras |

The database groups variants of a product line (`family`), so results can avoid showing five
near-identical laptops. The rule is a heuristic based on model names, so some groups are too broad:
"Asus VivoBook 15" covers 193 listings.

A laptop with an unknown value must not silently pass or fail a filter. It should be left out of
strict results and reported as "unknown".

## 6. Limitations that remain

1. **Some imputed values cannot be detected.** The CSV never marked them. Using the null counts in the
   report, at most this many remain: price 117 (1.4%), weight 195 (2.3%), storage 84 (1.0%), OS 65
   (0.8%). These columns are labelled `likely_observed`, not `observed`.
2. **Own reviews are rare:** 1,894 laptops (22%). Affordable ones are worse: of 586 laptops at or under
   $984 with 16 GB RAM and a dedicated GPU, only 14 have one. Strengths and weaknesses for the
   rest must come from specs.
3. **GPU type is unknown for 11%,** mostly listings that say only "AMD Radeon" or "Intel Arc".
4. **Battery capacity exists only for Notebookcheck laptops.** Battery life is not in the dataset.
5. **No performance benchmarks.** CPU and GPU suitability can only use tiers derived from names.
6. **Possible bias:** the sources differ in market, price basis and detail, so laptops with richer data
   could rank higher for that reason alone. The evaluation must check this.

## 7. Publishing

`data/processed/` is git-ignored. It contains Notebookcheck review text, which is third-party content
and should not be committed to a public repository.
