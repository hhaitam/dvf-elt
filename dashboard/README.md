# Power BI dashboard

Three pages on 813,324 home sales of 2025, built on the silver table of this project.

![Overview: median price per m² in France](images/page-1.png)
![Comparing seven cities](images/page-2.png)
![Three findings](images/page-3.png)

## What it shows

- €200,000 buys about 167 m² of flat in Saint-Étienne and 21 m² in Paris, at median prices.
- In Toulouse, flats under 30 m² cost 50% more per m² than flats of 50 to 79 m². In Paris the gap is 1%.
- July is the busiest month, with 67% more sales than May, while the monthly median price
  stays between €2,515 and €2,667 per m².

## Open it

You need Power BI Desktop (free, Windows only) and the project database filled by the pipeline.

```bash
pip install -e ".[export]"
python -m dvf_elt.export.export_dashboard   # writes three Parquet files to dashboard/data
```

Then open `dvf-dashboard.pbip`. In **Transform data > Edit parameters**, set `DossierDonnees` to
the full path of your `dashboard/data` folder, and refresh.

The report is saved as a Power BI project (PBIP): the model, measures and pages are text
files, so changes can be reviewed in a pull request.

## Data model

A star schema with one fact table and two dimensions:

| Table | One row is | Rows |
|---|---|---|
| `ventes` | one sale of a single house or flat | 813,324 |
| `communes` | one commune (or district of Paris, Lyon, Marseille) | 30,383 |
| `calendrier` | one day of 2025 | 365 |

The nine DAX measures are in
[`ventes.tmdl`](dvf-dashboard.SemanticModel/definition/tables/ventes.tmdl).

## Choices and limits

- **Medians, not averages**: a few extreme sales pull the average up to €3,211 per m²,
  against a median of €2,595.
- **Single homes only**: sales of several homes are left out, so the figures differ slightly
  from the gold table.
- **Extreme prices removed**: 3,526 sales under €100 or above €30,000 per m².
- **Small samples hidden**: city prices stay empty under 30 sales.
- **Coverage**: DVF does not include Bas-Rhin, Haut-Rhin, Moselle or Mayotte. The map and the
  regions chart show mainland France only.
- **Fixed text**: the sentences on page 3 describe 2025 and do not change with the data.

Source: DVF (geo-dvf), data.gouv.fr. Commune data: geo.api.gouv.fr.
