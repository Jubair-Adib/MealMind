# Real DU-area food places from OpenStreetMap

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL):
<https://www.openstreetmap.org/copyright>. These files are a derived database and stay under the
ODbL. Each row cites its OSM element in `source_note`.

| File | What it is |
| --- | --- |
| `food_places_osm_2026-12-08_reviewed.csv` | 127 places in the `food_places.csv` import format: 123 `publish=yes`, 4 `publish=no` (check on site first) |
| `review_2026-12-08.csv` | The reviewer's decisions applied to the draft (6 excluded, 4 kept unpublished), with reasons |

What the rows contain: name, category, nearest DU area, point, address and opening hours as
mapped on OSM (OSM data from 2026-12-08). `data_source=public_record`,
`coordinate_method=external_reference` (approximate, not surveyed) and `verified=no` on every
row. There are **no** ratings, reviews, hygiene values, menus or prices: those come only from
students and field work.

## Load them into your own database

```sh
make data-import kind=food_places file=data/osm/food_places_osm_2026-12-08_reviewed.csv admin=<your admin email>          # preview
make data-import kind=food_places file=data/osm/food_places_osm_2026-12-08_reviewed.csv admin=<your admin email> commit=1 # import
```

Or upload the file in **Admin → Imports**. Importing the same file twice changes nothing.

## Make a new draft

`make osm-food-places` (one OpenStreetMap request), review the draft, then
`make osm-review draft=... decisions=... default=publish`. See `docs/DATA_COLLECTION.md` §7.
