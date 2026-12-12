# Local activation input templates

Copy and complete these templates in the ignored `data/input` directory:

```text
config/templates/instrument_metadata.csv
  -> data/input/instrument_metadata.csv

config/templates/sector_benchmarks.csv
  -> data/input/sector_benchmarks.csv

config/templates/universe_history.csv
  -> data/input/universe_history.csv

config/templates/chartink_scanners.csv
  -> data/input/chartink/scanners.csv

config/templates/enrichment_manifest.csv
  -> data/input/enrichment/manifest.csv

config/templates/local-settings.example.json
  -> data/input/local-settings.json
```

Do not put access tokens, bot tokens, webhook secrets or account passwords in these files. Configure secrets as Windows user environment variables.

Rules:

- `segment` must be `cash`, `ipo`, or `fno`.
- `listing_date` must be ISO `YYYY-MM-DD` or blank.
- Boolean fields must be `true` or `false`.
- `market_cap_cr` must be the reviewed market capitalization in INR crore, not rupees.
- One canonical row per NSE equity symbol. Derivative contract rows belong to the Dhan security-master snapshot, not this metadata file.
- Use the official NSE trading symbol without the `NSE:` prefix.
- Keep source files private; the `data/` directory is excluded by `.gitignore`.
- `universe_history.csv` is required for survivorship-safe historical validation. Current metadata alone is sufficient for live scanning but not institutional walk-forward claims.
- Kensho data must come only from visible signed-in pages, permitted exports, or documented APIs. Do not place browser cookies, session storage, passwords, or copied access tokens in the project.
