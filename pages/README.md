# pages

The root of https://koloni.skyulf.com, published by `.github/workflows/docs.yml` to the
`gh-pages` branch. Everything here but this README is copied as it is; the guide is built from
`docs/` and added as `manual/` (not kept here).

| File | What |
|---|---|
| `index.html`, `site.css`, `scene.js` | The landing page, plain files with no build; links into `manual/` |
| `assets/hive/` | The scene at its top: numbered pictures and `anchors.json`, all made by `scripts/brand/hive.py` (the command is in it) |
| `assets/` | Its pictures, the video of a real run, the logo and the fonts (OFL, licence in `assets/fonts/OFL.txt`) |
| `CNAME` | The custom domain; without it each publish would drop the domain from Settings → Pages |
| `robots.txt` | Lets every crawler in; names both sitemaps |
| `sitemap.xml` | The root and `manual/` (Zensical writes `manual/sitemap.xml` with every page) |
| `.nojekyll` | Tells Pages not to run Jekyll, so folders starting with `_` are served |

The share card `assets/og.jpg` is drawn from `scripts/og-image.html`; after changing it run `node scripts/og-image.mjs` from the repo root.
