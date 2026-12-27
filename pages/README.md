# pages

The root of https://koloni.skyulf.com, published by `.github/workflows/docs.yml` to the
`gh-pages` branch. Everything here but this README is copied as it is; the guide is built from
`docs/` and added as `manual/` (not kept here).

| File | What |
|---|---|
| `index.html`, `site.css`, `scene.js` | The landing page, plain files with no build; links into `manual/`. `scene.js` draws the comb, and over it the message on the first screen, the chat it becomes and, at the last, the bee, live behind the whole page; a section's `data-shape` names the shape it takes there, and where it is empty the comb goes out of sight. Without a graphics card, a script or a wish for motion the page loads none of it and shows the pictures of `assets/stills/` in its place |
| `page.js` | Starts `scene.js` where it may run; the film's button and chapters, the bar's **Get started**, and the commands' **Copy** |
| `assets/run.webm`, `run.jpg` | The film, a real run without sound, and its first picture. The chapters' seconds are in `page.js`. `python -m http.server` cannot jump in a film (it knows no ranges); GitHub Pages can |
| `assets/source-control.webp` | The page of `docs/images/source-control.png` in a window 1200 px wide, with **One column** pressed, cut to its cards |
| `assets/stills/`, `assets/og.jpg` | The still pictures, the cards' and the share card, all taken from the live scene by `node scripts/brand/stills.mjs`: run it after a change to the scene, a tag or the first screen's words. `node scripts/brand/stills.mjs gaps` measures that no cell touches what floats in the middle |
| `assets/three/` | The part of three.js that `scene.js` uses, made by `scripts/brand/three.mjs` (its command is in its first lines), and its licence |
| `assets/` | The logo, the run in the repo's README (`real-run.gif`) and the fonts (OFL, licence in `assets/fonts/OFL.txt`) |
| `CNAME` | The custom domain; without it each publish would drop the domain from Settings → Pages |
| `robots.txt` | Lets every crawler in; names both sitemaps |
| `sitemap.xml` | The root and `manual/` (Zensical writes `manual/sitemap.xml` with every page) |
| `.nojekyll` | Tells Pages not to run Jekyll, so folders starting with `_` are served |

The questions are in `index.html` twice, once for readers and once for search engines (`FAQPage`): change both.
The guide's own 404 page takes the place of any `404.html` here.
