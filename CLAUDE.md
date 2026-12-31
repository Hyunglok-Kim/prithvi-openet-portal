# Prithvi-OpenET-Tower Data Portal — working notes

Web portal for 30 m monthly evapotranspiration (ET) maps made with Prithvi-OpenET-Tower. It opens
on the whole globe, which turns into place facing the regions that have ready-made maps (today five, from
France to the Carmel River area); the rest of the land carries a named background layer from another
global ET product. It zooms from a whole region down to the native 30 m, says at the top of the map
when the view has gone past what is published at a place, shows on a small fixed world map where
data exists, and takes requests for other regions.
`README.md` is the short introduction; this file is the detail a maintainer (human or agent) needs
before changing anything.

**Status (December 2026): public preview.** The portal is live on GitHub Pages
(https://hyunglok-kim.github.io/prithvi-openet-portal/) and embedded on https://hydroai.net/data#et.
Five regions have maps: the Korean Peninsula (since 2026-11-15), France, the mainland and Corsica
(since 2026-11-21), Japan, its main islands and the islands around them (since 2026-12-01), and China,
the mainland with Hong Kong and Macao (since 2026-12-19), each April 2013 to August 2026, 161 months with
none missing (September 2025 was added to the first two on 2026-12-01); and the Carmel River area in
California, made on request (since 2026-11-27). For all but the last the public site reads a **reduced
copy** of the browse tiles — zoom 3–10, about 120 m (China zoom 3–8, about 500 m: the lab head's choice of
2026-12-16, which keeps its copy at 4.2 GB) — plus the native 30 m inside 34 small areas around the
paper's flux-tower sites (eight on the Korean Peninsula, eleven in France, seven in Japan, eight in China). The
Carmel River area is public whole, at 30 m (since 2026-11-28, see "A region made on request"). The
copies come from tile repositories on GitHub Pages (three for the Korean Peninsula, seven for France,
four for Japan, six for China, one for the Carmel River area), because
GitHub Pages cannot hold the full sets (17.6 GB, 49.8 GB and 25.8 GB for the first three) and because
the full 30 m maps are released after the paper is accepted; the full sets are served only inside the lab. A line at
the top of the page says so. The GeoTIFFs are not published. The
**Amazon basin** (January 2022 to August 2026, 721 HLS tiles a month) was a sixth region from 2026-12-19 and
was taken off the public site on 2026-12-20 at the lab head's word ("홈페이지에서 빼라"); it stays on the lab's
copy. See "The Amazon basin, held back" for what stays and how it would come back. The
request backend (`worker/`) is deployed and connected. Lab-internal operations (storage paths, how
the lab hosts its own copy) are documented outside this repository.

## Layout

```
index.html          one page: Explore / Download / Use in code / About the data / Request a region
css/portal.css      warm-light theme shared with the lab's Hampyeong portal (ivory, terracotta, Source Serif 4 + Archivo)
js/config.js        deployment settings (data location, public GeoTIFF address, request email and endpoint)
js/app.js           the app (MapLibre GL + PMTiles + SVG charts), one IIFE, no build step
assets/             land-50m.json — Natural Earth land, cut at the antimeridian (public domain)
                    coverage-world.svg — the small world map in the coverage card (a generated file)
                    logos/ — the marks in the logo strip at the bottom: HydroAI, GIST and NASA (NASA added
                    2026-11-23 at the PI's word, "콜라보레이터 나사야"; NASA.png is drawn from the insignia
                    nasa.gov serves, /wp-content/themes/nasa/assets/images/nasa-logo.svg). The Data page's logo
                    bar under the ET panel repeats the strip: change both
pipeline/           tile and catalog builders (Python + GDAL), run where the GeoTIFFs live, one region per run;
                    make_coverage_map.py draws the coverage picture from the tiles;
                    make_background.py turns a coarse global field into the background layer;
                    make_preview_copy.py makes the reduced copy of the tiles that the public site reads,
                    preview_fine_areas.geojson names the areas that copy keeps at 30 m (the Korean
                    Peninsula's; preview_fine_areas_fr.geojson has France's)
worker/             request-form backend (Cloudflare Worker): src/index.js, wrangler.toml, test.mjs
tests/smoke.py      headless-browser test (Playwright); tile_ref.json holds tile checksums to compare against
                    (card_click.py and scroll_after_click.py: the way in from the lab site's card)
dev_server.py       local preview with HTTP Range support
```

## How the data reaches the map

```
for each region: GeoTIFF per month (any CRS, uint16 x10, band 1 = ET)
  └─ pipeline/build_tiles.py      warp to Web Mercator at the top zoom, average down to the coarsest
       └─ KP_ET_YYYYMM.pmtiles + .json    one file per month: 8-bit numeric tiles + statistics
  └─ pipeline/build_clim.py       monthly means over the training years and their annual sum (native grid)
       └─ KP_ET_clim_MM.pmtiles, KP_ET_clim_annual.pmtiles
  └─ pipeline/make_catalog.py     the region's catalog.json: its layers, its record, a mask of where its maps are
a coarse global ET field from another product (optional)
  └─ pipeline/make_background.py  background/<id>_<layer>.pmtiles + the first catalog's "background" block
any static host with HTTP Range support → browser
```

## Regions

A region is one stretch of land with ready-made maps, made from one set of GeoTIFFs on one grid.
Today: `kp`, the Korean Peninsula (EPSG:5179, files `KP_…`), `fr`, France (EPSG:2154, files
`FR_…`), `jp`, Japan (an Albers equal-area grid made for Japan, without an EPSG code, files `JP_…`;
see "A grid without an EPSG code" below), and `carmel`, a box around the Carmel River watershed in
California (EPSG:32610, files `CARMEL_…`; see "A region made on request" below). Everything about a
region is in **its own catalog**, and nothing in the app names one.

- **Where things are.** The first region's tiles sit at the top of the tile set (`catalog.json`,
  `monthly/`, `clim/`, and the background). Every other region has a folder inside it, named by
  its id, with the same three (`fr/catalog.json`, `fr/monthly/`, `fr/clim/`). The first catalog
  lists the others under `regions` (`[{"id": "fr", "catalog": "fr/catalog.json"}]`;
  `make_catalog.py` finds them by itself), and the app, which is pointed at the first catalog only
  (`dataBase`), fetches them from there. Addresses in a catalog are relative to that catalog. In
  the public copy the regions are in different repositories, and the list says so (see "The reduced
  public copy"). A catalog that cannot be read is left out and the page works with the rest.
- **What a catalog says about its region.** `region`: an id and three names — `name` as a title
  ("Korean Peninsula"), `short` for its button and in front of "mean" ("Peninsula"), `the` inside a
  sentence ("the Korean Peninsula"). `bounds`: the box of its grid. `mask`: a coarse grid (about
  2 km a cell, run lengths) of where its maps have values. The box of a grid takes in a good deal
  of the neighbours — the box around France holds Belgium, Switzerland and much of northern Italy —
  so whether a place "has maps" is asked of the mask (`regionAt` in `app.js`), never of the box. A
  click, the cursor readout, the notes and the cards all go by it.
- **One layer, several regions.** "The annual mean" or "July 2021" is one layer on the map and one
  choice in the controls, whatever regions hold it. A tile is put together from the regions it
  touches (`getDN` → `regionDN`); from zoom 3 on, regions that lie apart never share a tile, so
  that only matters for the few tiles of the far-out globe. The regions' tiles of one layer must
  count in the same step (`dn_step`: 1 mm/month, and 6 mm/year for the annual layer — keep
  `ANNUAL_STEP` the same for every region). A layer that one region lacks is simply empty there,
  and the cards say "no map of this layer" for that region.
- **The cards describe one region at a time.** The mean, the share of land observed, the
  histogram in the legend, the seasonal cycle, the record calendar, the Download list and the code
  examples are one region's: the region in focus (`FOCUS`). The focus follows the map — the region
  the middle of the map is on — and stays with the last one over open sea or the far-out globe.
  A visitor changes it by going there: a button over the map for every region, the same choice
  above the cards ("Region"), the "Go to" list; the lists in the Download and Code tabs change the
  focus without moving the map. `view=<id>` in the address opens on a region.
- **The globe faces all of them.** See "The opening globe".

**A region made on request.** `carmel` (added 2026-11-27) is the first region made for someone who asked
for one: twelve months, October 2024 to September 2025, at 30 m, on the grid of its UTM zone. Two things
set it apart, both written into its catalog by `make_catalog.py`:
- `record.clim` (`--clim-period 2024-10,2025-09`): the months its climatology and annual layers are made
  of. Without it they are the training years (2016–2024) and the layers are means; with one year they are
  that year's maps and that year's total. `climSpan(R)` in `app.js` turns it into words, and everything that
  describes those layers follows the region in focus: the layer labels ("Annual ET, Oct 2024 – Sep 2025",
  "July 2025"), the "Annual mean" button (it reads "Annual total" there), the card, the seasonal-cycle chart
  (one line, the year itself, instead of a year against a mean) and the series at a clicked spot. The
  training-period flag of a month is the model's and stays as it is: 2024's three months are inside it,
  2025's nine are extrapolations. Its climatology is built with `run_layers.sh clim 2024-2025`
  (`build_clim.py` skips the months that do not exist).
- `region.kind` = `request` (`--region-kind request`): the first catalog lists such regions after the
  others, so buttons and sentences name the large ones first.
- The resting globe does not turn for it: `faceRegions()` leaves out the smallest region until the others
  lie within 150° of longitude, so the globe still faces the Korean Peninsula and France (65.4°E; with Japan,
  68.5°E) and the Carmel River mark rests on the far side. It is reached from its button, "Go to" and the coverage card.
- Its source is a request folder in the lab's archive, laid out differently (`maps/CARMEL_ET30m_YYYYMM.tif`)
  and named after the person who asked. On the server `src/carmel/` holds links in the layout the pipeline
  expects and a `SHA256SUMS` with those paths, so no file name, path or catalog field carries the name.
  **Nothing public names the person who asked**: not the catalogs, the repositories, this file or the page.
- **Public at 30 m, whole** (since 2026-11-28, at the lab head's word "카멀강 30 미터 보이게 해"; until then it
  stopped at zoom 10 like the others, with no sample areas). Its public copy is the whole set, made with
  `make_preview_copy.py --max-zoom 12` (one folder, 107 MB; the catalog's `zoom.max` equals `zoom.native` and
  `copy.kind` is `full`). The app takes such a region as full (`regFull`) while the others stay reduced: a second
  click goes on to the native zoom, the readout says "(native)", the note about the finest level never comes up
  there, and the sentences about the preview name it beside the sample areas (`applyPreviewWording`: the hint
  under the map, the About item, the Tiles paragraph). The badge over the map speaks of the region in focus when
  that one is whole ("Public preview · 30 m in all of the Carmel River area") and keeps its old words otherwise
  (`renderPreviewBadge`): one sentence for both was too long and dropped to a row of its own on a 1440 px screen,
  which pushed the map down. Other regions made on request do not follow automatically: whether one goes public
  whole is the lab head's word each time.
- **Its maps were delivered twice.** The first delivery (2026-11-27) left a pixel empty when the month's main
  scenes had no clear view of it; the second (2026-11-28, data version `prototype-2026-11-28`) fills such a pixel
  from the month's other clear scenes and adds a third band, the gap-fill flag (about 2 % of the land in July
  2025, under 0.5 % in the other months; the About tab's "Gaps" says so for this region). The tiles show band 1
  only, as for every region. Rebuilt with the same steps (months, `clim 2024-2025`, background, first catalog,
  public copy); the background tiles came out the same. With one year of maps the annual total exists only where
  all twelve months do, so `make_catalog.py` counts a one-year region's land as its largest layer footprint
  (`land_px`), else a month's share of land observed came out above 100 % (103 % in the first delivery). The
  record calendar caps that share at 100 % as the card always did (the Korean Peninsula has four months at
  100.1 %).
- The notes about what is published name the regions once, in the title: with three regions the body's
  repeat of the list made the note tall enough to cover the "Request this area" button of the popup.

**A grid without an EPSG code (Japan, added 2026-12-01).** The Japanese maps are on an Albers equal-area grid
centred at 36°N, 137°E (standard parallels 30°N and 42°N, GRS80), 71,862 × 76,672 pixels of 30 m, which has no
EPSG code; every file carries it as WKT, so GDAL and rasterio read it as they read any other. `make_catalog.py`
then names the grid by its parameters (`crs_words`: "Albers equal-area (GRS80, centred at 36°N 137°E, standard
parallels 30°N and 42°N; no EPSG code)") and keeps its PROJ string (`source.proj4`); the Download tab shows those
words, and the code examples transform into the file's own `src.crs`, as for every region. The box of that grid in
lon/lat starts at 118.9°E, four degrees west of the westernmost island, over the East China Sea and the Chinese
coast, so Japan's catalog takes its `bounds` from its mask (`--bounds mask`; the grid's own box is kept as
`bounds_grid`): that is the box the page fits, puts the region's mark in the middle of, and looks in first when it
asks whether a place is Japan's. Its maps cover the four main islands and the islands around them, from Rebun in
the north to Yonaguni and Hateruma in the south-west, Tsushima, Oki, Sado and the Izu islands included; the
Ogasawara and Daito islands are not (checked on the annual layer, 2026-12-01). The Korean Peninsula and Japan are
neighbours, so many tiles over the Korea Strait and the East Sea are put together from both (`getDN`, the first
region's pixel first); no place has values in both.

**Regions that come in pieces (China and the Amazon basin, added 2026-12-16).** The student's maps of these two
are not one file a month. China's are one file per province (33: the 31 of the mainland, Hainan among them, and
Hong Kong and Macao; no Taiwan), all on one Albers equal-area grid made for China (WGS84, centred on 0°N 105°E,
standard parallels 25°N and 47°N; no EPSG code), whose box is 161,104 × 166,688 pixels (27 Gpx, some 10.7 Gpx of
land). The Amazon basin's are one file per HLS tile (721 tiles of 109.8 km, each on the grid of its UTM zone, zones
17 to 22), January 2022 to August 2026 (56 months; July and August added on 2026-12-18), computed only for the windows of each tile that touch the
HydroBASINS Amazon basin. A region like that is built from its pieces (`PIECES=1` in its settings; "Building
tiles"): each month is a list of files, and every chunk of the tile grid is warped from the pieces that hold data
in it. **Do not read such a region through one mosaic VRT**: a VRT whose sources have no-data puts them together
pixel by pixel over the whole of each source's box, and reading China's July 2022 once for its histogram had not
finished after 40 minutes (the Amazon's, through warped VRTs of its six zones, no faster). The VRTs exist all the
same (`src/<id>/et_30m/{YYYY}/<PREFIX>_ET30m_{YYYYMM}.vrt`, `make_mosaic_vrt.py`), because a person wants one file
to open for a month and reads a window of it, which is quick; they are what the catalog lists and what the
Download and Code tabs show for these regions (`source.mosaic`, `source.pieces`, a month's size being its pieces'
together). The Amazon's VRT puts its zones on one equal-area grid (Albers, GRS80, centred at 12°S 54°W, standard
parallels 2°S and 22°S) by nearest neighbour, changing no value.
- **HLS tiles overlap**: each reaches about 9.8 km into its eastern and southern neighbours' 100 km MGRS squares,
  and the squares at the edge of a UTM zone reach over into the next zone. Summed tile by tile, those pixels would be
  counted twice in the statistics (53.3 M instead of 45.0 M valid pixels for four neighbouring tiles), so a piece
  marked `own: "mgrs"` counts only the pixels of its own square that lie in its own zone (`own_mask` in
  `build_tiles.py`). The warp takes all of every piece; where two overlap they hold the same maps.
- **The climatology is made piece by piece** (`clim_pieces.py` runs `build_clim.py` on every province or HLS tile;
  pieces never mix pixels, so the layers are the mosaic's), and the climatology layers are then tiled from the lists
  of the pieces' layers, as a month is.
- **Made from the files' 120 m overviews, with 30 m only around the sample areas.** China at zoom 12 everywhere
  would be some 15 Gpx of tiles a month, and reading 30 m was what the NAS could not give: on 2026-12-16 a hundred
  jobs reading 30 m pieces got about 30 MB/s out of it together, most of them waiting on I/O (one file read alone
  runs at 170–250 MB/s), and that evening it answered with read and write errors that failed half the months
  ("TIFFReadEncodedTile() failed", "Error fetching directory count"). The student's COGs carry AVERAGE overviews
  (checked: the 2× and 4× overviews equal the block means of the 30 m pixels to the rounding, 0.05–0.1 mm/month),
  and the 4× one is a contiguous sixteenth of each file. So these regions are built with `--ovr-level 1 --emit-max 10
  --keep <the region's sample areas>`: zoom 3–10 from the 120 m overviews (warped bilinear onto the zoom-10 grid,
  then the usual sums and counts below it), and zoom 11–12 only for the tiles that touch a sample area, warped from
  the 30 m pieces near it. The statistics come from the overviews, each overview pixel counted as the sixteen 30 m
  pixels it stands for (`stats_from` in the sidecar): the mean is the 30 m mean, the percentiles are those of 120 m
  means (a little narrower). Their climatology is tiled from 120 m files (the pieces' climatology, made from the
  overviews), so their settings pass `--count-res 30`: the size the pixels are counted at. Without it a climatology
  pixel counted as one 120 m cell, and on 2026-12-19 the first catalogs said China's months covered 800–1600 % of
  its land and the Amazon's annual layer 4.3 % (the sidecars of those 26 layers were corrected on the server by
  multiplying their counts by 16; the tiles, means and percentiles were right). An overview pixel has a value when any of its sixteen has one, so at zoom 10 the
  25 % cover rule acts on 120 m cells, not on 30 m pixels: gaps look a little smaller there than in the other
  regions. Their climatology is made the same way (`clim_pieces.py --ovr-level 1 --keep`): the pieces' monthly
  means from the overviews, and at 30 m from cuts of the pieces around the sample areas (`crops/`, `crop_clims/`;
  `build_tiles.py --fine-pieces`). China's July 2022 took 5.4 minutes this way (the 30 m reading through a
  mosaic had not finished one histogram in 40), the Amazon's 3.5. Their sets on the server go to zoom 10 everywhere
  and to 12 in the sample areas; their catalogs still say `zoom.max` 12, and the public copy is made from them as
  for any region. The lab's own copy of them is a reduced copy at zoom 10 (`make_preview_copy.py --max-zoom 10
  --fine`), not the server set, whose catalog would send the lab page to zoom 12 where there is nothing.
  Opened with its storage path (`nas=`), the page calls such a region's reduced maps "this lab copy", not a
  public preview, and shows the badge only over them ("Lab copy · China to 130 m, 30 m in eight areas").
- **The Amazon basin's means are over 2022–2024**, the years of its record inside the training period
  (`--clim-period 2022-01,2024-12`): `climSpan()` takes a period of several whole years as a mean, so the page says
  "Annual mean, 2022–2024" there and "2016–2024" elsewhere.

To add a region: build its tiles and catalog (`REGION=<id>`, "Building tiles"), rebuild the first
catalog so that it lists the new one, re-make the background with one more `--hide` (it must not
show under the new maps), re-make the coverage picture with one more `--region`, make and publish
the region's reduced copy and link it from the first one, and add its place names (`CITIES`) and a
place for the code examples (`EXAMPLES`) in `app.js`. Then read the About tab: sentences about one
region carry `data-for-region` and show only when that region is there. A grid much larger than its
land (Japan's is 94 % sea on the zoom-12 grid) is built in chunks: `TILE_ARGS=--chunk` and
`CLIM_ARGS="--rows 4096"` in its settings file ("Building tiles").

**Tile contract.** A tile is a 256 px 8-bit grayscale PNG holding values, not colours:
`value = DN × dn_step`, `DN 255 = no data`. `dn_step` is 1 mm/month for monthly and climatology
layers and 6 mm/year for the annual layer. The browser colours tiles itself (`etn://` protocol in
`app.js`), so the legend range can change and the cursor readout is exact to one step. Coarser
zooms are area means of the valid top-zoom pixels; a coarse pixel is kept only when at least 25 %
of it has data, so cloud gaps stay visible when zoomed out.

