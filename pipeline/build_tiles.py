#!/usr/bin/env python3
"""One raster (any CRS) -> 8-bit numeric Web-Mercator tile pyramid in a single PMTiles file.

Every tile is a 256 x 256 8-bit grayscale PNG that carries *values*, not colours:

    DN 0..254  ->  value = DN * dn_step      (physical units, e.g. mm/month)
    DN 255     ->  no data

The browser colours the tiles itself, so the legend range can change and the value under
the cursor is exact to one dn_step.

How the pyramid is made
  1. The source band is warped once to EPSG:3857 on the exact pixel grid of --zmax
     (bilinear, no-data aware).  z12 is ~30 m on the ground at 38 N, i.e. native resolution.
  2. Coarser levels are area averages of the valid full-resolution pixels (sum and count are
     carried down level by level, so every level is the mean of the base pixels it covers).
  3. A coarse pixel is written only when at least --min-cover of its area has data, so cloud
     gaps stay visible when zoomed out instead of being smeared over.

Statistics (mean, percentiles, valid-pixel count, histogram) are taken from the source grid,
not from the warped tiles: Web Mercator has more pixels per square kilometre toward the north,
so a plain mean over tile pixels would lean toward northern values.

--chunk builds the base grid one tile of zoom zmax-4 (4,096 px square at zoom 12) at a time and
skips the ones with no data, then makes the coarser levels from the sums and counts it carried
down to that zoom. Same levels, same rule; memory is that of one such tile instead of the whole
grid. For a large grid that is mostly sea: Japan's zoom-12 grid is 81,920 px square (6.7 Gpx),
about 6 % of it land; the whole grid at once wants some 50 GB, one chunk a few hundred MB.
Without it the whole grid is warped at once, as the Korean Peninsula and France were built.

--pieces FILE builds one layer from many files instead of one: a region whose maps come in pieces
(China one file per province, all on one grid; the Amazon basin one file per HLS tile, each on the grid of its
UTM zone). FILE is a JSON list of {"path": ..., "own": null | "mgrs"}. Each chunk is warped from the pieces that
hold data in it (a piece's no-data lets the others show through), so no mosaic is ever made, and the
statistics are the sum of the pieces' native-grid histograms. Where pieces overlap (HLS tiles reach about
9.8 km into their eastern and southern neighbours' 100 km squares, and the squares at the edge of a UTM zone
reach over into the next zone) a pixel would be counted twice, so a piece marked "mgrs" counts only the pixels
of its own MGRS square that lie inside its own UTM zone. (Reading through one VRT mosaic of the pieces gives the
same numbers but costs far more: a VRT with no-data puts every source together pixel by pixel over the whole of
its box — over an hour a month for China.)

--emit-max Z writes the levels above Z only where they touch one of the areas named by --keep (a GeoJSON
file of polygons, the sample areas of the public copy): the base grid is still warped and every level is
still made from it, so the levels up to Z are the same as without it, but the PNGs of the finest levels
are not made or kept elsewhere. For a region too large for its finest levels to be of use anywhere but
the sample areas (China: some 15 Gpx of 30 m pixels a month), that is most of the work and of the bytes.

Needs: python3, numpy, GDAL python bindings (osgeo), Pillow, pmtiles (pip).
"""
import argparse
import io
import json
import math
import os
import sys
import time

import numpy as np
from osgeo import gdal
from PIL import Image
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

R = 6378137.0
ORIGIN = math.pi * R            # 20037508.342789244
TILE = 256
NODATA_DN = 255
STRIP = 4096                    # rows per chunk when quantizing the big base array


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def tile_range(ext, z):
    """Tile index range (inclusive) covering an EPSG:3857 extent at zoom z."""
    xmin, ymin, xmax, ymax = ext
    span = 2 * ORIGIN / 2 ** z
    eps = span * 1e-9
    tx0 = int(math.floor((xmin + ORIGIN + eps) / span))
    tx1 = int(math.ceil((xmax + ORIGIN - eps) / span)) - 1
    ty0 = int(math.floor((ORIGIN - ymax + eps) / span))
    ty1 = int(math.ceil((ORIGIN - ymin - eps) / span)) - 1
    return tx0, ty0, tx1, ty1


def merc_to_lonlat(x, y):
    return math.degrees(x / R), math.degrees(math.atan(math.sinh(y / R)))


