# The Moon Rabbit's Library

A home library site. Scan barcodes, photograph covers or whole shelves, and see who in the family already owns something before buying it twice.

## What it does

- Adds books, audiobooks, albums, video games, movies and TV by barcode, cover photo, shelf photo, typing or an imported list
- Keeps separate libraries, each with its own people
- Warns about duplicates across people, editions and libraries
- Has a check-only mode for use in a store
- Tracks loans, a want list and where things live
- Exports everything to CSV

## What is here

| Folder | Contents |
| --- | --- |
| `site/index.html` | The whole site in one file |
| `logos/*.svg` | The four final logo options. The site uses option 1, the open book controller |
| `logos/canvas/` | Source files of every logo concept |
| `tests/` | Browser test with stand-in data |

## How it runs

The live site is a Claude artifact. It does not update from this repo, so a change has to be made in both places.

It uses services that Claude provides to the page: `db` for storage, `sample` for lookups and photo reading, `camera` and `downloads`. Opened anywhere else, the page loads but cannot save or look anything up. Running it as a regular website would need its own database, sign-in and lookup services.

Library data is stored with the live site and is never kept in this repo.

## Running the test

```
cd tests
npm install --no-save @zxing/library@0.21.3
pip install playwright pillow
playwright install chromium
python test_site.py
```
