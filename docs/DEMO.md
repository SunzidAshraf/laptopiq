# The public demo

Live at https://laptopiq-demo.onrender.com/.

The dataset contains review text that belongs to its publisher, so the public demo never contains it.
`python -m laptopiq.data.demo` copies the catalogue and replaces every liked or disliked point with one of
58 short labels, such as "quiet" or "dim display". A point that fits no label is left out, and when a
review says both, neither label is kept.

- **The same:** all 8,462 laptops, the filters, the scores, the comparison and the reasons.
- **Different:** no quotes from reviews, and fewer opinions can be searched.
- **Also stored:** an alphabetical list of single words, only used to correct spelling.

The labels come from fixed rules, so a few can be wrong.

## Put it online

The `Dockerfile` needs `data/demo`, which is not in this repository. `render.yaml` describes a free web
service on [Render](https://render.com/docs/free). A free service sleeps after 15 minutes without visitors
and needs about a minute to wake up. No AI key is needed.
