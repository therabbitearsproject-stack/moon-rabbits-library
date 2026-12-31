<img src="logos/family-badge.svg" alt="M-R, the Moon Rabbit family badge" width="140">

# The Moon Rabbit's Library

Scan your books and video games, share the shelf with family, and stop buying doubles. No account needed: each library opens with its own private link.

Live site: https://therabbitearsproject-stack.github.io/moon-rabbits-library/

## How it works

- Anyone can start a library. It gets two secret links: one that can add and change items, and one that can only look.
- Whoever has a link can open that library. Nobody can list or guess the others.
- Links can be replaced, which locks out the old ones. A lost link cannot be recovered.
- Barcodes are looked up in this order: ones people here have already confirmed, then Open Library and Google Books for books, UPCitemdb for games and movies (about 100 free lookups a day, shared by everyone), and MusicBrainz for albums.
- When someone fixes a barcode, the product details are remembered for everybody. Who owns it is not.

## What is here

| Folder | Contents |
| --- | --- |
| `docs/` | The live site, published by GitHub Pages. Pushing to `main` updates it |
| `docs/backend.js` | Storage, links and barcode lookup |
| `docs/config.js` | Which Supabase project to use. Both values are safe to be public |
| `database/setup.sql` | The tables and privacy rules. Run it in the Supabase SQL editor after changing it |
| `site/` | The earlier version that runs inside Claude, with cover and shelf photos |
| `logos/` | Logo options and their source files. The site uses option 1, with `family-badge.svg` in the footer |
| `tests/` | Checks for the privacy rules and both sites |

Never put the Supabase secret key or the database password in this repo.

## Running the tests

They need a local Postgres, never the real database. Load `tests/local-postgres.sql`, then `database/setup.sql` without its `create extension` line.

```
pip install psycopg2-binary playwright pillow
playwright install chromium
export DATABASE_URL="host=localhost user=web dbname=postgres"
cd tests
python test_privacy.py
python test_live_site.py
```

Start each run with an empty database.
