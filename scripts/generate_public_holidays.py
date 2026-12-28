"""Generate the dbt seed seeds/public_holidays.csv (national public holidays per bidding zone).

Run it once, and again only when the covered years change:
    python scripts/generate_public_holidays.py
The CSV is committed and loaded by dbt as a seed, so the daily pipeline does not
depend on the holidays package.

Scope: national holidays only. Regional holidays (e.g. German state holidays) are left
out, because one bidding zone covers the whole country. DE_LU uses Germany's holidays.
"""

import csv
from pathlib import Path

import holidays

YEARS = range(2023, 2028)          # the same years as dim_date
ZONES = {"DE_LU": "DE", "FR": "FR", "ES": "ES", "BE": "BE"}   # bidding zone -> country
OUT = Path("seeds/public_holidays.csv")


def main():
    rows = []
    for zone, country in ZONES.items():
        country_holidays = holidays.country_holidays(country, years=YEARS)
        for day, name in sorted(country_holidays.items()):
            rows.append({"date": day.isoformat(), "bidding_zone": zone, "holiday_name": name})

    with OUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["date", "bidding_zone", "holiday_name"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} holidays to {OUT}")
    for zone in ZONES:
        print(f"  {zone}: {sum(r['bidding_zone'] == zone for r in rows)}")


if __name__ == "__main__":
    main()