**Statistics come from the native grid**, not from the tiles. Web Mercator has more pixels per km²
toward the north, so a mean over tile pixels leans north (for the Korean annual layer it gave 767.5
instead of 772.4 mm/year). `build_tiles.py` reads the source band's histogram for the mean,
percentiles and the valid-pixel count. Keep it that way.

Zoom levels and what they mean on screen (MapLibre rounds the zoom for raster sources and 256 px
tiles sit one level ahead):

| Stage | Map zoom | Tile zoom | Ground size at 37°N |
|---|---|---|---|
| Globe (the opening view) | ≈ 1.4 (0.9 on a phone) | 2 | ≈ 31 km |
| Overview (whole peninsula) | ≈ 4.9 | 6 | ≈ 1.9 km |
| Regional (first click) | 9.2 | 10 | ≈ 120 m |
| Native (second click) | 11.7 | 12 | ≈ 30 m |

A tile pixel of one zoom is smaller on the ground the further north it lies. In the middle of France
(46°N) zoom 10 is about 105 m and zoom 12 about 26 m, finer than the 30 m grid the maps were made
on. So the finest level of a reduced copy has a region's own name ("120 m" on the peninsula, "110 m"
in France: `finestRes(R)`), the page says "110–120 m" where it speaks of the whole site
(`finestAll()`), and at the native zoom the readout never says less than the grid's 30 m.

