# Data Dictionary

Coverage is the share of laptops with a known value. An empty value always means "unknown", never "no".

## Clean catalogue: `laptops.parquet` and table `laptops` (8,462 rows)

| Column | Type | Coverage | Notebookcheck | Public | Description |
|---|---|---|---|---|---|
| `id` | integer | 100% | 100% | 100% | Laptop id; 411111 and above are public listings |
| `source` | text | 100% | 100% | 100% | `notebookcheck` or `kaggle` (public listings) |
| `brand` | text | 100% | 100% | 100% | Manufacturer, spellings merged |
| `model` | text | 100% | 100% | 100% | Full model name |
| `price_usd` | number | >99% | 99% | >99% | Price in USD, converted; not a current price |
| `cpu` | text | 100% | 100% | 100% | Processor text as listed |
| `cpu_name` | text | 100% | 100% | 100% | Short processor name without clocks or chipset |
| `cpu_maker` | text | >99% | 100% | >99% | Intel, AMD, Apple, Qualcomm, MediaTek, Microsoft |
| `cpu_family` | text | 98% | 99% | 98% | For example Core i7, Ryzen 5, M3 |
| `intel_generation` | integer | 64% | 58% | 65% | Generation, only for Intel Core i3/i5/i7/i9 |
| `cpu_cores` | integer | 44% | >99% | 27% | Total cores, when stated |
| `gpu` | text | 99% | 100% | 99% | Graphics name without clocks, drivers or RAM |
| `gpu_type` | text | 89% | >99% | 86% | `dedicated`, `integrated`, or unknown if the name is ambiguous |
| `gpu_vram_gb` | number | 12% | 52% | 0% | Video memory in GB, when stated |
| `ram_gb` | number | >99% | >99% | 100% | Installed system RAM in GB |
| `ssd_gb` | number | 66% | 0% | 85% | SSD size in GB; public listings only |
| `hdd_gb` | number | 16% | 0% | 21% | Hard disk size in GB; public listings only |
| `storage_gb` | number | 99% | 98% | 99% | Total storage in GB (1 TB = 1024); first drive only if marked `at_least` |
| `screen_inches` | number | >99% | 100% | >99% | Screen diagonal |
| `resolution_width` | integer | >99% | >99% | >99% | Horizontal pixels |
| `resolution_height` | integer | >99% | >99% | >99% | Vertical pixels |
| `refresh_hz` | integer | 31% | 79% | 17% | Refresh rate; the highest if several are stated |
| `panel_type` | text | 69% | 98% | 61% | OLED, Mini-LED, IPS, TN or VA |
| `touchscreen` | boolean | 82% | 22% | 99% | Notebookcheck only mentions touch when present, so its other laptops are unknown |
| `brightness_nits` | number | 49% | 100% | 34% | Measured by Notebookcheck, or stated in the listing |
| `battery_wh` | number | 22% | >99% | 0% | Battery capacity in Wh; not battery life, not adapter power |
| `weight_kg` | number | 99% | 100% | 99% | Weight |
| `dimension_height_mm` | number | 97% | >99% | 96% | Thickness |
| `dimension_width_mm` | number | 97% | >99% | 96% | Width |
| `dimension_depth_mm` | number | 97% | >99% | 96% | Depth |
| `os` | text | 100% | 100% | 100% | windows, dos, chromeos, macos, linux, android, eshell |
| `connectivity` | text | 100% | 100% | 100% | Ports and wireless, free text |
| `camera` | text | 97% | 100% | 96% | Webcam, free text |
| `extras` | text | 100% | 100% | 100% | Speakers, keyboard, warranty, free text |
| `has_own_review` | boolean | 100% | 100% | 100% | True if `reviews.parquet` has this laptop |
| `family` | text | 100% | 100% | 100% | Product line without variant codes; a heuristic from the model name |
| `description` | text | 100% | 100% | 100% | Search text generated only from known specs |

Wrongly decoded characters and invisible marks in a few source cells are repaired (`repair_text`).

### Status columns

These say how far a value can be trusted. They are empty when the value is unknown.

| Status | Meaning |
|---|---|
| `observed` | Stated for this laptop, or its source had no gaps in this column |
| `recovered` | Taken from another original column of the same laptop |
| `likely_observed` | Almost certainly original, but a few may be imputed values that cannot be detected |
| `conflicting` | The source states two values; the lower one is used |
| `at_least` | Several drives are listed; this is the size of the first |

| Column | Describes | Counts |
|---|---|---|
| `price_status` | `price_usd` | likely_observed 8,443, unknown 19 |
| `ram_status` | `ram_gb` | observed 8,254, recovered 152, conflicting 54, unknown 2 |
| `storage_status` | `storage_gb` | likely_observed 8,285, at_least 95, unknown 82 |
| `brightness_status` | `brightness_nits` | observed 2,237, likely_observed 1,894, unknown 4,331 |
| `battery_status` | `battery_wh` | likely_observed 1,889, unknown 6,573 |
| `weight_status` | `weight_kg` | likely_observed 6,520, observed 1,894, unknown 48 |
| `dimensions_status` | `dimension_*_mm` | likely_observed 6,293, observed 1,893, unknown 276 |
| `os_status` | `os` | observed 6,568, likely_observed 1,894, unknown 0 |

### Traits in `description`

These are fixed thresholds chosen for this project, defined in `backend/laptopiq/data/describe.py`:
lightweight up to 1.4 kg, heavy from 2.5 kg, compact up to 13.6 inches, large from 17 inches, high refresh
from 120 Hz, high resolution from 1,400 pixel rows, large memory from 32 GB, large storage from 1 TB, large
battery from 70 Wh. A trait appears only when the spec is known. Traits describe specs, not quality.

## Reviews: `reviews.parquet` and table `reviews` (1,894 rows)

Only Notebookcheck laptops. Third-party text: do not publish.

| Column | Description |
|---|---|
| `id` | Laptop id |
| `summary` | One- or two-sentence introduction |
| `pros`, `cons` | Lists separated by a vertical bar |
| `review` | Full review; paragraphs separated by blank lines |

## Original file: `imputed_dataset.csv` (8,485 rows, 27 columns)

Only `summary`, `pros`, `cons` and `review` have gaps (about 39%), because gaps elsewhere were filled by imputation without a marker.

| Original column | Used for |
|---|---|
| `id`, `brand`, `model`, `os`, `connectivity`, `camera`, `extras` | Same-named columns |
| `cpu_full` | `cpu`, `cpu_name`, `cpu_maker`, `cpu_family`, `intel_generation`, `cpu_cores` |
| `gpu_full` | `gpu`, `gpu_type`, `gpu_vram_gb`; for public listings also `ram_gb` |
| `ram_full` | `ram_gb` |
| `ram_capacity_gb` | Not used; the raw text is more reliable |
| `storage` | `storage_gb`, `ssd_gb`, `hdd_gb` |
| `display_full` | Screen size, resolution, refresh rate, panel, touch, stated brightness |
| `display_size_inches`, `display_resolution_width`, `display_resolution_height` | Not used; the raw text is more reliable |
| `display_brightness_nits` | `brightness_nits`, Notebookcheck only |
| `battery` | `battery_wh`, Notebookcheck only |
| `weight_kg`, `dimension_*_mm`, `price_usd` | Same-named columns, after removing detectable imputations |
| `summary`, `pros`, `cons`, `review` | `reviews.parquet`, own reviews only |
