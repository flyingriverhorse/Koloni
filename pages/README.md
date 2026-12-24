# pages

The root of https://koloni.skyulf.com, published by `.github/workflows/docs.yml` to the
`gh-pages` branch. Everything here but this README is copied as it is; the guide is built from
`docs/` and added as `manual/` (not kept here).

| File | What |
|---|---|
| `index.html`, `site.css`, `scene.js` | The landing page, plain files with no build; links into `manual/` |
| `assets/hive/` | The two films that move with the scrolling: `work` at the top, `tour` lower down, and each once more upright for a phone. Numbered pictures, one at each stop, and `film.json` (when each is, and where the things in it stand); all made by `scripts/brand/hive.py`, one command that is in its first lines |
| `assets/ways/` | Screenshots, copies of `docs/images/` under the same names: take one anew there, then copy it over |
| `assets/` | The logo, the share card, the run in the repo's README (`real-run.gif`) and the fonts (OFL, licence in `assets/fonts/OFL.txt`) |
| `CNAME` | The custom domain; without it each publish would drop the domain from Settings → Pages |
| `robots.txt` | Lets every crawler in; names both sitemaps |
| `sitemap.xml` | The root and `manual/` (Zensical writes `manual/sitemap.xml` with every page) |
| `.nojekyll` | Tells Pages not to run Jekyll, so folders starting with `_` are served |

The questions are in `index.html` twice, once for readers and once for search engines (`FAQPage`): change both.
The guide's own 404 page takes the place of any `404.html` here.

The share card `assets/og.jpg` is drawn from `scripts/og-image.html`; after changing it run `node scripts/og-image.mjs` from the repo root.
