# Swiss weather forecast by post code

Turns the [local forecast](https://opendatadocs.meteoswiss.ch/e-forecast-data/e4-local-forecast-data) from the MeteoSwiss open data into one small JSON file per Swiss post code. Made for the TRMNL plugin [MeteoSwiss Forecast](https://github.com/naokipeter/trmnl-meteoswiss-forecast).

Example: <https://swiss-weather-data.github.io/meteoswiss-data/8050.json>

```json
{
  "post_code": "8050",
  "name": "Zürich",
  "updated": "2026-12-28T09:00:00Z",
  "source": "MeteoSwiss",
  "forecast": [
    { "date": "2026-12-28", "symbol": 14, "temperature_max": 9.4, "temperature_min": 5.9, "precipitation": 1.1 }
  ]
}
```

| Field | Meaning | MeteoSwiss parameter |
|---|---|---|
| `updated` | Time of the forecast run (UTC) | |
| `date` | Swiss calendar day, starting today | |
| `symbol` | Number of the [weather symbol](https://www.meteoswiss.admin.ch/weather/weather-and-climate-from-a-to-z/weather-symbols.html) | `jp2000d0` |
| `temperature_max`, `temperature_min` | Highest and lowest temperature in °C | `tre200px`, `tre200pn` |
| `precipitation` | Total precipitation in mm | `rka150p0` |

If a post code covers several places, the main one is used. Four-digit numbers without a forecast, e.g. 3000, return an empty `forecast` list.

## How it works

Once an hour, [cron-job.org](https://cron-job.org) starts a [GitHub Action](.github/workflows/publish.yml), because GitHub's own schedule skips many runs and only serves as a backup. The action runs [`build.py`](build.py), which downloads four files from MeteoSwiss and writes the JSON files. They are published to GitHub Pages without being committed. If something is missing or incomplete, the script stops and the last version stays online. A newer forecast is never replaced by an older one.

A [second action](.github/workflows/keep-active.yml) makes an empty commit about once a month, because GitHub switches off schedules in public repositories after 60 days without activity.

Run it yourself (Python 3.9 or newer, no packages needed):

```
python build.py site
python -m unittest discover -s tests
```

## Source

Source: MeteoSwiss ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), reformatted. This is an unofficial copy. It is not affiliated with or endorsed by MeteoSwiss.
