# Captured Dhan market-frame regression fixture

`dhan-full-declared70-actual162.bin` is the 162-byte NSE_FNO market-data frame for security 44184 captured on 13 September 2026. It contains no credentials, WebSocket URLs, account identifiers, or order data. SHA-256: `d9c9fe4d29602c65cfdcd0bacd05738ae3d39e7bf0199b4be8ceaeed276d54e6`.

Source: `data/fno/broker-qualification/rawframes20260913T150406Z/frame-0210.bin`, with source receipt and independent audit in that directory. The response header declares 70 despite the complete 162-byte full layout. The current [official SDK](https://raw.githubusercontent.com/dhan-oss/DhanHQ-py/main/src/dhanhq/marketfeed.py) reads the full packet using its fixed 162-byte layout. The compatibility rule remains restricted to this observed code/segment/declared-size combination, with bounds checks and an explicit quality flag.
