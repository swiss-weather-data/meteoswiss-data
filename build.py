"""Turn the MeteoSwiss local forecast (open data) into one small JSON file per post code.

Usage: python build.py [output folder]     (default: site)
Needs only the Python standard library.
"""
import csv
import io
import json
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = 'https://data.geo.admin.ch'
COLLECTION = 'ch.meteoschweiz.ogd-local-forecasting'
PUBLISHED = 'https://swiss-weather-data.github.io/meteoswiss-data/3011.json'
USER_AGENT = 'meteoswiss-data (+https://github.com/swiss-weather-data/meteoswiss-data)'

# MeteoSwiss parameter -> name in the JSON files. Days are Swiss calendar days.
PARAMETERS = {
    'jp2000d0': 'symbol',
    'tre200px': 'temperature_max',
    'tre200pn': 'temperature_min',
    'rka150p0': 'precipitation',
}
POST_CODE = '2'  # point_type_id of post codes (1 = stations, 3 = points of interest)

# If the result looks incomplete, the script stops and the last published version stays online
MIN_POST_CODES = 3000
MIN_DAYS = 6


def download(url, tries=3):
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except OSError as error:
            if attempt == tries:
                raise
            print(f'Retrying {url}: {error}')
            time.sleep(5 * attempt)


def read_csv(data):
    """Rows of a MeteoSwiss CSV file, without the header."""
    return list(csv.reader(io.StringIO(data.decode('latin-1')), delimiter=';'))[1:]


def newest_run(items):
    """Newest forecast run for which all parameters are already online: (run, {parameter: url})."""
    runs = {}
    for item in items['features']:
        for name, asset in item['assets'].items():
            match = re.search(r'\.(\d{12})\.(\w+)\.csv$', name)
            if match and match[2] in PARAMETERS:
                runs.setdefault(match[1], {})[match[2]] = asset['href']
    complete = [run for run, urls in runs.items() if len(urls) == len(PARAMETERS)]
    if not complete:
        raise SystemExit('No complete forecast run found')
    return max(complete), runs[max(complete)]


def published_run(url):
    """Forecast run that is online now, e.g. 202612280900. Empty if unknown."""
    try:
        return re.sub(r'\D', '', json.loads(download(url, tries=1))['updated'])[:12]
    except (OSError, ValueError, KeyError):
        return ''


def choose_points(rows):
    """One point per post code: {point_id: (post code, name)}.

    A post code can have several points, one per village. The main one ends in 00.
    """
    points = {}
    for row in rows:
        point_id, point_type, post_code, name = row[0], row[1], row[3], row[4]
        if point_type == POST_CODE and post_code:
            points[post_code] = min(points.get(post_code, (point_id, name)), (point_id, name))
    return {point_id: (post_code, name) for post_code, (point_id, name) in points.items()}


def collect(tables, points, today):
    """{point_id: {date: {name: value}}} from today on."""
    result = {}
    for parameter, rows in tables.items():
        for row in rows:
            point_id, point_type, date, value = row[:4]
            day = f'{date[:4]}-{date[4:6]}-{date[6:8]}'
            if point_type != POST_CODE or point_id not in points or day < today:
                continue
            try:
                number = float(value)
            except ValueError:
                continue  # no value
            entry = result.setdefault(point_id, {}).setdefault(day, {})
            entry[PARAMETERS[parameter]] = int(number) if parameter == 'jp2000d0' else number
    return result


def build(output, base=BASE, now=None, min_post_codes=MIN_POST_CODES, published=PUBLISHED):
    now = now or datetime.now(ZoneInfo('Europe/Zurich'))
    items = json.loads(download(f'{base}/api/stac/v1/collections/{COLLECTION}/items?limit=100'))
    run, urls = newest_run(items)
    online = published_run(published)
    if run < online:
        # Happens when the data portal has problems and returns an old list. Write nothing, keep what is online.
        print(f'Newest run found is {run}, but {online} is already online: nothing to publish')
        return
    points = choose_points(read_csv(download(f'{base}/{COLLECTION}/ogd-local-forecasting_meta_point.csv')))
    tables = {parameter: read_csv(download(url)) for parameter, url in urls.items()}
    values = collect(tables, points, today=now.strftime('%Y-%m-%d'))

    updated = f'{run[:4]}-{run[4:6]}-{run[6:8]}T{run[8:10]}:{run[10:12]}:00Z'
    files = {}
    for point_id, days in values.items():
        post_code, name = points[point_id]
        forecast = [
            {'date': day, **{key: entry[key] for key in PARAMETERS.values()}}
            for day, entry in sorted(days.items())
            if len(entry) == len(PARAMETERS)
        ]
        if len(forecast) >= MIN_DAYS:
            files[post_code] = {
                'post_code': post_code,
                'name': name,
                'updated': updated,
                'source': 'MeteoSwiss',
                'forecast': forecast,
            }
    if len(files) < min_post_codes:
        raise SystemExit(f'Only {len(files)} complete post codes, expected at least {min_post_codes}')

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for post_code, content in files.items():
        text = json.dumps(content, ensure_ascii=False, separators=(',', ':'))
        (output / f'{post_code}.json').write_text(text, encoding='utf-8')
    # Other four-digit numbers get an empty forecast, so that a request for them is not an error
    for number in range(1000, 10000):
        if str(number) not in files:
            (output / f'{number}.json').write_text(f'{{"post_code":"{number}","forecast":[]}}', encoding='utf-8')
    page = Path(__file__).with_name('index.html').read_text(encoding='utf-8')
    (output / 'index.html').write_text(page.replace('{{updated}}', updated), encoding='utf-8')
    print(f'{len(files)} post codes, forecast run {updated}')


if __name__ == '__main__':
    build(sys.argv[1] if len(sys.argv) > 1 else 'site')