def again(fn, *args, tries=4, wait=10, **kw):
    """fn(*args, **kw), tried again after a pause when the storage fails a read. The lab's NAS does that now
    and then under load ("TIFFReadEncodedTile() failed"), and the same file reads fine a moment later."""
    for i in range(tries):
        try:
            return fn(*args, **kw)
        except RuntimeError as e:
            if i == tries - 1 or not any(w in str(e) for w in ("IReadBlock", "TIFFRead", "Read error", "I/O error")):
                raise
            log(f"  a read failed ({str(e)[:140]}); trying again in {wait}s")
            time.sleep(wait)


def block_sum(a, dtype):
    """2 x 2 block sum of a 2-D array with even dimensions."""
    h, w = a.shape
    return a.reshape(h // 2, 2, w // 2, 2).sum(axis=(1, 3), dtype=dtype)


def native_histogram(band, nodata, rows=2048, cell=0):
    """Histogram of the raw values of a band on its own grid (strip by strip, so memory stays small).
    With cell > 0 also a grid of cell x cell blocks of the band, True where a block holds any value."""
    hist = np.zeros(65536, np.int64)
    has = np.zeros(((band.YSize + cell - 1) // cell, (band.XSize + cell - 1) // cell), bool) if cell else None
    for r0 in range(0, band.YSize, rows):
        a = again(band.ReadAsArray, 0, r0, band.XSize, min(rows, band.YSize - r0))
        hist += np.bincount(a.ravel(), minlength=65536)
        if cell:
            v = a != nodata
            h, w = v.shape
            v = np.pad(v, ((0, -h % cell), (0, -w % cell)))
            has[r0 // cell:(r0 + h + cell - 1) // cell] |= v.reshape(v.shape[0] // cell, cell, v.shape[1] // cell, cell).any(axis=(1, 3))
    hist[nodata] = 0
    return hist, has


def open_piece(path, level):
    """A piece at its overview of this level, or at full resolution when level < 0 or the file has no such overview
    (Macao's map, 272 x 416 pixels, has none)."""
    ds = gdal.Open(path)
    if level < 0 or level >= ds.GetRasterBand(1).GetOverviewCount():
        return ds
    ds = None
    return gdal.OpenEx(path, gdal.OF_RASTER, open_options=[f"OVERVIEW_LEVEL={level}"])


def own_mask(ds, cell):
    """For an HLS tile on the grid of its UTM zone: a boolean grid of cell x cell blocks, True for the blocks
    whose middle lies in the tile's own 100 km MGRS square and inside its UTM zone, and the pixel window of that
    square (col0, row0, col1, row1). The tile reaches some 9.8 km beyond the square to the east and south, where
    its neighbours have the same ground."""
    from osgeo import osr
    gt = ds.GetGeoTransform()
    s = osr.SpatialReference(wkt=ds.GetProjection())
    zone = s.GetUTMZone()
    x0 = round(gt[0] / 100000) * 100000
    y1 = round(gt[3] / 100000) * 100000
    c0, r0 = max(0, round((x0 - gt[0]) / gt[1])), max(0, round((gt[3] - y1) / -gt[5]))
    c1 = min(ds.RasterXSize, round((x0 + 100000 - gt[0]) / gt[1]))
    r1 = min(ds.RasterYSize, round((gt[3] - (y1 - 100000)) / -gt[5]))
    nby, nbx = (ds.RasterYSize + cell - 1) // cell, (ds.RasterXSize + cell - 1) // cell
    m = np.zeros((nby, nbx), bool)
    m[r0 // cell:(r1 + cell - 1) // cell, c0 // cell:(c1 + cell - 1) // cell] = True
    if zone:
        g = osr.SpatialReference()
        g.ImportFromEPSG(4326)
        for r in (s, g):
            r.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        ct = osr.CoordinateTransformation(s, g)
        rows, cols = np.nonzero(m)
        xs = gt[0] + (cols + 0.5) * cell * gt[1]
        ys = gt[3] + (rows + 0.5) * cell * gt[5]
        lon = np.array(ct.TransformPoints(np.column_stack([xs, ys]).tolist()))[:, 0]
        west = -180 + 6 * (abs(zone) - 1)
        out = (lon < west) | (lon >= west + 6)
        m[rows[out], cols[out]] = False
    return m, (c0, r0, c1, r1)


def piece_histogram(ds, nodata, cell, own):
    """native_histogram for one piece: the histogram counts only the piece's own pixels (own_mask) when own is
    "mgrs", every pixel otherwise; the has-grid covers the whole piece (all its data is warped)."""
    band = ds.GetRasterBand(1)
    if own != "mgrs":
        return native_histogram(band, nodata, cell=cell)
    m, _ = own_mask(ds, cell)
    hist = np.zeros(65536, np.int64)
    has = np.zeros(m.shape, bool)
    rows = 2048 - 2048 % cell
    for r0 in range(0, band.YSize, rows):
        a = again(band.ReadAsArray, 0, r0, band.XSize, min(rows, band.YSize - r0))
        h, w = a.shape
        mine = np.repeat(np.repeat(m[r0 // cell:(r0 + h + cell - 1) // cell], cell, axis=0)[:h], cell, axis=1)[:, :w]
        hist += np.bincount(a[mine].ravel(), minlength=65536)
        v = a != nodata
        v = np.pad(v, ((0, -h % cell), (0, -w % cell)))
        has[r0 // cell:(r0 + h + cell - 1) // cell] |= v.reshape(v.shape[0] // cell, cell, v.shape[1] // cell, cell).any(axis=(1, 3))
    hist[nodata] = 0
    return hist, has


def tiles_with_data(src, has, cell, z, rng):
    """The tiles of zoom z (inside rng = tx0, ty0, tx1, ty1) that a block of `has` with data touches. Each block
    with data and its eight neighbours are taken to Web Mercator by their centres; a block is far smaller than a
    tile (cell x 30 m against some 120 km), so with the neighbours every pixel near a tile edge is accounted for."""
    from osgeo import osr
    pad = np.pad(has, 1)
    grown = np.zeros_like(has)
    for dy in range(3):
        for dx in range(3):
            grown |= pad[dy:dy + has.shape[0], dx:dx + has.shape[1]]
    rows, cols = np.nonzero(grown)
    gt = src.GetGeoTransform()
    xs = gt[0] + (cols + 0.5) * cell * gt[1] + (rows + 0.5) * cell * gt[2]
    ys = gt[3] + (cols + 0.5) * cell * gt[4] + (rows + 0.5) * cell * gt[5]
    s_srs = osr.SpatialReference(wkt=src.GetProjection())
    m_srs = osr.SpatialReference()
    m_srs.ImportFromEPSG(3857)
    for r in (s_srs, m_srs):
        r.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ct = osr.CoordinateTransformation(s_srs, m_srs)
    out = set()
    span = 2 * ORIGIN / 2 ** z
    for i in range(0, len(xs), 200000):
        pts = np.array(ct.TransformPoints(np.column_stack([xs[i:i + 200000], ys[i:i + 200000]]).tolist()))
        tx = np.floor((pts[:, 0] + ORIGIN) / span).astype(np.int64)
        ty = np.floor((ORIGIN - pts[:, 1]) / span).astype(np.int64)
        out.update(zip(tx.tolist(), ty.tolist()))
    tx0, ty0, tx1, ty1 = rng
    return sorted((x, y) for x, y in out if tx0 <= x <= tx1 and ty0 <= y <= ty1)


def quantize(arr, nodata, k):
    """Base level: raw values -> DN (uint8), and the number of pixels with a value."""
    q = np.empty(arr.shape, np.uint8)
    n = 0
    for r0 in range(0, arr.shape[0], STRIP):
        blk = arr[r0:r0 + STRIP]
        ok = blk != nodata
        n += int(ok.sum())
        qq = np.minimum(np.rint(blk.astype(np.float32) * k), NODATA_DN - 1).astype(np.uint8)
        qq[~ok] = NODATA_DN
        q[r0:r0 + STRIP] = qq
    return q, n


def sums(arr, nodata):
    """Sum and count of the valid base pixels in each pixel of the next coarser level (arr is overwritten)."""
    valid = arr != nodata
    arr[~valid] = 0
    return block_sum(arr, np.uint64), block_sum(valid, np.uint32)


def emit_level(sink, s, c, z, x0, y0, zmax, min_cover, k, quiet=False):
    """One coarser level from the sum and count of the valid base pixels under each of its pixels."""
    full = 4 ** (zmax - z)
    keep = c >= max(1, int(math.ceil(min_cover * full)))
    mean = np.zeros(s.shape, np.float32)
    np.divide(s, c, out=mean, where=c > 0, casting="unsafe")
    q = np.full(s.shape, NODATA_DN, np.uint8)
    q[keep] = np.minimum(np.rint(mean[keep] * k), NODATA_DN - 1)
    del mean, keep
    sink.emit(z, x0, y0, q, quiet)


def down(s, c, x0, y0):
    """The sums and counts one zoom coarser; pads to whole pairs of tiles first."""
    nty, ntx = s.shape[0] // TILE, s.shape[1] // TILE
    pl = TILE if x0 % 2 else 0
    pr = TILE if (x0 + ntx) % 2 else 0
    pt = TILE if y0 % 2 else 0
    pb = TILE if (y0 + nty) % 2 else 0
    if pl or pr or pt or pb:
        s = np.pad(s, ((pt, pb), (pl, pr)))
        c = np.pad(c, ((pt, pb), (pl, pr)))
    x0, y0 = (x0 - (1 if pl else 0)) // 2, (y0 - (1 if pt else 0)) // 2
    return block_sum(s, np.uint64), block_sum(c, np.uint32), x0, y0


def keep_tiles(path, emit_max, zmax):
    """{zoom: set of (x, y)} of the tiles above emit_max that touch the bounding box of an area of a GeoJSON
    file (the same tiles make_preview_copy.py takes for its .fine archives)."""
    doc = json.load(open(path))
    keep = {}
    for z in range(emit_max + 1, zmax + 1):
        n = TILE * 2 ** z
        s = keep.setdefault(z, set())
        for f in doc["features"]:
            ring = f["geometry"]["coordinates"][0]
            lons, lats = [p[0] for p in ring], [p[1] for p in ring]
            px = lambda lon: (lon + 180) / 360 * n
            py = lambda lat: (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
            x0, x1 = int(px(min(lons)) // TILE), int(px(max(lons)) // TILE)
            y0, y1 = int(py(max(lats)) // TILE), int(py(min(lats)) // TILE)
            s.update((x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1))
    return keep


class TileSink:
    def __init__(self, emit_max=99, keep=None):
        self.tiles = []          # (tileid, png bytes)
        self.per_zoom = {}
        self.emit_max = emit_max
        self.keep = keep or {}

    def emit(self, z, x0, y0, q, quiet=False):
        """Cut a level array (uint8 DN) into tiles; skip tiles with no data at all, and above emit_max those
        that touch no area to keep."""
        nty, ntx = q.shape[0] // TILE, q.shape[1] // TILE
        n = nbytes = 0
        only = self.keep.get(z, set()) if z > self.emit_max else None
        if only is not None and not any(x0 <= x < x0 + ntx and y0 <= y < y0 + nty for x, y in only):
            return
        for j in range(nty):
            row = q[j * TILE:(j + 1) * TILE]
            if row.min() == NODATA_DN:
                continue
            for i in range(ntx):
                if only is not None and (x0 + i, y0 + j) not in only:
                    continue
                blk = row[:, i * TILE:(i + 1) * TILE]
                if blk.min() == NODATA_DN:
                    continue
                buf = io.BytesIO()
                Image.fromarray(np.ascontiguousarray(blk), "L").save(buf, "PNG", optimize=True)
                data = buf.getvalue()
                self.tiles.append((zxy_to_tileid(z, x0 + i, y0 + j), data))
                n += 1
                nbytes += len(data)
        pz = self.per_zoom.setdefault(z, {"tiles": 0, "bytes": 0})
        pz["tiles"] += n
        pz["bytes"] += nbytes
        if not quiet:
            log(f"  z{z:<2d} {n:6d} tiles  {nbytes / 1e6:8.2f} MB")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default="", help="the raster (any CRS); or leave out and give --pieces")
    ap.add_argument("--pieces", default="", help="JSON list of pieces ({path, own}) that make the layer together")
    ap.add_argument("--out", required=True, help="output .pmtiles")
    ap.add_argument("--stats", required=True, help="output .json with layer statistics")
    ap.add_argument("--id", required=True, help="layer id written to the stats/metadata")
    ap.add_argument("--band", type=int, default=1)
    ap.add_argument("--src-scale", type=float, default=0.1, help="physical value = raw * src_scale")
    ap.add_argument("--dn-step", type=float, default=1.0, help="physical units per DN")
    ap.add_argument("--units", default="mm/month")
    ap.add_argument("--zmin", type=int, default=3)
    ap.add_argument("--zmax", type=int, default=12)
    ap.add_argument("--min-cover", type=float, default=0.25)
    ap.add_argument("--resample", default="bilinear")
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--chunk", action="store_true",
                    help="build the base grid one zoom-(zmax-4) tile at a time and skip tiles without data (low memory)")
    ap.add_argument("--emit-max", type=int, default=99,
                    help="write the levels above this zoom only where they touch an area of --keep")
    ap.add_argument("--keep", default="", help="GeoJSON of the areas whose finest levels are written (with --emit-max)")
    ap.add_argument("--count-res", type=float, default=0,
                    help="with --ovr-level: the grid size, in the pieces' units, that the statistics count pixels at (30 for "
                         "the 30 m maps); default: each piece's own full resolution")
    ap.add_argument("--ovr-level", type=int, default=-1,
                    help="with --pieces, --emit-max and --keep: make the levels up to --emit-max from this overview of the "
                         "pieces (0 = the first, half the resolution) and only the sample areas from their full resolution")
    ap.add_argument("--fine-pieces", default="",
                    help="with --ovr-level: the pieces at full resolution for the sample areas, when they are other files "
                         "than --pieces (a climatology's: crops of the pieces around the areas); default: --pieces")
    ap.add_argument("--meta", action="append", default=[], help="extra key=value for the stats json")
    a = ap.parse_args()
    if a.emit_max < a.zmax and not a.keep:
        sys.exit("--emit-max below --zmax needs --keep (or every tile above it would be dropped)")
    ovr = a.ovr_level >= 0
    if ovr and not (a.pieces and a.emit_max < a.zmax):
        sys.exit("--ovr-level needs --pieces, --emit-max below --zmax and --keep")
    ZB = a.emit_max if ovr else a.zmax       # the zoom of the base grid that is warped for the whole region

    gdal.UseExceptions()
    gdal.SetConfigOption("GDAL_CACHEMAX", "4096")
    t0 = time.time()

    CELL = 32                                # chunked mode: blocks of 32 x 32 source pixels say where there is data
    pieces = json.load(open(a.pieces)) if a.pieces else None
    if pieces is not None:
        if a.band != 1:
            sys.exit("--pieces reads band 1")
        a.chunk = True                       # pieces are always warped a chunk at a time
        srcs = [open_piece(pc["path"], a.ovr_level) for pc in pieces]
        src = srcs[0]
        a.src = a.src or a.pieces
    else:
        src = gdal.Open(a.src)
    nodata = src.GetRasterBand(a.band).GetNoDataValue()
    if nodata is None:
        sys.exit("source band has no nodata value")
    nodata = int(nodata)
    tags = src.GetMetadata() or {}
    native_px = (int(sum(d.RasterXSize * d.RasterYSize for d in srcs)) if pieces is not None
                 else int(src.RasterXSize) * int(src.RasterYSize))      # of the grid read (an overview's, with --ovr-level)
    if pieces is None:
        log(f"{a.id}: {a.src}  {src.RasterXSize} x {src.RasterYSize}  nodata={nodata}")
        hist_raw, has = native_histogram(src.GetRasterBand(a.band), nodata, cell=CELL if a.chunk else 0)
    else:
        log(f"{a.id}: {len(pieces)} pieces from {a.pieces}  nodata={nodata}")
        hist_raw = np.zeros(65536, np.int64)
        has_p = []
        for i, pc in enumerate(pieces):
            for attempt in range(3):
                try:
                    h_, g_ = piece_histogram(srcs[i], nodata, CELL, pc.get("own"))
                    break
                except RuntimeError as e:
                    # a read that failed keeps failing on the same handle (2026-12-19, four tries in 30 s), and the
                    # same file opened afresh reads whole: open it again
                    if attempt == 2 or "TIFFRead" not in str(e) and "IReadBlock" not in str(e):
                        raise
                    log(f"  {os.path.basename(pc['path'])}: opening it again ({str(e)[:100]})")
                    srcs[i] = None
                    time.sleep(10)
                    srcs[i] = open_piece(pc["path"], a.ovr_level)
            ds = srcs[i]
            if ovr:
                # an overview pixel is the mean of the full-resolution pixels under it (the student's COGs have AVERAGE
                # overviews): counted as that many pixels, so the counts and shares are on the scale of the 30 m grid.
                # --count-res names that grid: a climatology made from the overviews is itself a 120 m file, and its
                # own resolution would count its pixels as 120 m ones (16 times too few; 2026-12-19)
                res0 = a.count_res
                if not res0:
                    full = gdal.Open(pc["path"])
                    res0 = full.GetGeoTransform()[1]
                    full = None
                h_ *= round(ds.GetGeoTransform()[1] / res0) ** 2
            hist_raw += h_
            has_p.append(g_)
    n_valid = int(hist_raw.sum())
    if n_valid == 0:
        sys.exit("no valid pixels")
    log(f"  {'overview' if ovr else 'native'} grid: {n_valid / 1e6:.1f} M valid px{' (as 30 m pixels)' if ovr else ''} ({time.time() - t0:.0f}s)")

    # ---- 1. footprint in EPSG:3857, snapped to the tile grid --------------------------------
    def extent_3857(ds):
        probe = gdal.Warp("", ds, format="VRT", dstSRS="EPSG:3857")
        g = probe.GetGeoTransform()
        e = (g[0], g[3] + g[5] * probe.RasterYSize, g[0] + g[1] * probe.RasterXSize, g[3])
        probe = None
        return e
    if pieces is None:
        ext = extent_3857(src)
    else:
        ext_p = [extent_3857(ds) for ds in srcs]
        es = [e for e, hp in zip(ext_p, has_p) if hp.any()]
        ext = (min(e[0] for e in es), min(e[1] for e in es), max(e[2] for e in es), max(e[3] for e in es))
    zal = max(a.zmin, ZB - 4)            # base grid aligned to tiles of this zoom: no padding of big arrays
    ax0, ay0, ax1, ay1 = tile_range(ext, zal)
    f = 2 ** (ZB - zal)
    tx0, ty0 = ax0 * f, ay0 * f
    tx1, ty1 = (ax1 + 1) * f - 1, (ay1 + 1) * f - 1
    span = 2 * ORIGIN / 2 ** ZB
    bounds = (tx0 * span - ORIGIN, ORIGIN - (ty1 + 1) * span, (tx1 + 1) * span - ORIGIN, ORIGIN - ty0 * span)
    W, H = (tx1 - tx0 + 1) * TILE, (ty1 - ty0 + 1) * TILE
    log(f"  z{ZB} grid: tiles x {tx0}..{tx1}  y {ty0}..{ty1}  ->  {W} x {H} px ({W * H / 1e6:.0f} M)")

    k = a.src_scale / a.dn_step
    one = f"/vsimem/one_{os.getpid()}.vrt"
    if pieces is None:
        gdal.Translate(one, src, format="VRT", bandList=[a.band])
    else:
        ones = []
        for i, ds in enumerate(srcs):
            o = f"/vsimem/one_{os.getpid()}_{i}.vrt"
            gdal.Translate(o, ds, format="VRT", bandList=[1])
            ones.append(o)

    def warp(out_bounds, w, h, use=None):
        ds = again(gdal.Warp, "", one if use is None else use, format="MEM", dstSRS="EPSG:3857", outputBounds=out_bounds, width=w, height=h,
                       resampleAlg=a.resample, srcNodata=nodata, dstNodata=nodata,
                       outputType=gdal.GDT_UInt16, multithread=True,
                       warpOptions=[f"NUM_THREADS={a.threads}", "INIT_DEST=NO_DATA"], warpMemoryLimit=4000)
        arr = ds.GetRasterBand(1).ReadAsArray()
        ds = None
        return arr

    sink = TileSink(a.emit_max, keep_tiles(a.keep, a.emit_max, a.zmax) if a.emit_max < a.zmax else None)
    if not a.chunk:
        # ---- 2. warp one band to that grid --------------------------------------------------
        arr = warp(bounds, W, H)
        gdal.Unlink(one)
        log(f"  warped in {time.time() - t0:.0f}s")

        # ---- 3. base level: quantize; statistics from the native-grid histogram -------------
        q, tile_valid = quantize(arr, nodata, k)
        sink.emit(ZB, tx0, ty0, q)
        del q

        # ---- 4. coarser levels: carry sum and count of valid base pixels --------------------
        s, c = sums(arr, nodata)
        del arr
        z, x0, y0 = ZB - 1, tx0 // 2, ty0 // 2
        while True:
            emit_level(sink, s, c, z, x0, y0, ZB, a.min_cover, k)
            if z == a.zmin:
                break
            s, c, x0, y0 = down(s, c, x0, y0)
            z -= 1
    else:
        # ---- 2-4, one tile of zoom zal at a time: base level and the levels down to zal ------
        if pieces is None:
            todo = tiles_with_data(src, has, CELL, zal, (ax0, ay0, ax1, ay1))
            users = None
        else:
            users = {}                       # chunk -> the pieces with data in it
            for i, (ds, hp) in enumerate(zip(srcs, has_p)):
                if hp.any():
                    for xy in tiles_with_data(ds, hp, CELL, zal, (ax0, ay0, ax1, ay1)):
                        users.setdefault(xy, []).append(ones[i])
            todo = sorted(users)
        log(f"  {len(todo)} of {(ax1 - ax0 + 1) * (ay1 - ay0 + 1)} tiles of z{zal} hold data")
        S = np.zeros(((ay1 - ay0 + 1) * TILE, (ax1 - ax0 + 1) * TILE), np.uint64)
        C = np.zeros(S.shape, np.uint32)
        sz = f * TILE
        aspan = 2 * ORIGIN / 2 ** zal
        tile_valid = 0
        for i, (ax, ay) in enumerate(todo):
            cb = (ax * aspan - ORIGIN, ORIGIN - (ay + 1) * aspan, (ax + 1) * aspan - ORIGIN, ORIGIN - ay * aspan)
            arr = warp(cb, sz, sz, None if users is None else users[(ax, ay)])
            q, n = quantize(arr, nodata, k)
            tile_valid += n
            if n:
                sink.emit(ZB, ax * f, ay * f, q, quiet=True)
            del q
            if n:
                s, c = sums(arr, nodata)
                z, x0, y0 = ZB - 1, ax * f // 2, ay * f // 2
                while True:
                    emit_level(sink, s, c, z, x0, y0, ZB, a.min_cover, k, quiet=True)
                    if z == zal:
                        break
                    s, c, x0, y0 = down(s, c, x0, y0)
                    z -= 1
                S[(ay - ay0) * TILE:(ay - ay0 + 1) * TILE, (ax - ax0) * TILE:(ax - ax0 + 1) * TILE] = s
                C[(ay - ay0) * TILE:(ay - ay0 + 1) * TILE, (ax - ax0) * TILE:(ax - ax0 + 1) * TILE] = c
                del s, c
            del arr
            if (i + 1) % 25 == 0:
                log(f"  {i + 1}/{len(todo)} chunks ({time.time() - t0:.0f}s)")
        if pieces is None:
            gdal.Unlink(one)
        else:
            for o in ones:
                gdal.Unlink(o)
        for z in range(ZB, zal - 1, -1):
            pz = sink.per_zoom.get(z, {"tiles": 0, "bytes": 0})
            log(f"  z{z:<2d} {pz['tiles']:6d} tiles  {pz['bytes'] / 1e6:8.2f} MB")
        # ---- the levels below zal, from the sums and counts carried down to it -------------
        s, c, x0, y0, z = S, C, ax0, ay0, zal
        del S, C
        while z > a.zmin:
            s, c, x0, y0 = down(s, c, x0, y0)
            z -= 1
            emit_level(sink, s, c, z, x0, y0, ZB, a.min_cover, k)
        log(f"  chunks done in {time.time() - t0:.0f}s")

    if ovr:
        # ---- the sample areas at full resolution: the levels above ZB, only for the tiles that touch an area -----
        fz = 2 ** (a.zmax - ZB)
        boxes = sorted({(x // fz, y // fz) for x, y in sink.keep.get(a.zmax, set())})
        bspan = 2 * ORIGIN / 2 ** ZB
        near = lambda e: any(e[0] < (bx + 1) * bspan - ORIGIN and e[2] > bx * bspan - ORIGIN and
                             e[1] < ORIGIN - by * bspan and e[3] > ORIGIN - (by + 1) * bspan for bx, by in boxes)
        srcs = None                                          # let go of the overviews: 721 HLS tiles twice is too many open files
        if a.fine_pieces:
            nsrcs = [gdal.Open(pc["path"]) for pc in json.load(open(a.fine_pieces))]
            nexts = [extent_3857(ds) for ds in nsrcs]
        else:                                                # the pieces themselves, at full resolution: those near an area
            near_i = [i for i, e in enumerate(ext_p) if near(e)]
            nsrcs = [gdal.Open(pieces[i]["path"]) for i in near_i]
            nexts = [extent_3857(ds) for ds in nsrcs]
        nones = {}
        n_fine = 0
        for bx, by in boxes:
            bb = (bx * bspan - ORIGIN, ORIGIN - (by + 1) * bspan, (bx + 1) * bspan - ORIGIN, ORIGIN - by * bspan)
            use = []
            for i, e in enumerate(nexts):
                if e[0] < bb[2] and e[2] > bb[0] and e[1] < bb[3] and e[3] > bb[1]:
                    if i not in nones:
                        o = f"/vsimem/fine_{os.getpid()}_{i}.vrt"
                        gdal.Translate(o, nsrcs[i], format="VRT", bandList=[1])
                        nones[i] = o
                    use.append(nones[i])
            if not use:
                continue
            arr = warp(bb, fz * TILE, fz * TILE, use)
            q, n = quantize(arr, nodata, k)
            if n:
                sink.emit(a.zmax, bx * fz, by * fz, q, quiet=True)
                s, c = sums(arr, nodata)
                z, x0, y0 = a.zmax - 1, bx * fz // 2, by * fz // 2
                while z > ZB:
                    emit_level(sink, s, c, z, x0, y0, a.zmax, a.min_cover, k, quiet=True)
                    s, c, x0, y0 = down(s, c, x0, y0)
                    z -= 1
                n_fine += 1
            del arr, q
        for o in nones.values():
            gdal.Unlink(o)
        for z in range(a.zmax, ZB, -1):
            pz = sink.per_zoom.get(z, {"tiles": 0, "bytes": 0})
            log(f"  z{z:<2d} {pz['tiles']:6d} tiles  {pz['bytes'] / 1e6:8.2f} MB  (full resolution, sample areas only)")
        log(f"  sample areas: {n_fine} of {len(boxes)} boxes of z{ZB} hold data ({time.time() - t0:.0f}s)")

    # ---- statistics from the native-grid histogram ----------------------------------------
    vals = np.arange(65536, dtype=np.float64) * a.src_scale
    cdf = np.cumsum(hist_raw) / n_valid

    def pct(p):
        return float(vals[int(np.searchsorted(cdf, p / 100.0))])

    clipped = int(hist_raw[int(math.floor((NODATA_DN - 0.5) / k)) + 1:].sum())
    stats = {
        "id": a.id, "units": a.units, "dn_step": a.dn_step, "nodata_dn": NODATA_DN,
        "valid_px": n_valid, "tile_valid_px": tile_valid,
        "native_px": native_px,
        "mean": float((vals * hist_raw).sum() / n_valid),
        "p01": pct(1), "p02": pct(2), "p25": pct(25), "p50": pct(50), "p75": pct(75),
        "p98": pct(98), "p99": pct(99), "max": float(vals[np.nonzero(hist_raw)[0][-1]]),
        "clipped_px": clipped,
        "hist_dn": np.bincount(np.minimum(np.rint(np.arange(65536) * k), NODATA_DN - 1).astype(np.int64),
                               weights=hist_raw, minlength=256)[:255].astype(np.int64).tolist(),
    }
    log(f"  valid {n_valid / 1e6:.1f} M px  mean {stats['mean']:.1f}  p2 {stats['p02']:.0f}  "
        f"p50 {stats['p50']:.0f}  p98 {stats['p98']:.0f}  max {stats['max']:.0f} {a.units}  clipped {clipped}")

    # ---- 5. write PMTiles -------------------------------------------------------------------
    sink.tiles.sort(key=lambda t: t[0])
    lon0, lat0 = merc_to_lonlat(ext[0], ext[1])
    lon1, lat1 = merc_to_lonlat(ext[2], ext[3])
    header = {
        "tile_type": TileType.PNG, "tile_compression": Compression.NONE,
        "min_zoom": a.zmin, "max_zoom": a.zmax,
        "min_lon_e7": int(lon0 * 1e7), "min_lat_e7": int(lat0 * 1e7),
        "max_lon_e7": int(lon1 * 1e7), "max_lat_e7": int(lat1 * 1e7),
        "center_zoom": 6, "center_lon_e7": int((lon0 + lon1) / 2 * 1e7),
        "center_lat_e7": int((lat0 + lat1) / 2 * 1e7),
    }
    meta = {"name": a.id, "format": "png", "type": "overlay",
            "encoding": {"kind": "numeric-8bit", "dn_step": a.dn_step, "nodata_dn": NODATA_DN, "units": a.units},
            "description": "Numeric browse tiles: value = DN * dn_step, DN 255 = no data"}
    tmp = a.out + ".part"
    with open(tmp, "wb") as fh:
        w = Writer(fh)
        for tid, data in sink.tiles:
            w.write_tile(tid, data)
        w.finalize(header, meta)
    os.replace(tmp, a.out)

    stats.update({
        "file": os.path.basename(a.out), "bytes": os.path.getsize(a.out),
        "tiles": len(sink.tiles), "per_zoom": {str(z): v for z, v in sorted(sink.per_zoom.items())},
        "zmin": a.zmin, "zmax": a.zmax, "min_cover": a.min_cover, "resample": a.resample,
        **({"emit_max": a.emit_max, "keep": os.path.basename(a.keep)} if a.emit_max < a.zmax else {}),
        **({"ovr_level": a.ovr_level, "stats_from": "the pieces' overview (AVERAGE), counted as 30 m pixels"} if ovr else {}),
        "bounds_lonlat": [round(lon0, 5), round(lat0, 5), round(lon1, 5), round(lat1, 5)],
        "src": os.path.basename(a.src), **({"pieces": len(pieces)} if pieces is not None else {}),
        "src_tags": {t: tags[t] for t in ("ym", "period_flag", "sensors", "model", "created") if t in tags},
        "elapsed_s": round(time.time() - t0, 1),
    })
    for kv in a.meta:
        key, _, val = kv.partition("=")
        stats[key] = val
    with open(a.stats + ".part", "w") as fh:
        json.dump(stats, fh)
    os.replace(a.stats + ".part", a.stats)
    log(f"  done: {len(sink.tiles)} tiles, {stats['bytes'] / 1e6:.1f} MB, {stats['elapsed_s']:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
