# pages

The root of https://koloni.skyulf.com, published by `.github/workflows/docs.yml` to the
`gh-pages` branch. Everything here but this README is copied as it is; the guide is built from
`docs/` and added as `manual/` (not kept here).

| File | What |
|---|---|
| `index.html`, `site.css`, `scene.js` | The landing page, plain files with no build; links into `manual/`. `scene.js` draws the comb and the bee live behind the whole page; a section's `data-shape` names the shape it takes there, and where it is empty the comb goes out of sight |
| `page.js` | The film's button and chapters, and the commands' **Copy** |
| `assets/run.webm`, `run.jpg` | The film, a real run without sound, and its first picture. The chapters' seconds are in `page.js`. `python -m http.server` cannot jump in a film (it knows no ranges); GitHub Pages can |
| `assets/source-control.webp`, `assets/stills/` | A cut of `docs/images/source-control.png`; the pictures of the cards |
| `assets/three/` | The part of three.js that `scene.js` uses, made by `scripts/brand/three.mjs` (its command is in its first lines), and its licence |
| `assets/ways/` | Screenshots, copies of `docs/images/` under the same names: take one anew there, then copy it over |
| `assets/` | The logo, the share card, the run in the repo's README (`real-run.gif`) and the fonts (OFL, licence in `assets/fonts/OFL.txt`) |
| `CNAME` | The custom domain; without it each publish would drop the domain from Settings → Pages |
| `robots.txt` | Lets every crawler in; names both sitemaps |
| `sitemap.xml` | The root and `manual/` (Zensical writes `manual/sitemap.xml` with every page) |
| `.nojekyll` | Tells Pages not to run Jekyll, so folders starting with `_` are served |

The questions are in `index.html` twice, once for readers and once for search engines (`FAQPage`): change both.
The guide's own 404 page takes the place of any `404.html` here.

The share card `assets/og.jpg` is drawn from `scripts/og-image.html`; after changing it run `node scripts/og-image.mjs` from the repo root.
