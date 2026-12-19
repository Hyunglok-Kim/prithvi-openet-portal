#!/usr/bin/env python3
"""One virtual raster (VRT) per month for a region whose maps come in pieces, in the layout the rest of the
pipeline reads: <out>/et_30m/{YYYY}/<PREFIX>_ET30m_{YYYYMM}.vrt.

Two kinds of pieces:

  same grid   China's maps come one province at a time, every province on one Albers grid (the same
              projection, 30 m pixels on the same lattice). A month is then a plain mosaic of its files:
              gdalbuildvrt, where a province's nodata lets its neighbour show through.

  UTM tiles   The Amazon basin's maps come one HLS tile at a time, each on the grid of its own UTM zone
              (six zones, 17 to 22). The tiles of one zone are put together first (gdalbuildvrt; HLS tiles
              of a zone overlap by about 5 km and hold the same maps there), and each zone is then taken onto
              one equal-area grid of 30 m pixels (--dst-proj) by nearest neighbour, as a warped VRT: no
              pixel value is changed, only which 30 m cell it is counted in. On an equal-area grid a pixel
              stands for the same ground everywhere, so the statistics that build_tiles.py and build_clim.py
              take from the native grid stay fair (a Web-Mercator grid would count the south of the basin
              less than the north). The month's VRT stacks the six zones.

Nothing is written but small XML files; GDAL reads the pieces when the VRT is read. Band 1 (ET) only with
--band1 (what the tiles and the climatology need; the warp then does half the work); otherwise every band.

  make_mosaic_vrt.py --pieces '/archive/China/et_30m/CN-*/{YYYY}/CN-*_ET30m_{YYYYMM}.tif' \
      --out /work/src/cn --prefix CN
  make_mosaic_vrt.py --pieces '/archive/AmazonBasin/et_30m/T*/{YYYY}/T*_ET30m_{YYYYMM}.tif' \
      --out /work/src/amazon --prefix AM --utm-zones --band1 \
      --dst-proj '+proj=aea +lat_0=-12 +lon_0=-54 +lat_1=-2 +lat_2=-22 +x_0=5000000 +y_0=10000000 +ellps=GRS80 +units=m +no_defs'

It also writes <out>/SHA256SUMS with the VRTs' own checksums under the paths the catalog lists,
<out>/pieces.json: for every month the pieces it is made of and their bytes (the catalog reports a month's
size as the sum of its pieces), and <out>/pieces/YYYYMM.json, the list of a month's pieces that
build_tiles.py --pieces reads (with --own mgrs each marked so, for HLS tiles that overlap their neighbours).
The tiles and the climatology are made from the pieces themselves, not through the VRTs: a VRT with no-data
puts its sources together pixel by pixel over the whole of its box, which for China's 27 Gpx box took over an
hour a month to read once. The VRTs are for people: one file to open for a month, read a window at a time.

Needs: python3 with the GDAL bindings.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import time
from collections import defaultdict

from osgeo import gdal, osr

NODATA = 65535


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def months_of(pattern):
    """{YYYYMM: [files]} for a pattern with {YYYY} and {YYYYMM} in it."""
    g = pattern.replace("{YYYY}", "*").replace("{YYYYMM}", "*")
    rx = re.compile(re.escape(pattern).replace(r"\{YYYY\}", r"(\d{4})").replace(r"\{YYYYMM\}", r"(\d{6})")
                    .replace(r"\*", r"[^/]*"))
    out = defaultdict(list)
    for p in glob.glob(g):
        m = rx.fullmatch(p)
        if m:
            out[m.groups()[-1]].append(p)
    return {k: sorted(v) for k, v in sorted(out.items())}


def utm_zone(path):
    """The UTM zone of an HLS tile from its file name (T20MQS → 20)."""
    m = re.search(r"/T(\d{2})[A-Z]{3}[/_]", path)
    if not m:
        raise SystemExit(f"cannot tell the UTM zone of {path}")
    return int(m.group(1))


def common_grid(files_by_zone, dst_srs, res):
    """The box of every piece on the destination grid, snapped outward to whole pixels."""
    xs, ys = [], []
    for zone, files in files_by_zone.items():
        ds = gdal.Open(files[0])
        s = osr.SpatialReference(wkt=ds.GetProjection())
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        ct = osr.CoordinateTransformation(s, dst_srs)
        ds = None
        for f in files:
            d = gdal.Open(f)
            gt = d.GetGeoTransform()
            w, h = d.RasterXSize, d.RasterYSize
            d = None
            for i in range(0, 11):                                   # edges, not only corners: the box bends
                for (px, py) in ((i / 10 * w, 0), (i / 10 * w, h), (0, i / 10 * h), (w, i / 10 * h)):
                    x, y = gt[0] + px * gt[1], gt[3] + py * gt[5]
                    X, Y, _ = ct.TransformPoint(x, y)
                    xs.append(X)
                    ys.append(Y)
    import math
    x0, x1 = math.floor(min(xs) / res) * res, math.ceil(max(xs) / res) * res
    y0, y1 = math.floor(min(ys) / res) * res, math.ceil(max(ys) / res) * res
    return x0, y0, x1, y1


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pieces", required=True, help="pattern of the pieces with {YYYY} and {YYYYMM}; * for the rest")
    ap.add_argument("--out", required=True, help="dataset folder to write: et_30m/{YYYY}/<PREFIX>_ET30m_{YYYYMM}.vrt")
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--utm-zones", action="store_true", help="pieces are HLS tiles on the grids of their UTM zones")
    ap.add_argument("--dst-proj", default="", help="PROJ string of the equal-area grid the UTM zones are put on")
    ap.add_argument("--res", type=float, default=30.0)
    ap.add_argument("--band1", action="store_true", help="band 1 (ET) only")
    ap.add_argument("--months", default="", help="only these months (YYYYMM,YYYYMM,…)")
    ap.add_argument("--skip-done", action="store_true", help="leave out the months whose VRT is already there")
    ap.add_argument("--own", default="", help="'mgrs' to mark the pieces of the lists as HLS tiles (see build_tiles.py)")
    a = ap.parse_args()
    gdal.UseExceptions()

    by_month = months_of(a.pieces)
    if a.months:
        keep = set(a.months.split(","))
        by_month = {k: v for k, v in by_month.items() if k in keep}
    if a.skip_done:
        by_month = {k: v for k, v in by_month.items()
                    if not os.path.exists(os.path.join(a.out, f"et_30m/{k[:4]}/{a.prefix}_ET30m_{k}.vrt"))}
    log(f"{len(by_month)} months, {sum(map(len, by_month.values()))} pieces")
    os.makedirs(a.out, exist_ok=True)
    bands = [1] if a.band1 else None

    grid = None
    if a.utm_zones:
        if not a.dst_proj:
            raise SystemExit("--utm-zones needs --dst-proj")
        dst = osr.SpatialReference()
        dst.ImportFromProj4(a.dst_proj)
        dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        # one grid for every month: the box of all the pieces of all months
        zones_all, seen = defaultdict(set), set()
        for files in by_month.values():
            for f in files:
                tile = os.path.basename(f).split("_")[0]
                if tile not in seen:                                 # one file per tile is enough for the box
                    seen.add(tile)
                    zones_all[utm_zone(f)].add(f)
        grid_file = os.path.join(a.out, "grid.json")
        if os.path.exists(grid_file):
            grid = json.load(open(grid_file))["box"]
        else:
            grid = common_grid({z: sorted(v) for z, v in zones_all.items()}, dst, a.res)
            json.dump({"proj4": a.dst_proj, "res": a.res, "box": grid,
                       "width": round((grid[2] - grid[0]) / a.res), "height": round((grid[3] - grid[1]) / a.res)},
                      open(grid_file, "w"), indent=1)
        log(f"grid {grid}  {(grid[2] - grid[0]) / a.res:.0f} x {(grid[3] - grid[1]) / a.res:.0f} px")

    pieces, sums = {}, []
    for ym, files in by_month.items():
        y = ym[:4]
        rel = f"et_30m/{y}/{a.prefix}_ET30m_{ym}.vrt"
        path = os.path.join(a.out, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not a.utm_zones:
            gdal.BuildVRT(path, files, srcNodata=NODATA, VRTNodata=NODATA, bandList=bands)
        else:
            zdir = os.path.join(a.out, "zones", y)
            os.makedirs(zdir, exist_ok=True)
            warped = []
            by_zone = defaultdict(list)
            for f in files:
                by_zone[utm_zone(f)].append(f)
            for z, fz in sorted(by_zone.items()):
                zv = os.path.join(zdir, f"{a.prefix}_{ym}_utm{z}.vrt")
                gdal.BuildVRT(zv, sorted(fz), srcNodata=NODATA, VRTNodata=NODATA, bandList=bands)
                wv = os.path.join(zdir, f"{a.prefix}_{ym}_utm{z}_aea.vrt")
                gdal.Warp(wv, zv, format="VRT", dstSRS=a.dst_proj, outputBounds=grid, xRes=a.res, yRes=a.res,
                          resampleAlg="near", srcNodata=NODATA, dstNodata=NODATA)
                warped.append(wv)
            gdal.BuildVRT(path, warped, srcNodata=NODATA, VRTNodata=NODATA)
        pieces[ym] = {"n": len(files), "bytes": sum(os.path.getsize(f) for f in files)}
        os.makedirs(os.path.join(a.out, "pieces"), exist_ok=True)
        lst = os.path.join(a.out, "pieces", f"{ym}.json")
        with open(lst + ".part", "w") as fh:                        # whole or not at all: a tile job may be reading it
            json.dump([{"path": f, "own": a.own or None} for f in files], fh, indent=0)
        os.replace(lst + ".part", lst)
        sums.append(f"{sha256(path)}  {rel}")
        log(f"{ym}: {len(files)} pieces -> {rel}")
    # a run for some months adds to what earlier runs wrote
    sp, pj = os.path.join(a.out, "SHA256SUMS"), os.path.join(a.out, "pieces.json")
    have = {}
    if os.path.exists(sp):
        for line in open(sp):
            h, _, rel = line.strip().partition("  ")
            if rel:
                have[rel] = h
    for line in sums:
        h, _, rel = line.partition("  ")
        have[rel] = h
    with open(sp, "w") as fh:
        fh.write("".join(f"{h}  {rel}\n" for rel, h in sorted(have.items())))
    old = json.load(open(pj)) if os.path.exists(pj) else {}
    old.update(pieces)
    json.dump(dict(sorted(old.items())), open(pj, "w"), indent=0)


if __name__ == "__main__":
    main()