The page opens on the globe (next section) and stays there until the visitor moves in. A click on
the region with maps goes to the regional view and then, where the tiles on hand reach it, to the
native one. A click on land anywhere else moves in on that place in two steps (map zoom 4.6, then
about 7.5), as far as the background has anything to show; the next click there offers to request
the place.

**The Amazon basin, held back (2026-12-20).** It was public for a day: from 2026-12-19 (zoom 3–9, about 300 m, plus
30 m around five towers of the LBA experiment, none of them used in the paper) until 2026-12-20, when the lab head
asked for it to come off the public site ("홈페이지에서 빼라는거야"); the lab's copy keeps it. On the public side: the
first catalog no longer links it (`make_catalog.py --leave-out amazon`, in the server's `local.env` `CATALOG_ARGS`),
the background was made again without the `--hide` of its annual layer (else a blank hole on the globe), the
coverage picture leaves it out, the page and `app.js` no longer carry a word of it, and its four tile repositories
(`prithvi-openet-tiles-amazon-1` to `-4`) have Pages turned off and are private (kept, not deleted). The server's set
`out/amazon/`, its VRTs and the student's files are unchanged, and the build notes in "Regions that come in pieces"
still hold.

**A region the lab's copy has and the public site does not.** The lab's copy differs from the public one in three
files of its own: its first catalog lists the region (made without `--leave-out`), its background is cut out under
it (made with all the regions' `--hide`), and `lab-extra.json` beside the catalog carries what the page says of the
region (`regions.<id>.about.record|gaps|caution`, HTML put into the empty `<template data-extra>` slots of
`index.html`), its towns and code-example place (`towns`, `example`, as `CITIES` and `EXAMPLES` in `app.js`) and a
coverage picture that has it (`coverage_svg`). `loadLabExtra()` reads that file only on the lab's copy (`nas=`),
alongside the catalog, so nothing about the region is in this repository or on the public site. Where those three
files are kept and how the lab's copy is rebuilt is in the lab's own notes. To make the region public again: link it
in the first catalog and the Korean copy (`--link amazon=../prithvi-openet-tiles-amazon-1/catalog.json`), make the
background with its `--hide`, draw the coverage picture with it, move its sentences, towns and example from
`lab-extra.json` back into `index.html` and `app.js`, and make the repositories public with Pages on again
(`gh api -X POST repos/Hyunglok-Kim/<repo>/pages -f source[branch]=main -f source[path]=/`).

## The opening globe

The view the page opens on is set up like the lab's HDCA portal, so the two globes are the same size
on every screen (`GLOBE` and `globeView()` in `app.js`); only the centre differs, because our maps
are elsewhere. With one region the globe faces that region (127.6°E, 30°N for the Korean Peninsula,
the view the page opened on until France was added). With several it faces the middle of them, so
that each is in sight with its mark: the longitude halfway between the westernmost and the
easternmost region, the latitude unchanged, so the globe keeps its size (`faceRegions()`). For the
Korean Peninsula and France that was 65.4°E, 30°N: Eurasia from end to end, each mark about 51°
from the middle of the globe. With Japan (since 2026-12-01) it is 68.5°E, 30°N, the marks 49° (the Korean Peninsula), 53° (France) and
54° (Japan) from the middle; the Carmel River area stays on the far side (see "A region made on
request"). With China and the Amazon basin (2026-12-16) no face of the globe holds every region, so
`faceRegions()` takes, of all the groups of regions whose middles lie within 150° of longitude, the one
with the most regions (with as many, the larger land): France, China, the Korean Peninsula and Japan.
Their middle is again 68.5°E (France's middle and Japan's are the ends), so the resting view did not
move, and China lies inside it; the Amazon basin (until it was held back on 2026-12-20) and the Carmel River
area rest on the far side and are reached from their buttons, the "Go to" list and the coverage card. Without
the Amazon basin the same four make the group, so the globe still rests at 68.5°E. (The rule before, leaving out the
smallest region until the rest fit in 150°, would have kept China and the Amazon basin, the two largest,
and faced the middle of the Atlantic-and-Africa side between them.) How the page gets there (`INTRO`, `runOpening()`) is the same kind of opening as
HDCA's — a sweep from 140° to the west, growing from about half size — which the lab head asked for
on both portals ("more dynamic on entering from the data card"). One difference is deliberate:
HDCA's globe keeps turning slowly afterwards, ours comes to rest, because it has somewhere to be —
facing the region that has our maps, with the mark on it.

- **Sized to the map box.** The globe is about 140 px × 2^zoom across, so the zoom is the one for
  80 % of the box's shorter side, never more than 1.55. A fixed desktop zoom spilled the globe out
  of a phone-width map (about 350 px). The "Globe" button returns to the same view.
- **Same size as HDCA's on screen.** Those numbers hold for a globe centred on 18°N. MapLibre keeps
  the scale at the centre of a globe equal to the flat map's there, so the globe is drawn larger
  by 1/cos(latitude of its centre). Ours is centred on 30°N, so log2(cos 18° / cos 30°) = 0.135
  of zoom is taken off. Measured on screen, the two portals' globes then agree to a pixel (408 px
  in a 718 px embedded box, 295 px on a 390 px phone).
- **Beside the coverage card.** HDCA's map has no card at its top left; ours does, with the legend
  under it. In a box narrower than about 990 px a globe in the middle would run under them (half of
  it at a 1,100 px window), so it is moved right until it is just clear of the card, and where
  even that is too wide it is sized to the part of the box beside the card. The shift is MapLibre
  camera padding, which stays set for every later move; so all other camera calls go through `fly`
  (takes the padding off as it goes) and `boundsCamera` (works out a fit as if it were off).
- **The opening.** The globe comes in turning: it starts 140° to the west and 22° to the south (over
  West Africa for a globe that rests on Korea; over the Caribbean for one that rests on the middle
  of Eurasia) at half its size, and sweeps east to settle in 3.6 s, off the mark quickly and then
  slowing for a long time. As it slows the panels over the map come up one after another, then the
  marks land on the regions; the cards beside the map rise in turn from the start. The numbers are in `INTRO`; the CSS part is driven by classes on `<html>`
  (`opening`, `opened`, `arrived`, `entered`), all taken off again at the end. The coarse tiles of
  our layers for the whole globe are fetched before the turn starts, so the far side is in hand
  when it comes round. There is no fly-in to the peninsula: the turn ends on the whole globe.
- **It runs on entry wherever the globe can be seen, and otherwise waits to be seen.** Two points
  of the map decide (`whenInView`; inside the lab site's frame the browser still reports what the
  visitor really sees). If the middle of the map (`#mapMid`, the middle of the globe) is on screen
  as the page opens, the turn starts at once — also in a laptop window on the lab site, where the
  lower part of the map is still below the fold and under the site's logo strip: the visitor has
  just clicked the dataset card and should see the Earth move. If it is not (a short window), the
  turn waits until a point two thirds of the way down the map (`#mapLow`) has been scrolled into
  view, when most of the opening globe is on screen. A phone-width map (under 560 px) always waits
  for that lower point: the header fills the first screen there, the visitor scrolls at once, and
  a turn begun with a sliver of the globe in view would be over before they arrive. While it waits
  the panels are already there — an empty dark box would look broken — and only the globe and the
  mark perform (`waiting`). How tall a window must be for the turn to run on entry depends on what
  sits above the map on the lab site. Until 2026-11-17 the map started 360 px down the page and
  windows of about 720 px or more got the turn on entry. The data-use line added above the map
  that day (`.use-strip`; one line at 1512 px width or more, two lines below that) moved the
  map's middle to 770 px in wide windows, 796 px at 1366–1440 px and 834 px at 1280 px, so a
  13-inch laptop window now waits for a scroll. Anything else put above the map moves it further:
  measure on the lab site after such a change. The smoke test's laptop check takes its window
  from the page's geometry and passes either way.
- **A mark on every region** ("Available now"), shown while the globe is far out. Its label
  stands to the right of the mark — or to the left, for a region east of where the globe faces:
  towards the middle of the globe, so that it stays inside the globe and the map box when the
  region is near the edge (on a phone the two labels then sit side by side between the marks). A
  mark that has gone round the back of the globe is not shown (`opacityWhenCovered: "0"`; MapLibre
  would otherwise leave it there at a fifth of its strength). Neighbours share a label: Japan's mark
  is some fifteen pixels from the Korean Peninsula's on the far-out globe, and two labels lay on top
  of each other and of the other mark, so a mark within `MARK_SHARE` (15°) of an earlier region's has
  none of its own and the earlier one's "Available now" stands for both.
- **Off switches.** Reduced motion, `intro=0` and `view=region` (or `view=<region id>`) open at
  rest. The visitor's first drag or button takes over from the turn, and so does the wheel once the
  pointer has been moved on the map (next point).
- **The wheel belongs to the page until the pointer has been moved on the map** (`wheelAfterMove`, since
  2026-12-31). Visitors come from a click on the card and scroll on with the pointer where the click was; the
  map comes up under it and, until then, took the next stroke of the scroll: it zoomed out, the turn ended
  and the globe was left small over the wrong side of the Earth. That showed when a sixth card on the hub moved
  ours from the right column to the left one in laptop windows (two columns, 1181 to 1699 px wide), over the globe's place.
  The map takes the wheel after 12 px of real movement on it (screen coordinates: a page scrolling under a still
  pointer sends mouse moves too), a press, or a pinch. `tests/scroll_after_click.py` checks it on the live hub.
- `minZoom` is 0.5, as on HDCA (a phone's globe view is below zoom 1); during the turn it is 0,
  because the turn starts further out than a visitor may go.
- **On a phone-width map** (container query, 560 px): the readout sits under the controls, because
  none of its texts fits beside the legend; the legend drops its histogram and so ends below the
  globe instead of covering it; `fitPadding()` fits the peninsula between the readout and the
  legend. The map keeps its plain height there (the adjustments for the logo strip and the notice
  apply from 761 px up), which is HDCA's height.

## The background layer

Our maps cover a few regions, so on the globe the rest of the land would be empty. The catalog can
carry a `background`: a global ET product from somewhere else, drawn under our maps on the same
colour scale. Today it is MOD16A2GF (MODIS, NASA LP DAAC; open data), the 2016–2024 mean on a 0.1°
grid, and it stands behind the annual-mean layer only.

```bash
python pipeline/make_background.py --src mod16_global_mean_monthly.npz --scale 12 \
    --id mod16a2gf --name MOD16A2GF --layer annual --units mm/year --dn-step 10 \
    --long "MODIS/Terra Net Evapotranspiration, gap-filled (MOD16A2GF v061), NASA LP DAAC" \
    --period "2016–2024" --grid "0.1°" --cell-km 11 --doi 10.5067/MODIS/MOD16A2GF.061 \
    --hide /path/to/out/clim/KP_ET_clim_annual.pmtiles --hide /path/to/out/fr/clim/FR_ET_clim_annual.pmtiles \
    --hide /path/to/out/carmel/clim/CARMEL_ET_clim_annual.pmtiles --out /path/to/out --catalog
```

- `--src` is a lon/lat grid (`.npz` with `et`, `lon`, `lat`, or a GeoTIFF); `--scale 12` turns a
  mean monthly field into mm per year. Needs numpy, Pillow, pmtiles; about 20 seconds; 10.6 MB.
- The tiles follow the tile contract (zoom 0–6). Pixels off the land outline are dropped, and our
  own maps cut the background out under them (`--hide`, once for every region): the background
  must never show through or beside the real thing. Near the sea (within three pixels of the land
  outline's sea) and inside a region's own box, a pixel goes as soon as our maps touch it, plus a
  margin of two pixels, so that no fringe of background lies beside our coasts. On land a pixel
  goes only when our maps cover it whole or enclose it (a lake, a cloud gap), so the background
  reaches our maps across a land border and is covered by them, which are drawn over it. Until
  2026-11-28 the near-sea rule held everywhere and left a strip of about 5 km with neither along
  every land border, which round the Carmel River box was a frame that the lab head asked about
  ("이렇게 왜 네모난 경계가 생겨?"); France's and the Korean Peninsula's land borders had it too.
  **When a region is added, the background is re-made
  with its annual layer hidden as well**, and it goes out together with that region's maps: an
  old background under new maps shows through their gaps, a new background without the maps
  leaves the region blank.
- The script writes `background/background.json`, the block that `make_catalog.py` puts into the
  catalog under `background` (`--catalog` writes it into an existing catalog straight away), and
  `make_preview_copy.py` carries the layer into the reduced copy. One run per layer; the block
  keeps earlier layers. Keys the app looks for: `annual`, `clim_01`…`clim_12`, `et_YYYYMM`. A layer
  without a counterpart is shown without a background — never with a stand-in.
- **It is context, not data of ours, and the page says so wherever a value from it appears**: a
  line in the legend, the product's name in front of the cursor readout ("MOD16A2GF: 680 mm/year"),
  the resolution readout ("Background, 11 km cells"), the note at the top of the map, a paragraph
  and a credit in the About tab. Clicking it gives no series. It fades as the view goes past its
  detail, so the imagery shows where there is no map.
- To use another product, run the script with another `--id`; the block starts again. Check the
  product's terms first: the layer is redistributed from a public site.

## The notes about what is published

When the view has gone past what is published at a place, a note appears at the top of the map
(`updateNote` in `app.js`):

- **outside** — zoomed in (map zoom 7.3 or more) on land without maps of ours: only the Korean
  Peninsula and France have detailed maps for now, what is on screen is the background, other
  regions are produced on request; buttons go to the nearest region and to the request form,
  filled in for the place (one region only: a button for each made the note a line taller, and it
  then covered the button of the request popup that the next click opens). "Without maps of ours" goes by the regions' masks, so the note also
  comes up in Geneva or Milan, which lie inside the box of France's grid.
- **finest** — zoomed past the finest level of a reduced copy, outside its sample areas: 120 m
  (110 m in France) is the finest level here for now, the native 30 m maps of that region are shown
  only in its sample areas (so many, and what they are: the region's catalog says so in
  `fine.what`); buttons go to the three nearest of that region. A region without sample areas
  hears where the others' are and gets one button, to the nearest region that has them.

With four regions the title of the "outside" note is still two lines on its 440 px, as it was with three; on a
standalone desktop page (map 558 px tall) its bottom then lies about 9 px over the top of the popup's "Request this
area" button, the same before and after Japan was added, and the note has a button of its own for the same thing.
Inside the lab site's frame (map 718 px tall) the two are some 70 px apart.

A note is drawn again when what it says has changed, not only when its kind has (`noteSaid`): the
nearest region, or the region and its three nearest areas. The view can move a long way inside one
situation.

`paperStatus` in `js/config.js` ("under review") supplies the clause "While the paper is …" and the
status in the citation. Empty it at publication. The sentences are written so that each is true as
it stands: they say what is published, not that more exists somewhere.

**The line at the top of the page.** `notice` in `js/config.js` is one sentence shown above
everything, on every tab: the paper is under review, the data will be released after it is
accepted, and what is on the page is a preview. Empty it and the line is gone. The lab's internal
copy (opened with `nas=`) does not show it: that copy is not a preview and says so itself.

## Building tiles

Needs Python 3 with NumPy, Pillow, the GDAL bindings (`osgeo`) and `pip install pmtiles`.

```bash
export ROOT=/path/to/workdir            # gets out/, work/, logs/; expects venv/bin/python inside
export SRC_ROOT=/path/to/dataset        # holds et_30m/{YYYY}/KP_ET30m_{YYYYMM}.tif and SHA256SUMS
PAR=16 THREADS=4 pipeline/run_layers.sh months 2013 2014 … 2026    # monthly tiles, any subset of years
PAR=13 THREADS=4 pipeline/run_layers.sh clim                       # climatology + annual, then their tiles
pipeline/run_layers.sh catalog                                     # only rebuild catalog.json
```

`ROOT` and `SRC_ROOT` can also sit in an untracked `local.env` next to `run_layers.sh`.

That builds the first region. Any other is one more run with `REGION=<id>`, its settings in an
untracked `local.<id>.env` next to the script (read after `local.env`):

```bash
# local.fr.env
SRC_ROOT=/path/to/france-dataset        # holds et_30m/{YYYY}/FR_ET30m_{YYYYMM}.tif and SHA256SUMS
PREFIX=FR                               # how its files are named (default KP)
CATALOG_ARGS=(--catalog-id prithvi-openet-tower-france --region-id fr --region-name France --region-short France --region-the France)
```

```bash
REGION=fr PAR=24 THREADS=4 pipeline/run_layers.sh months 2013 2014 … 2026    # → out/fr/monthly/, logs in logs/fr/
REGION=fr PAR=13 THREADS=4 pipeline/run_layers.sh clim                       # → work/fr/clim/, out/fr/clim/, out/fr/catalog.json
pipeline/run_layers.sh catalog                                               # the first catalog again: it lists the regions
```

- One month of the Korean Peninsula (22,403 × 36,677 px) takes about 3 minutes and 12 GB of memory;
  16 at a time finished all 160 months in 36 minutes. The climatology step takes 4 minutes plus 4
  for its tiles. One month of France (38,140 × 35,466 px; 49,152 × 45,056 px on the zoom-12 grid)
  takes 5 to 19 minutes (10 on average) and up to 17 GB; all 160 months took 82 minutes, started 16 at a time
  and widened to 28, and the climatology step 22 (5 for the climatology, 17 for its tiles).
- **A large grid that is mostly sea is built in chunks.** Japan's grid (71,862 × 76,672 px; 81,920 × 81,920
  px on the zoom-12 grid, 6.7 Gpx) is 94 % sea there. Warped whole, one month would hold some 50 GB.
  `build_tiles.py --chunk` (`TILE_ARGS=--chunk` in `local.jp.env`) warps one tile of zoom 8 at a time
  (4,096 px square at zoom 12) and skips those without data (70–77 of Japan's 400: it reads where there is
  data from 32 × 32-pixel blocks of the source, gathered while the source is read for the statistics),
  carries the sums and counts down to zoom 8 and makes zoom 7–3 from them, so every level keeps the rule of
  the whole-grid way. A Japanese month then holds under 6 GB and takes about 9 minutes, five of them for
  reading the file once for the statistics (decompressing two pixel-interleaved bands of 5.5 Gpx); all 161
  took 31 minutes, 44 at a time. `build_clim.py --rows 4096` (`CLIM_ARGS`) works through the grid a strip at a
  time and makes the annual total's strips in parallel: a few GB a worker instead of about 60; on a test set
  its files and summary were the whole-grid ones exactly (every pixel, tag and number). Japan's climatology
  took 22 minutes (11 for the twelve monthly means, 1 for the annual total, 10 for the tiles), beside the months.
- **Chunked and whole-grid tiles agree to the rounding, not to the byte.** GDAL reprojects with an
  approximate transformer (up to 1/8 pixel off), fitted over the pieces it works in, so one month cut in
  other pieces comes out slightly different. A Korean month built both ways: 95.6 % of the 30 m tile
  pixels identical, 4.4 % one step apart (1 mm/month), 0.02 % with a value in one and none in the other
  (at edges); the statistics, which come from the native grid, the same. With the exact transform
  (`errorThreshold=0`) the two agree pixel for pixel. The Korean Peninsula and France stay whole-grid,
  as all their months were built; Japan is chunked throughout.
- `xargs` takes `SIGUSR1` to run one more job at a time and `SIGUSR2` for one fewer, so a run that
  turns out to have room can be widened without starting again. Send them one by one with a second
  between: signals that arrive together count as one.
- Output lands in `out/monthly/`, `out/clim/`, `out/catalog.json`; the native-grid climatology
  GeoTIFFs stay in `work/clim/`. A month's file is 19–144 MB (most are 80–135 MB). The Korean set is
  17.6 GB: 16.2 GB monthly (981,615 tiles) plus 1.4 GB for the climatology layers. The French set
  is 49.8 GB: 46.0 GB monthly (2,666,565 tiles; a month's file is 54–534 MB) plus 3.9 GB for the
  climatology layers. The Japanese set is 25.8 GB: 23.5 GB monthly (1,616,813 tiles; a month's file is 41–221 MB) plus 2.3 GB for the
  climatology layers.
- `make_catalog.py` keeps the version name of the catalog it replaces unless `--version` is given
  (the data are the same under a rewritten catalog), reads the grid of the GeoTIFFs for the
  `source` block, and makes the region's mask from its climatology layers at zoom 10: a cell is
  set when any pixel in it has a value, and the grid is grown by one cell, so that a small island
  counts and a spot the mask calls empty has no map within a couple of kilometres.
- When copying tiles to a host, copy `catalog.json` last: the app lists whatever the catalog names.

## The coverage picture

The coverage card on the map holds a small world map that is a picture, not a map: an `<img>` of
`assets/coverage-world.svg`. Land is grey, regions with ready-made data are coloured, and a region
too small to see at that size gets a ring. It answers "where does data exist?" for the whole Earth
at once, which a globe cannot do, and nothing in it reacts to the pointer.

```bash
python pipeline/make_coverage_map.py \
    --region "Korean Peninsula=/path/to/out/clim/KP_ET_clim_annual.pmtiles" \
    --region "France=/path/to/out/fr/clim/FR_ET_clim_annual.pmtiles"            # needs numpy, Pillow, pmtiles
```

- One `--region NAME=FILE` per region with data. The outline is read from the tiles (the pixels
  that hold a value, at zoom 5), so the picture shows the data's own footprint, not a box.
- Equal Earth projection (equal-area, so sizes are honest), no Antarctica (HLS does not cover it).
- After regenerating: bump the `?v=` on the `<img>` in `index.html`. Its `alt` text and the key
  under it are written by the app from the catalogs; the names given to `--region` must be the
  catalogs' region names, because the smoke test looks for them in the picture, the key and the
  header. It also checks that the first mark sits where the region is on the Earth.

## The reduced public copy

GitHub Pages serves a site of at most 1 GB and files under 100 MB; the full tile sets are 17.6 GB
and 49.8 GB, and the full 30 m maps are released after the paper is accepted, not before. Until
then the public site reads a copy cut off at zoom 10, with the native zoom kept in a few small
areas. One run per region:

```bash
python pipeline/make_preview_copy.py --src /path/to/out --out /path/to/public \
    --max-zoom 10 --volume-mb 600 --name prithvi-openet-tiles \
    --fine pipeline/preview_fine_areas.geojson \
    --link fr=../prithvi-openet-tiles-fr-1/catalog.json      # needs pmtiles, numpy, Pillow; about two minutes
python pipeline/make_preview_copy.py --src /path/to/out/fr --out /path/to/public \
    --max-zoom 10 --volume-mb 780 --name prithvi-openet-tiles-fr \
    --fine pipeline/preview_fine_areas_fr.geojson
```

- Tile bytes are copied untouched, so at zoom 3–10 the copy holds exactly the full set's numbers.
  Zoom 10 is about 120 m; a value there is the mean of the valid 30 m pixels in the cell.
- The Korean copy is 1.76 GB, spread over three folders of 530–630 MB. Each folder is one
  repository with Pages on: `prithvi-openet-tiles-1` (catalog, climatology, first months, the
  background layer), `-2`, `-3`. The catalog addresses the other two as
  `../prithvi-openet-tiles-2/monthly/…`, which works because the sites are neighbours on one
  host. `js/config.js` `dataBase` points at the first.
- The Carmel River copy is the whole set since 2026-11-28: one folder of 107 MB, `prithvi-openet-tiles-carmel-1`
  (25 archives, zoom 3–12, `--max-zoom 12 --volume-mb 900`; it was a zoom-10 copy of 10 MB before). The Korean copy's catalog links it after France: `--link fr=… --link carmel=../prithvi-openet-tiles-carmel-1/catalog.json`.
  When it was added the Korean copy was rebuilt on the server into a fresh folder and only its
  `catalog.json` and background archive were taken: its month archives came out two bytes apart (the
  gzip header, see below) and its `.fine.pmtiles` 1–3 % larger (the server's Pillow and zlib encode the
  composed 30 m tiles differently from the Mac's that made the published ones; the catalog does not
  record their sizes), so the published archives stay as they are.
- The French copy is 5.08 GB in seven folders of 400–790 MB, `prithvi-openet-tiles-fr-1` to
  `-7` (France is two and a half times the land, and a zoom-10 tile is smaller on the ground
  at its latitude; a month is 7–48 MB). Keep `--volume-mb 780`: it decides which month goes into
  which folder, and the sample-area archives come on top of it (a GitHub Pages site may not
  exceed 1 GB). The first holds that region's catalog. The Korean
  copy's catalog lists it (`--link`: the address of the other region's catalog as seen from the
  first folder), and that is the only tie between the two copies: either can be rebuilt without
  the other. A region left without a `--link` is left out of the copy's list, so a public catalog
  never points at a catalog that is not there.
- The Japanese copy (2026-12-01) is 2.53 GB in four folders, `prithvi-openet-tiles-jp-1` to `-4` (764, 763, 767 and 236 MB;
  `--volume-mb 780` as for France). Its seven sample areas (`preview_fine_areas_jp.geojson`, the paper's eight Japanese
  tower sites, Fuji Hokuroku and Fujiyoshida 1.2 km apart in one) came on 2026-12-19: 173 `.fine.pmtiles`, 45.8 MB,
  committed on top of the month archives, which came out byte for byte as published.
- China (2026-12-19) is copied to zoom 8 (`--max-zoom 8 --volume-mb 780`): 4.16 GB in six folders,
  `prithvi-openet-tiles-cn-1` to `-6`, with 63 MB of `.fine.pmtiles` for its eight sample areas
  (`preview_fine_areas_cn.geojson`, eight of the paper's 22 Chinese tower sites, chosen to span the country's landscapes; the Sidaoqiao and Heihe mixed-forest towers, 1.2 km apart, share one).
  At zoom 10 it would have been about 63 GB (393 MB a month), at zoom 9 about 18 GB. The Amazon basin was copied to
  zoom 9: 2.91 GB in four folders, `-amazon-1` to `-4`, 11 MB of `.fine.pmtiles` for five areas around LBA towers
  (`preview_fine_areas_amazon.geojson`; not towers of the paper); held back since 2026-12-20 (see "The Amazon
  basin, held back"): those repositories are private, without Pages. Inside an area a `.fine` tile above the copy's top
  zoom holds the set's own pixels (zoom 9–10 from the 120 m overviews, 11–12 at 30 m); outside, the copy's top zoom
  enlarged. The page words the finest level region by region ("110–520 m"). The Korean copy's catalog links them:
  `--link fr=… --link jp=… --link cn=../prithvi-openet-tiles-cn-1/catalog.json --link carmel=…` (and `--link amazon=…`
  while the Amazon basin was listed, 2026-12-19/20).
- **A month added to a region** (September 2025 to the Korean Peninsula and France, 2026-12-01): the copy
  is rebuilt into a fresh folder, and only the new month's archives (`.pmtiles`, `.fine.pmtiles`, `.json`),
  the catalog and the READMEs go into the repositories. The month lands in the last folder of its region
  (`-3`, `-fr-7`) because the folders are filled in the order of the record and the new month comes after
  the last folder's first one, so no archive changes repository; check that before committing (a month
  added early in a record would move every later one).
- **The order of going public matters when a region is added**: first the new region's
  repositories (nothing reads them yet), then the portal app that knows about regions (with the
  old first catalog it simply shows one region), and last the first region's new catalog and
  background, which switch the new region on. The other way round, visitors get the new
  background, which is cut out under the new region, from an app that does not yet draw it.
- The catalog of a reduced copy has `zoom.max` (10) below `zoom.native` (12). The app reads that
  pair (`fullRes()` in `app.js`) and changes every sentence that names a resolution: the badge by
  the layer buttons, the third step of the resolution pill, the readout, the hint under the map,
  "120 m cell" instead of "30 m pixel" on the series, the CSV header, the About and Code text. A
  catalog without `zoom.native` is a full set and the page then goes down to 30 m.
- **Sample areas (`--fine`).** A file of outlines per region names the areas that keep the native
  zoom. `preview_fine_areas.geojson`: the eight Korean flux-tower sites of the paper's tower
  network, each the 6.72 km input chip around one site (Cheorwon, Anmyeon, Paju, Hongcheon,
  Pyeongchang, Samcheok, Yeoju, Wando; the first two are also the Korean scenes the paper shows as
  maps). `preview_fine_areas_fr.geojson`: the eleven French sites of the same network, the same
  chips (Auradé, Bilos, Col du Lautaret, Estrées-Mons, Fontainebleau-Barbeau, Grignon, Hesse,
  Lamasquère, Méjusseaume, Puéchabon, Toulouse; added 2026-11-21 on the lab head's word). No
  other place is in either file, and none goes in without the lab head's word. A file's `what` is
  a few words on what the areas are, which the app puts into its sentences. For those areas, every
  layer gets a second small archive beside the first, `X.fine.pmtiles`, with the zoom 11–12 tiles
  that touch an area (Korean Peninsula: 7,376 tiles, 60 MB in all, about 7 MB an area; France:
  11,562 tiles, 102 MB, about 9 MB an area). Inside an outline a tile
  holds the full set's pixels; outside it, the copy's own zoom-10 cells enlarged — so nothing
  finer than 120 m leaves the outlines. The catalog lists the areas under `fine` and each layer
  names its archive under `fine`. In the app the ET source then goes to zoom 12: tiles that touch
  an area come from the second archive, all others are made in the browser by enlarging zoom 10
  (`finerDN`), which gives the same pixels. What a value stands for depends on where it was read
  (`nativeAt`, `cellNameAt`): a 30 m pixel inside an area, a 120 m cell anywhere else. On the map
  an area is an outline with a name tag; far out, where the tags would pile up, each is a small
  square, explained by a line in the coverage card. The areas are also in the "Go to" list, region
  by region. Only the maps are shown: nothing from the tower records, and no tower positions.
- **Labels are placed by arithmetic** (`tagRoom`, `markBox`, `placeCities`): a name tag comes in
  at map zoom 7, but areas whose tags would lie on one another there stay squares until the map
  has grown enough to part them, and then change together (Auradé, Lamasquère and Toulouse are 11
  to 22 km apart: zoom 8.1). A city name that the mark of an area would cover — the square or the
  tag — moves to the lower right of its place (`.city.aside`), and is not shown where that is
  taken too: Toulouse has three areas just west of it, Rennes one. Nothing on the Korean Peninsula
  is close enough for either rule to act.
- **A rebuild with another Python gives the same tiles in files that differ by two bytes.** The
  PMTiles library compresses an archive's directory and its metadata with `gzip.compress(…,
  mtime=0)`. Python 3.10 writes 255 into the "system" byte of that header; from 3.11 on zlib
  writes its own code (19 on macOS). The public archives of both regions were made with the
  older one; France's sample-area archives were made later with 3.12. So after a rebuild of a
  public copy, compare before committing: where an archive has the same size and `cmp -l` shows
  two bytes, it says the same, and only what is new goes in — the `.fine.pmtiles`, the catalog,
  the README — not gigabytes of archives with another byte in their headers.
- **Going to a sample area shows its pixels** (`goFine`): the tag, the "Go to" list, the note's
  buttons, a click on or just beside a square, or a click inside the outline at the regional view
  all fill the map with the area, at 3 screen pixels per native pixel or more (map zoom 12.6 to
  13.5; on a small map the area runs past the edges). At the regional view the readout over an
  area reads "120 m per pixel · zoom in for 30 m".
- Adding the sample areas, the background or a link to another region does not change the 173
  archives and their sidecars (the copy is deterministic on one machine; see above for another),
  so a repository only gains or changes its small files.
- After rebuilding tiles: run the script again into the same parent folder, then commit and push
  each of the folders. Pages redeploys in a minute or two. A new folder is a new repository:
  `gh repo create <owner>/<name> --public`, push, then switch Pages on for `main`, root
  (`gh api -X POST repos/<owner>/<name>/pages -f "source[branch]=main" -f "source[path]=/"`).
- To serve the full set publicly later, put it on a host with HTTP Range and CORS (Cloudflare R2
  and Hugging Face datasets were both checked) and point `dataBase` there. Nothing else changes.

## Running it

```bash
python dev_server.py --data /path/to/tiles          # serves the tiles at /data/  (needs uvicorn + starlette)
#   → http://127.0.0.1:8791/?data=/data/            # without ?data= the page reads the public copy
python tests/smoke.py --base "http://127.0.0.1:8791/?data=/data/" --shots /tmp/shots --ref tests/tile_ref.json
python tests/smoke.py --browser webkit --base "http://127.0.0.1:8791/?data=/data/" --shots /tmp/shots-safari --ref tests/tile_ref.json
python tests/smoke.py --base https://hyunglok-kim.github.io/prithvi-openet-portal/ --shots /tmp/shots-public --ref tests/tile_ref.json
python tests/card_click.py                          # the lab site: click the dataset card, watch the opening in four windows
python tests/scroll_after_click.py 1366x768,1470x840 public    # the same click, then scrolling on with the pointer left there
node --test worker/test.mjs
```

To preview a reduced copy before pushing it, serve its parent folder and name the first part:
`python dev_server.py --data /path/to/public` → `…/?data=/data/prithvi-openet-tiles-1/`.
The smoke test adapts to what it finds: with a full set it expects the second click to reach the
native 30 m; with a reduced copy it expects the page to say so, to stop at the finest level and to
bring up the note; with sample areas it expects 30 m there, holding the full set's numbers
(`tile_ref.json` has a window inside two areas of each region), the areas in the "Go to" list
region by region, close neighbours as squares until their tags have room, and no city name under
a mark; with a background it expects every value read
from it to carry the product's name; with several regions it expects each to be named in the
header, the coverage card and its picture, to have its mark in sight on the resting globe, and,
for every region after the first, that its button fits it, the cards turn to it, a value of ours
is under the cursor, a click gives the series of the spot, the note past the finest level speaks
of that region's sample areas and the "Go to" list takes the visitor into one, the mask and not
the bounding box decides what is the region's, and the Download and Code tabs list its files and
examples
(`tile_ref.json` has three tiles of France for the same byte-for-byte comparison). It also checks the opening (where the turn starts, that it
ends on the globe view with the panels and the mark in place and none of its classes left), and
in a phone-sized window that the globe fits its box, that the readout is clear of the legend, that
"Peninsula" shows the region above the legend, and that the turn waits until the map is scrolled
into view; and, in a window that ends between the two points the opening looks at, that it runs at
once without a scroll. Last, it takes WebGL away (a page whose canvases give no WebGL context) and
expects the message in the map's place with the rest of the page working, and it loses the map's
context on a running page and expects the message after a few seconds and the map back when the
context returns.

The test draws in software (Chromium with SwiftShader; Firefox does the same by itself), so it does
not depend on the machine's graphics card. Headless WebKit uses the real one: on a machine whose
graphics card is busy with other work it loses its contexts ("WebGL: context lost", the first
screen times out), and so does every other map page there. That failure is the machine, not the
page; check that another map site opens in the same browser before looking for a bug.

Against the public site, run one engine at a time, and not in the first minutes after a push to
the tile repositories. On 2026-11-21 Chromium and Firefox were started together a minute after
France's new catalog had gone up, and both stopped at the same step: the full record of a spot
inside a French sample area did not arrive within the three minutes the test gives it. Each passed
when run alone a little later, and three browsers reading such records at once were then served
in a few seconds without a failed request. Which of the two it was — the host's copies still
settling, or the load of two test runs — was not found out.

`python -m http.server` will not do: PMTiles needs HTTP Range requests. When a copy sits behind a
session cookie, pass it to the smoke test as `SMOKE_COOKIE="name=value"`.

URL parameters the app understands: `embed=1` (fixed map height, reports its height to the parent
frame), `hidefooter=1` (no logo strip: the page that embeds the portal draws its own),
`data=/path/` (same-origin tile location), `nas=/path` (a storage path to show in Download and
Code when there are no public links; `nas_<region id>=/path` for the regions after the first),
`intro=0` (the globe opens at rest, without the opening), `view=region` (open on the first region
instead of the globe; `view=<region id>` for any one of them),
`tab=download|code|about|request`. Bump the `?v=` on the script and style tags in `index.html`
when you change them.

## Request backend (Cloudflare Worker)

A static page cannot send mail, so the "Request a region" form needs something on the internet to
receive it. `worker/` is that: a Cloudflare Worker that checks the form and emails it to the lab
through Cloudflare Email Service. Mail to your own verified address is free on every plan. It is
deployed (November 2026) and `requestEndpoint` in `js/config.js` points at it; with that setting
empty, the form opens an email draft instead.

To set it up on an account (as it was done, on the free plan):

1. Cloudflare dashboard → Compute → Email Service → Email Routing → the domain → Destination
   addresses: add the address in `MAIL_TO` and click the link in the verification mail. Until the
   status reads Verified, every send fails with `E_RECIPIENT_NOT_ALLOWED`.
2. Same place → Settings → DNS records → Add missing records. This puts three MX records, an SPF
   and a DKIM record on the domain, and it is what allows mail from an address on that domain
   (`MAIL_FROM`). On a paid Workers plan, Email Sending → Onboard Domain is the alternative.
3. `cd worker && npm install`, `npx wrangler login` once, then `npx wrangler deploy`. The first
   Worker of an account answers over HTTPS only after a few minutes (TLS errors until then).
4. Origins that should not appear in this repository (an intranet preview, for instance) go into the
   secret `EXTRA_ORIGINS`: `npx wrangler secret put EXTRA_ORIGINS` (comma-separated). Secrets
   survive later deploys.
5. Put the address `wrangler deploy` prints into `js/config.js` as `requestEndpoint`, bump the `?v=`,
   and send one real request through the form to see the mail arrive.

To check a deployment without sending mail: a `GET` answers 405, a `POST` from an origin that is not
listed answers 403, and a `POST` with the `website` field filled answers a quiet 200.

What the Worker enforces: the mail binding can send to one address only; browsers may call it only
from `ALLOWED_ORIGINS` plus `EXTRA_ORIGINS`; five submissions a minute per network address; 8 KB at
most; a hidden `website` field and a two-second minimum fill time catch simple bots, which get a
quiet 200. The requester's address becomes the mail's reply-to. If abuse appears, add Cloudflare
Turnstile to the form and verify the token in the Worker.

## Public release (November 2026) and what is left

Done: this repository has Pages on (`main`, root) and `noindex` is gone; the reduced tile copy is
in three Pages repositories (see above); the Worker accepts the Pages origin.

**hydroai.net.** The Data page is one HTML Embed (Webflow) whose hash routing shows one panel per
dataset card. The ET panel (`#et`) holds
`<iframe data-src="https://hyunglok-kim.github.io/prithvi-openet-portal/index.html?embed=1&hidefooter=1" …>`
and a logo bar; the page's `message` listener sizes the frame from the portal's `portalHeight`
posts. To edit it again: Webflow Designer → Pages → Data → Navigator → Code Embed → "Edit code
embed". The editor is CodeMirror, so copy the text out, patch it, and paste it back.

**Open the Designer by the Data page's own address**, `…design.webflow.com/?pageId=` followed by
the `data-wf-page` value in the live page's `<html>` tag, rather than by the site's plain address,
which lands on the home page: stay off pages that are not yours. Webflow works out the `sizes` of
a page's pictures by itself, and twice on 2026-11-21 a publish sent three of the home page's
pictures out with values of 31 to 144 px, so that they were drawn from the smallest file. **What
sets that off is not known.** The second time it was first put down to a session of ours that had
landed on Home for half a minute on its way to Data; the day's record did not bear that out
(four publishes that followed a visit to Home, two of them ours, left the values alone; both
publishes that changed them followed work on the project pages). So compare the whole site
before and after a publish, pictures' `sizes` included, look at Home again after the next publish
by anybody, and do not name a cause before the record of all the day's publishes has been read.

The page has an entrance of its own (since 2026-11-16): on a click on a dataset card the panel
fades in, and the frame stays hidden behind a breathing globe mark ("Opening the portal") until
its `load` event, then fades up. That usually happens just as our opening starts, so the visitor
sees the mark, then the globe sweeping in. The frame is hidden with `opacity`, which the opening's
view check does not see: if a slow resource ever held the frame's `load` back for long, the turn
would begin unseen.

**Since 2026-12-31 (08:05:50 UTC) the page asks for a portal before it opens it** (`openPortal()` in the embed, for every
tab). GitHub now and then answers with an error page of its own ("The Unicorns have taken over"); the frame took it for
the portal and kept it until a reload, which the lab head met on the Hampyeong tab on 2026-12-30. The page now sends a HEAD
request to the portal's address first and sets the frame only after a good answer; otherwise it asks again after 2, 4,
6 … 15 s, and from the second failure the waiting mark says that GitHub is not answering and offers a link. If nothing
answers at all it opens the frame after three tries, or after 15 s of silence. Asking takes under 0.1 s. The check is
`embed/tools/check_outage.py` in the HDCA portal's repository.

That embed is one block shared by every dataset on the page (the hub cards, the panels of the
other portals, the routing script), and other people edit it for their own panels. A copy of its
text is kept in the HDCA portal's repository (`embed/hydroai-data-page.html`). **Start every edit
from the editor's current text, never from a saved copy without comparing the two first**: a copy
made before somebody else's edit silently undoes that edit when it is pasted. It nearly happened in
November 2026 — a copy of the page taken before this panel was added would have put the old static
ET panel back. After an edit, check every card on the live page, not only your own.

**The hub card (since 2026-11-17).** On that page's hub each dataset card opens with a short
silent loop and lists key facts and what the portal offers. Ours says "30 m, monthly",
"April 2013 – August 2026, 161 monthly maps per region (the Carmel River area: October 2024 –
September 2025)", "Korean Peninsula, France, Japan, China and the Carmel River area now; any other land
area on request" and "Paper under review at Remote Sensing of Environment. Until it is accepted the maps
are shown down to about 120 m (China about 500 m), and at 30 m in 34 sample areas and the whole Carmel
River area". **Those words repeat this portal's own
numbers: when the record, the regions, the sample areas or the paper's status change, change the
card too** (France was added to it on 2026-11-21, the day its maps went up, and the count of
sample areas went from eight to 19 the same day; the Carmel River area on 2026-11-27, and its 30 m
on 2026-11-28, published 02:58:24 UTC, the embed then 34,421 characters; Japan and the 161st month
on 2026-12-01, published 12:51:20 UTC, the embed then 34,435 characters; the loop with Japan on
2026-12-02, published 03:04:04 UTC, the embed then 34,498 characters; China, the 34 sample areas and the journal on
2026-12-31, published 08:05:50 UTC, the embed then 39,490 characters, with the radiometer's card and the asking above). Until 2026-12-01 the card said "160 monthly maps" on purpose: the record
then had no map for September 2025.

Its loop (`et-v4`, since 2026-12-02 03:04:04 UTC; the lab head: "카드 영상에 일본 넣어") opens on the
globe with ET over all land, comes down on France, goes across to Japan, slides over to the Korean
Peninsula without leaving the map, and goes into the Pyeongchang sample area at 30 m, in mean annual
ET (20.6 s). `et-v3` (from 2026-11-21) was the same without Japan; the loop before it (`et-v2`) went
from the globe straight to the peninsula. The Carmel River area is not in the loop. That shape
is the lab head's word of 2026-11-17: the first version showed only our own maps on the globe
(the background layer switched off) and went into Anmyeon; "show the map with global ET laid on
it first, and Pyeongchang for the 30 m part". The loop is drawn as this portal draws it, from the public copy
of the tiles, so outside the Korean Peninsula its colours are the background layer — another
product. The card names it on the picture in its first caption ("Global background: MODIS ET
(MOD16A2GF)", shown while the globe is in view — three times in `et-v4`, at 0, 5.2 and 19.6 s — and on the still
picture). Keep that caption whenever the card is re-worded or the loop re-timed: it is the rule
"the background is never passed off as ours" applied to a picture. A region's caption starts when
the region fills the frame, not while the globe with the background is still most of the picture. **In pictures of this dataset the lab head wants the global ET on the
globe, named — not the globe left bare.** The pictures and the scripts that make them are in the
HDCA portal's repository (`embed/media/`, `embed/tools/` with a README; `cap_et_v4.py` draws this
loop from a local preview of this portal on the public copy of the four regions, three processes
in about seven minutes). **An old loop's files are not ours alone to remove**: the reel on the lab
site's home page plays loops from that folder (`et-v3` and its own wide copy `et-wide-v2` until its
entry is changed: the reel is the home-page session's block on the Home page), so ask the home-page
session first.

For a few hours the picture also carried a credit line at its top ("Background ET: MOD16A2GF
(NASA) · Imagery © Esri, Maxar, Earthstar Geographics"), which kept the name on screen through
the whole loop. The lab head had the credit lines taken off every card that evening ("지금 모든
섹션카드 background ET: ~, imagery @Esri, 이거 지워"). So from about 3.7 to 7 s of the loop the
neighbouring countries show the background with no name on the picture, and the page no longer
credits the Esri imagery that the loops are drawn over. Both were put to the lab head, with the
option of one small line under the card grid; that is theirs to decide. Do not put text back on
the pictures without their word.

Left:
1. **The full 30 m tiles in public**, at publication. Needs a host with HTTP Range and CORS (see
   "The reduced public copy"). Then `dataBase` in `js/config.js`; the notes about the finest level
   and the sample areas go away by themselves, because a full set has neither.
2. **The GeoTIFFs.** Public address with a DOI, then `cogBase` in `js/config.js`: the Download tab
   shows direct links and the code examples use them.
3. **At publication:** empty `paperStatus` and `notice` in `js/config.js` and write the reference
   into the citation in the About tab; a licence for this repository. Also the card on
   hydroai.net/data: its Status line, and its loop if the public copy of the tiles changes (see
   "The hub card").
4. **Other regions.** The app takes any number of regions (see "Regions" for the steps). France was
   the second (2026-11-21), the Carmel River area the third (2026-11-27, on request), Japan the
   fourth (2026-12-01). With each, look again at the room over the map (`.region-btn`, the container
   rules in `portal.css`), at whether one view of the globe can still hold every mark, and at
   whether marks or labels lie on one another (`MARK_SHARE`).
5. **Sample areas for a further region** are the lab head's decision each time (see the rules
   below). France's were asked when France went up and added the same day: the paper's eleven
   French flux-tower sites, as on the Korean Peninsula. The outlines go into a `--fine` file for
   the region and its copy is rebuilt. Japan went up without any (2026-12-01) and the question was
   put to the lab head with the paper's eight Japanese sites as the recommendation.

## Rules that must survive any redesign

- **Only model output is published as ours.** This repository and the tile store hold the model's
  maps and nothing derived from flux-tower records, which are not ours to redistribute. The one
  thing in the tile store that is not the model's is the background layer, and that is the next
  rule.
- **The background is never passed off as ours.** It is another product, shown for context, named
  wherever a value from it appears, hidden wherever our maps are, and never offered as data. The
  notes on the map say what is published; they do not suggest that maps exist where none do.
- **Ahead of the paper, 30 m only in the sample areas.** A public copy of the tiles holds nothing
  finer than zoom 10 (about 120 m; about 105 m in France) outside the outlines in
  `pipeline/preview_fine_areas.geojson` and `preview_fine_areas_fr.geojson` — today the paper's
  eight Korean and eleven French flux-tower sites. The sample-area tiles are built so that this is
  true pixel by pixel (checked for France over all 173 layers: every pixel inside an outline is
  the full set's, every pixel outside it the zoom-10 cell enlarged); keep it that way. Which areas
  go in is the lab head's decision, not a convenience. One region is public whole at 30 m: the
  Carmel River area, small and made on request, since 2026-11-28 at the lab head's word.
- **Flag extrapolation.** The model was trained on 2016–2024; months outside are marked in the layer
  card, the record calendar, the pixel chart, the Download table and the CSV.
- **Never hide gaps.** A regional mean is a mean over observed pixels, so it is always shown next
  to the share of land observed. The default layer is the gap-free annual climatology.
- **A number beside the map belongs to one region, and says which.** The cards never mix regions:
  a mean, a share of land observed, a histogram and a calendar are the region in focus's, named in
  the card ("On the map · France", "France mean"). Where that region has no map of the layer on
  show the card says so; it does not fall back on another region's numbers.
- **A region is its maps, not the box around them.** What counts as "ours" at a place — for a
  click, the readout, the notes, the cards — is decided by the region's mask.
- **30 m is the grid, not the accuracy**, and regions without flux towers are unvalidated. Both
  statements stay in the About tab.
- **Never promise 30 m where the tiles on hand are coarser.** A reduced copy says what its finest
  level is, everywhere a resolution is named (`fullRes()`); a value read from it is called a cell
  mean, not a pixel.
- **Basemap without labels.** Satellite imagery plus our own city names; public label layers bring
  place-name disputes with them.
- **The globe is the main view; coverage is a fixed picture.** A flat, interactive grey world map
  was tried as the main view and rejected (November 2026). The map stays a globe, and "where data
  exists" is the small image in the coverage card.
- **The page opens on the whole globe.** The only motion of its own is the opening, which ends on
  the globe. An automatic fly-in to the peninsula was tried and dropped (November 2026): the first
  thing a visitor sees is the Earth. **Every region with maps is in sight there, with its mark.**
  (With two regions the globe therefore faces the middle of them and no longer one of them; that
  was put to the lab head when France went up.)
- **The opening leaves nothing behind.** Its classes come off `<html>` when it is done and its
  animations fill backwards only. Otherwise the cards rise again each time a tab is reopened, and a
  panel that fades for another reason (the coverage card's `.dim`) is stuck at the animation's end.
- **The opening globe is never cut by its box.** Check 390 px (a phone, embedded and on its own),
  1440 px and 2048 px or more (the lab head's display) before calling a layout change done.
- **The opening is judged where visitors meet it: on the lab site, after a click on the dataset
  card.** Look at it inside that page's frame, at a laptop height (about 800 px) as well as on a
  large screen, not only at the portal's own address in a tall window. `tests/card_click.py` does
  that on the live Data page (or a local copy of it): it clicks the card and says for each window
  whether the turn started by itself or waited for a scroll, and that it ended on the globe view
  with nothing left behind. Run it after any change to the hub page as well, whoever made it.
- **Never leave a visitor on the loading screen.** The map needs WebGL and cannot be drawn without
  it. Where the browser gives no context (`webglWorks()`), or the map fails to start, or its context
  is lost and has not come back after `LOST_WAIT`, `noMap()` puts a message where the map would be
  — what is wrong and what to do about it — and takes the loading screen away. The cards, the
  layer buttons and the other tabs go on working without the map; keep it so (`applyLayer` and the
  rest already allow for `map` being undefined, because the cards are drawn before the map is
  made).
- **The request endpoint is never taken from the page address.** A link must not be able to
  redirect what people type; it is set in `js/config.js` only.

## Gotchas already paid for

- **Never read tile values back from a canvas.** Safari colour-manages canvas pixels and returned
  values off by one (the tile sums were 0.1 % low) even with `colorSpaceConversion: "none"`. The
  app inflates the PNG itself (`DecompressionStream`) and undoes the row filters (`decodePNG8`);
  the canvas path remains only as a fallback for old browsers. The smoke test compares three
  tiles byte for byte against the pipeline's numbers (`--ref`) — run it with `--browser webkit` too.
- **Raster tile zoom is rounded**, not floored (`RasterTileSource.roundZoom`). Anything that
  guesses which tile is on screen (cursor readout, resolution label) must use
  `Math.round(map.getZoom() + 1)` for 256 px tiles.
- **Land outlines must be cut at the antimeridian.** The usual `world-atlas` TopoJSON is stitched
  for d3 and draws rings around the pole in MapLibre. The files in `assets/` are the planar-safe ones.
- **MapLibre rewrites a marker element's own opacity on the globe.** Fade an inner element instead.
- **Never set `position` on a marker's root element.** MapLibre makes it absolute; overriding that
  turns the marker into a full-width block whose "centre" is half the map away.
- **`form.name` is the form's own property.** Read fields with `form.elements.namedItem("name")`.
- **The archives start at zoom 3 but the globe asks for less.** The opening globe (map zoom about
  1.4) already wants zoom-2 tiles. `coarserDN` averages them in the browser from zoom 3, with the
  pipeline's 25 % rule; without it the data vanishes from the globe just when the whole Earth is in
  view.
- **Report the page's own height to the embedding page, not `scrollHeight`.** Inside a frame that
  starts 3,000 px tall (hydroai.net), `scrollHeight` is never less than the frame, so the frame only
  ever grew and the page ended in a blank stretch. `sendHeight()` measures the body's box.
- **Panels over the map follow the map's width, not the window's.** In the two-column layout a
  1,100 px window leaves a 650 px map. A container query on `.mapwrap` drops the opacity slider and
  the resolution pill there, and `fitPadding()` fits the region to the right of the coverage card.
- **A full-record click costs one small request per month** (161) once each archive's directory is
  cached. If that feels slow on public hosting, build a per-pixel time-series store instead of
  reading 161 archives.
- **A button inside a map marker must stop its click.** Marker elements sit inside the map's canvas
  container, so a click on one also reaches the map as a click on that spot (`stopPropagation` in
  the sample-area tags).
- **Do not fit the map while it is hidden.** With another tab open the map is 0 px wide and
  `fitBounds` gives nonsense; `view=region` waits until the Explore tab is shown.
- **The land outline runs out to sea.** Natural Earth 1:50m is generalised, by up to a few km on
  the Korean east coast. Masking the background with it alone left a coloured fringe along our own
  coast, hence the margin around our maps in `make_background.py` — near the sea only: on land the
  same margin left an empty strip along every border (removed 2026-11-28).
- **A 30 m area looked like 120 m.** Landing on an area at map zoom 11.7 puts 1.6 screen pixels
  on each native pixel. At that size the pixel grid cannot be seen and the thin features (field
  edges, roads, streams) are a pixel or two wide, so the area was hard to tell from the 120 m
  cells around it, on a large high-density screen most of all. The tiles were right (they were
  compared with the native grid); the view was too far out. Hence `goFine` goes in to at least
  3 screen pixels per native pixel.
- **The globe's size on screen depends on where it is centred.** At the same zoom a globe centred
  on 30°N is 1.1 times as wide as one centred on 18°N (1/cos of the centre's latitude). Copying
  another portal's zoom is not copying its size; `globeView()` corrects for it.
- **Camera padding stays set.** `easeTo`/`flyTo`/`jumpTo` with `padding` move the globe sideways,
  and MapLibre keeps that padding for every later move; `cameraForBounds` adds it to the padding it
  is given. Hence `fly` and `boundsCamera`. Without them the peninsula fit and the 30 m areas come
  out off-centre after a visit to the globe view on a narrower window.
- **A transition beats an animation.** The coverage card has `transition: opacity` for its `.dim`.
  When the class that hid it during the opening came off, that transition ran first and the
  animation then took over from a lower opacity: a flicker. `transition: none` while it rises.
- **"The site does not open."** In November 2026 the page stayed on "Loading the catalog…" in the
  lab head's Chrome, the day after a change, and it looked as if the change had broken it. The
  servers and the page were fine. Chrome's graphics process had been killed three times in a few
  minutes the evening before (the machine's graphics card was overloaded), after which Chrome
  keeps graphics acceleration off until it is restarted — and current Chrome does not draw WebGL in
  software instead. `new maplibregl.Map` then throws, and the loading screen was only ever taken
  away by the map's `load` event. Hence the check before the map is made and the message. To tell
  this case from a broken site: in the browser that fails,
  `document.createElement("canvas").getContext("webgl")` is `null`, while a fresh browser opens
  the page.
- **The opening did not run on a laptop.** It first waited for a point two thirds of the way down
  the map to be on screen. At the portal's own address that is always so; inside the lab site's
  frame the map starts 360 px down the page, and in a window under about 800 px tall the page
  just sat there with a small still globe until the visitor scrolled. Hence the two points: the
  middle of the map decides on entry, the lower point only after a wait.
- **A click from the globe went straight into a 30 m area.** "A click beside a square is meant for
  the area" applied below zoom 4.2 too, where the squares are not shown and the whole peninsula is
  a few pixels wide. It applies only where the squares are on screen.
- **`tileZoom()` is capped at the source's top zoom, not the copy's.** With sample areas the source
  goes to zoom 12 while most of the map is zoom-10 cells enlarged; what the numbers stand for at a
  place is `topZoomAt()`, and every label asks that.

- **Neighbouring regions share tiles.** "From zoom 3 on, regions that lie apart never share a tile" stopped
  being true with Japan: the Korean Peninsula and Japan share coarse tiles over the Korea Strait and the East Sea
  (zoom 5 tile 27/12 holds both), and the map's tile there (`getDN`) is put together from both, the first region's
  pixel first. So the smoke test compares each region's own tile (`regionDN`, on the test handle) with the
  pipeline's numbers, not the map's tile. No pixel has values in both (checked at zoom 10 and 12: no tile is in
  both archives there).
- **A box is not a region.** The first build treated a place as "ours" when it lay inside the
  bounding box of the grid. For the Korean Peninsula the box holds a little of China and Russia
  and nobody noticed; the box of France's grid holds Belgium, Switzerland, half of northern Italy
  and Catalonia, where the page would have kept quiet about showing the background. Hence the
  mask in the catalog and `regionAt`.
- **`setTiles` with the same address still reloads the tiles.** The map blinks. When only the
  region in focus changes, the layer on the map is the same; `applyLayer` and `syncBackground`
  remember what the sources were last given and leave them alone unless it changed (it does when
  the colour scale is stretched to the region's own range).
- **The cards must not follow the map while it is on its way somewhere.** A flight from one region
  to another starts over the old one, and the opening turn passes over whatever lies on its way;
  with the cards following every frame they flipped back and forth. `flyingTo` and `introRunning`
  hold them until the move is over (or the visitor takes the map).
- **Asking a PMTiles archive for tiles one by one is slow in Python.** `Reader.get` walks the
  directories again for every tile: the first mask builder took three minutes for the peninsula.
  `tiles_at` in `make_catalog.py` walks them once (2.5 s).
- **A marker behind the globe is still drawn**, at a fifth of its strength, unless it is made with
  `opacityWhenCovered: "0"`. With one region facing the visitor nobody saw it; with two, turning
  the globe leaves the other's mark hanging in space.
- **A button per region needs room.** Two region buttons, the "Go to" list, "Globe" and the
  opacity slider are 505 px wide; the coverage card ends 284 px from the left. Container rules
  drop the slider below an 850 px map and the region buttons below 700 px, where the "Go to"
  list (which starts with the regions) and the choice above the cards do their work.
- **A wide region runs under the coverage card.** Fitting France in the middle of the map put
  Brittany behind the card. `fitRegion` fits a region beside the card when it would otherwise
  reach under it; a narrow one (the peninsula) stays in the middle as before.
- **Sample areas can be neighbours.** The Korean ones are 35 km apart or more and their name tags
  never met. Three of the French ones lie within 22 km of one another beside a city that is
  labelled, one of them with that city's name: at zoom 7 their tags lay on one another and on the
  city's name. Hence `tagRoom` and `placeCities`.
- **A note that stays up went stale.** It was drawn when its kind changed and not again, so after
  a long move at one zoom it still offered the three areas nearest to where it had come up.
- **The CPU server's root disk fills up, and a job that needs /tmp then fails.** Others' files keep `/` at
  100 % (100–200 MB free on 2026-12-18/19). The PMTiles writer keeps every tile of an archive in a Python
  temporary file until `finalize`, and the here-string in `tile_jobs` needs one too: on 2026-12-18, 44 tile jobs
  of China and the Amazon basin died with "No space left on device", and the run's own status lines never
  reached its log. `run_layers.sh` now sets `TMPDIR` and `CPL_TMPDIR` to `$ROOT/tmp` on the NAS; a driver
  script of its own should do the same, and append its status lines one at a time (`echo … >> log`).
- **The NAS fails a read now and then under load** ("TIFFReadEncodedTile() failed", "IReadBlock failed"), and
  the same file reads whole a moment later (checked block by block). `build_tiles.py` tries a failed read or
  warp again after ten seconds (`again()`, up to four times); before that, one such read lost a whole month or
  climatology layer and the driver had to run the job again.
- **Other regions are listed in folder order unless told otherwise.** With `amazon/` and `cn/` beside `fr/`
  the page would have named "the Korean Peninsula, the Amazon basin, China, France, Japan". The first region's
  catalog takes `--order fr,jp,cn,amazon` (in `local.env`'s `CATALOG_ARGS`): the order they were added. Since
  2026-12-20 it is `--order fr,jp,cn --leave-out amazon`: a folder inside the set is listed unless left out by name.
- **A region held back still shows up wherever its folder is found.** Besides the first catalog, the background's
  `--hide` list, the coverage picture's `--region` list and the Korean copy's `--link` list name regions one by one,
  and `tests/make_tile_ref.py` now skips a region folder the first catalog does not list. A background made with the
  held-back region's `--hide` would leave a blank hole on the globe where nothing is drawn.

## Not done yet

- Province and county means (click a region for its series without reading pixels).
- The between-fold spread (band 2) as a selectable layer.
- Favicon, Korean UI text, and a dark theme.
