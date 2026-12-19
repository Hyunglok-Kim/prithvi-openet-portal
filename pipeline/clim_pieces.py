#!/usr/bin/env python3
"""Climatology of a region whose maps come in pieces: build_clim.py once per piece, then one list per layer.

    clim_pieces.py --pieces-root /archive/China/et_30m --out-dir work/cn/clim --years 2016-2024
    clim_pieces.py --pieces-root /archive/AmazonBasin/et_30m --out-dir work/amazon/clim --years 2022-2024 --own mgrs

--pieces-root holds one folder per piece (CN-BJ/, T20MQS/, ...), each laid out as build_clim.py reads a region
({YYYY}/<piece>_ET30m_{YYYYMM}.tif). Every piece gets its twelve monthly means and its annual total on its own
grid, in <out-dir>/pieces/<piece>/ (build_clim.py --rows, so memory stays small whatever the piece), and
<out-dir>/clim_MM.pieces.json and clim_annual.pieces.json list them for build_tiles.py --pieces, with the
pieces' "own" rule (--own mgrs for HLS tiles: see build_tiles.py). A piece's annual total needs all twelve of
its months, as a region's does; the pieces never mix pixels, so the layers are those of the mosaic.

With --ovr-level L the pieces' climatology is made from an overview of their maps (L = 1: 120 m, a sixteenth of
the reading), and with --keep the areas of that GeoJSON file (the sample areas of the public copy) get theirs at
full resolution as well: every piece that reaches an area is cut to the area's box (plus about 1 km), as VRTs in
<out-dir>/crops/<piece>__<area>/, and build_clim.py runs on the cuts. Their layers are listed in clim_MM.fine.json
and clim_annual.fine.json, for build_tiles.py --fine-pieces.

Pieces already done (their clim_annual.tif exists) are skipped, so a run can be resumed.
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pieces-root", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--years", default="2016-2024")
    ap.add_argument("--own", default="", help="'mgrs' when the pieces are HLS tiles that overlap their neighbours")
    ap.add_argument("--par", type=int, default=4, help="pieces at a time")
    ap.add_argument("--procs", type=int, default=12, help="workers per piece (one per calendar month at most)")
    ap.add_argument("--rows", type=int, default=4096)
    ap.add_argument("--ovr-level", type=int, default=-1, help="make the pieces' climatology from this overview of their maps")
    ap.add_argument("--keep", default="", help="GeoJSON of areas that get their climatology at full resolution as well")
    a = ap.parse_args()

    names = sorted(d for d in os.listdir(a.pieces_root) if os.path.isdir(os.path.join(a.pieces_root, d)))
    os.makedirs(os.path.join(a.out_dir, "pieces"), exist_ok=True)
    log(f"{len(names)} pieces, {a.par} at a time, {a.procs} workers each, years {a.years}")

    crops = make_crops(a, names) if a.keep else []
    log(f"{len(crops)} cuts around the sample areas")

    def one(job):
        name, src_dir, prefix, out, ovr = job
        if os.path.exists(os.path.join(out, "clim_annual.tif")):
            return name, "skip"
        os.makedirs(out, exist_ok=True)
        cmd = [sys.executable, os.path.join(HERE, "build_clim.py"), "--src-dir", src_dir,
               "--out-dir", out, "--years", a.years, "--prefix", prefix, "--procs", str(a.procs),
               "--rows", str(a.rows), "--ovr-level", str(ovr)]
        with open(os.path.join(out, "build_clim.log"), "w") as fh:
            r = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT)
        return name, "ok" if r.returncode == 0 else f"FAIL {r.returncode}"

    jobs = [(c, os.path.join(a.out_dir, "crops", c), f"{c}_ET30m_", os.path.join(a.out_dir, "crop_clims", c), -1) for c in crops]
    jobs += [(n, os.path.join(a.pieces_root, n), f"{n}_ET30m_", os.path.join(a.out_dir, "pieces", n), a.ovr_level) for n in names]
    done, failed = 0, []
    with ThreadPoolExecutor(a.par) as ex:
        for name, st in ex.map(one, jobs):
            done += 1
            if st.startswith("FAIL"):
                failed.append(name)
            if st.startswith("FAIL") or done % 25 == 0 or done == len(jobs):
                log(f"  {done}/{len(jobs)} {name}: {st}")
    if failed:                       # no lists from a part of the pieces: the layers would lack those places
        sys.exit(f"{len(failed)} pieces failed ({', '.join(failed[:8])}); run again to finish them")

    for layer in [f"clim_{m:02d}" for m in range(1, 13)] + ["clim_annual"]:
        lst = [{"path": p, "own": a.own or None}
               for p in sorted(glob.glob(os.path.join(a.out_dir, "pieces", "*", f"{layer}.tif")))]
        with open(os.path.join(a.out_dir, f"{layer}.pieces.json"), "w") as fh:
            json.dump(lst, fh, indent=0)
        fine = [{"path": p, "own": None} for p in sorted(glob.glob(os.path.join(a.out_dir, "crop_clims", "*", f"{layer}.tif")))]
        if a.keep:
            with open(os.path.join(a.out_dir, f"{layer}.fine.json"), "w") as fh:
                json.dump(fine, fh, indent=0)
        log(f"{layer}: {len(lst)} pieces{f', {len(fine)} cuts' if a.keep else ''}")


def make_crops(a, names):
    """VRT cuts of every piece that reaches a sample area, one folder per (piece, area), laid out as build_clim.py
    reads a region: <out-dir>/crops/<piece>__<area>/{YYYY}/<piece>__<area>_ET30m_{YYYYMM}.tif (VRTs, whatever the
    name ends in: GDAL knows them by what is in them)."""
    from osgeo import gdal, osr
    gdal.UseExceptions()
    areas = json.load(open(a.keep))["features"]
    y0, y1 = map(int, a.years.split("-"))
    wgs = osr.SpatialReference()
    wgs.ImportFromEPSG(4326)
    wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    out = []
    for name in names:
        files = sorted(glob.glob(os.path.join(a.pieces_root, name, "*", f"{name}_ET30m_*.tif")))
        if not files:
            continue
        ds = gdal.Open(files[0])
        gt, w, h = ds.GetGeoTransform(), ds.RasterXSize, ds.RasterYSize
        s = osr.SpatialReference(wkt=ds.GetProjection())
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        ds = None
        ct = osr.CoordinateTransformation(wgs, s)
        for f in areas:
            ring = f["geometry"]["coordinates"][0]
            pts = [ct.TransformPoint(lo, la)[:2] for lo, la in ring]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            c0 = int((min(xs) - 1000 - gt[0]) // gt[1]); c1 = int((max(xs) + 1000 - gt[0]) // gt[1]) + 1
            r0 = int((max(ys) + 1000 - gt[3]) // gt[5]); r1 = int((min(ys) - 1000 - gt[3]) // gt[5]) + 1
            c0, r0, c1, r1 = max(0, c0), max(0, r0), min(w, c1), min(h, r1)
            if c1 <= c0 or r1 <= r0:
                continue
            cut = f"{name}__{f['properties']['id']}"
            for p in files:
                ym = p[-10:-4]
                if not (y0 <= int(ym[:4]) <= y1):
                    continue
                d = os.path.join(a.out_dir, "crops", cut, ym[:4])
                os.makedirs(d, exist_ok=True)
                gdal.Translate(os.path.join(d, f"{cut}_ET30m_{ym}.tif"), p, format="VRT", srcWin=[c0, r0, c1 - c0, r1 - r0], bandList=[1])
            out.append(cut)
    return out


if __name__ == "__main__":
    main()
