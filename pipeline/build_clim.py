#!/usr/bin/env python3
"""Monthly climatology and annual total from the monthly ET maps (native grid, no resampling).

  clim_MM.tif      mean of the valid values of calendar month MM over --years   (raw units, x10 mm/month)
  clim_MM_n.tif    how many years contributed to each pixel
  clim_annual.tif  sum of the 12 monthly means, only where all 12 exist         (raw units, x10 mm/year)

Same definition as the dataset README ("annual ET = sum of the 2016-2024 monthly climatology").
One worker per calendar month; each holds ~9 GB for the Korean Peninsula. With --rows N each works
through the grid N rows at a time (same numbers, a few GB whatever the grid; Japan's 71,862 x 76,672
grid wants some 60 GB a worker without it).
"""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool

import numpy as np
from osgeo import gdal

NODATA = 65535
OVR_LEVEL = -1                   # --ovr-level: read the monthly maps' overview of this level (set before the workers fork)
GTIFF_OPTS = ["TILED=YES", "BLOCKXSIZE=512", "BLOCKYSIZE=512", "COMPRESS=ZSTD", "PREDICTOR=2", "BIGTIFF=IF_SAFER"]


def open_map(path):
    """A monthly map, at full resolution or, with --ovr-level, at one of its overviews (AVERAGE in the student's COGs)."""
    ds = gdal.Open(path)
    if OVR_LEVEL < 0 or OVR_LEVEL >= ds.GetRasterBand(1).GetOverviewCount():
        return ds                # a small map without that overview (Macao's) is read whole
    ds = None
    return gdal.OpenEx(path, gdal.OF_RASTER, open_options=[f"OVERVIEW_LEVEL={OVR_LEVEL}"])


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def write_tif(path, arr, ref, nodata, gdal_type, tags):
    drv = gdal.GetDriverByName("GTiff")
    tmp = path + ".part.tif"
    ds = drv.Create(tmp, arr.shape[1], arr.shape[0], 1, gdal_type, GTIFF_OPTS)
    ds.SetGeoTransform(ref["gt"])
    ds.SetProjection(ref["prj"])
    b = ds.GetRasterBand(1)
    if nodata is not None:
        b.SetNoDataValue(nodata)
    b.WriteArray(arr)
    ds.SetMetadata(tags)
    ds.FlushCache()
    ds = None
    os.replace(tmp, path)


def create_tif(path, ref, w, h, nodata, gdal_type):
    """An empty tiled GeoTIFF to be written strip by strip (written to a temporary name; see finish_tif)."""
    ds = gdal.GetDriverByName("GTiff").Create(path + ".part.tif", w, h, 1, gdal_type, GTIFF_OPTS)
    ds.SetGeoTransform(ref["gt"])
    ds.SetProjection(ref["prj"])
    if nodata is not None:
        ds.GetRasterBand(1).SetNoDataValue(nodata)
    return ds


def finish_tif(path, ds, tags):
    ds.SetMetadata(tags)
    ds.FlushCache()
    ds = None
    os.replace(path + ".part.tif", path)


def month_clim_rows(job):
    """month_clim, a strip of rows at a time."""
    src_dir, out_dir, years, m, min_years, prefix, rows = job
    gdal.UseExceptions()
    gdal.SetConfigOption("GDAL_CACHEMAX", "2048")
    t0 = time.time()
    paths = [(y, os.path.join(src_dir, str(y), f"{prefix}{y}{m:02d}.tif")) for y in years]
    paths = [(y, p) for y, p in paths if os.path.exists(p)]
    used = [y for y, _ in paths]
    srcs = [open_map(p) for _, p in paths]
    w, h = srcs[0].RasterXSize, srcs[0].RasterYSize
    ref = {"gt": srcs[0].GetGeoTransform(), "prj": srcs[0].GetProjection()}
    o_mean = create_tif(os.path.join(out_dir, f"clim_{m:02d}.tif"), ref, w, h, NODATA, gdal.GDT_UInt16)
    o_n = create_tif(os.path.join(out_dir, f"clim_{m:02d}_n.tif"), ref, w, h, None, gdal.GDT_Byte)
    n, tot = 0, 0
    for r0 in range(0, h, rows):
        hh = min(rows, h - r0)
        s = np.zeros((hh, w), np.uint32)
        c = np.zeros((hh, w), np.uint8)
        for ds in srcs:
            a = ds.GetRasterBand(1).ReadAsArray(0, r0, w, hh)
            v = a != NODATA
            np.add(s, a, out=s, where=v)
            c += v
            del a, v
        ok = c >= min_years
        out = np.full(s.shape, NODATA, np.uint16)
        out[ok] = np.rint(s[ok] / c[ok])
        o_mean.GetRasterBand(1).WriteArray(out, 0, r0)
        o_n.GetRasterBand(1).WriteArray(c, 0, r0)
        n += int(ok.sum())
        tot += int(out[ok].sum(dtype=np.int64))
        del s, c, ok, out
    srcs = None
    tags = {"layer": f"clim_{m:02d}", "years": ",".join(map(str, used)), "min_years": str(min_years),
            "scale_factor": "0.1", "units": "mm month-1",
            "definition": "mean of valid monthly values over the listed years"}
    finish_tif(os.path.join(out_dir, f"clim_{m:02d}.tif"), o_mean, tags)
    finish_tif(os.path.join(out_dir, f"clim_{m:02d}_n.tif"), o_n, tags)
    mean = tot / n * 0.1 if n else float("nan")
    log(f"clim {m:02d}: {len(used)} years, {n / 1e6:.1f} M px, mean {mean:.1f} mm/month, {time.time() - t0:.0f}s")
    return {"month": m, "years": used, "valid_px": n, "mean": mean}


def annual_strip(job):
    """One strip of the annual total: (first row, total, where all twelve months exist)."""
    out_dir, r0, hh = job
    gdal.UseExceptions()
    gdal.SetConfigOption("GDAL_CACHEMAX", "512")
    t = allok = None
    for m in range(1, 13):
        ds = gdal.Open(os.path.join(out_dir, f"clim_{m:02d}.tif"))
        arr = ds.GetRasterBand(1).ReadAsArray(0, r0, ds.RasterXSize, hh)
        ds = None
        if t is None:
            t = np.zeros(arr.shape, np.uint32)
            allok = np.ones(arr.shape, bool)
        v = arr != NODATA
        np.add(t, arr, out=t, where=v)
        allok &= v
        del arr, v
    if allok.any() and int(t[allok].max()) >= NODATA:
        raise SystemExit("annual total overflows uint16")
    out = np.full(t.shape, NODATA, np.uint16)
    out[allok] = t[allok]
    return r0, out


def annual_rows(out_dir, years_label, min_years, rows, procs):
    """The annual total a strip of rows at a time, strips in parallel; the same numbers and summary as the
    whole-grid way (the sample for the percentiles is every 97th valid value in row order, as there)."""
    ref_ds = gdal.Open(os.path.join(out_dir, "clim_01.tif"))
    w, h = ref_ds.RasterXSize, ref_ds.RasterYSize
    ref = {"gt": ref_ds.GetGeoTransform(), "prj": ref_ds.GetProjection()}
    ref_ds = None
    path = os.path.join(out_dir, "clim_annual.tif")
    o = create_tif(path, ref, w, h, NODATA, gdal.GDT_UInt16)
    n, tot, vmax, seen, sample = 0, 0, 0, 0, []
    jobs = [(out_dir, r0, min(rows, h - r0)) for r0 in range(0, h, rows)]
    with Pool(procs) as pool:
        for r0, out in pool.imap(annual_strip, jobs):             # in row order, so the sample is the whole-grid one
            o.GetRasterBand(1).WriteArray(out, 0, r0)
            vals = out[out != NODATA]
            if vals.size:
                n += vals.size
                tot += int(vals.sum(dtype=np.int64))
                vmax = max(vmax, int(vals.max()))
                first = (-seen) % 97                               # global indices 0, 97, 194, ... of the valid values
                sample.append(vals[first::97].astype(np.float64) * 0.1)
                seen += vals.size
            del out, vals
    tags = {"layer": "clim_annual", "years": years_label, "min_years": str(min_years), "scale_factor": "0.1",
            "units": "mm year-1", "definition": "sum of the 12 monthly climatology means; only where all 12 exist"}
    finish_tif(path, o, tags)
    q = np.percentile(np.concatenate(sample), [1, 5, 50, 95, 99, 99.9, 99.99])
    return {"valid_px": n, "mean": tot / n * 0.1, "p01": q[0], "p05": q[1], "p50": q[2], "p95": q[3], "p99": q[4],
            "p99.9": q[5], "p99.99": q[6], "max": vmax * 0.1}


def month_clim(job):
    src_dir, out_dir, years, m, min_years, prefix = job
    gdal.UseExceptions()
    gdal.SetConfigOption("GDAL_CACHEMAX", "2048")
    t0 = time.time()
    s = c = ref = None
    used = []
    for y in years:
        p = os.path.join(src_dir, str(y), f"{prefix}{y}{m:02d}.tif")
        if not os.path.exists(p):
            continue
        ds = open_map(p)
        a = ds.GetRasterBand(1).ReadAsArray()
        if s is None:
            s = np.zeros(a.shape, np.uint32)
            c = np.zeros(a.shape, np.uint8)
            ref = {"gt": ds.GetGeoTransform(), "prj": ds.GetProjection()}
        ds = None
        v = a != NODATA
        np.add(s, a, out=s, where=v)
        c += v
        used.append(y)
        del a, v
    ok = c >= min_years
    out = np.full(s.shape, NODATA, np.uint16)
    out[ok] = np.rint(s[ok] / c[ok])
    tags = {"layer": f"clim_{m:02d}", "years": ",".join(map(str, used)), "min_years": str(min_years),
            "scale_factor": "0.1", "units": "mm month-1",
            "definition": "mean of valid monthly values over the listed years"}
    write_tif(os.path.join(out_dir, f"clim_{m:02d}.tif"), out, ref, NODATA, gdal.GDT_UInt16, tags)
    write_tif(os.path.join(out_dir, f"clim_{m:02d}_n.tif"), c, ref, None, gdal.GDT_Byte, tags)
    n = int(ok.sum())
    mean = float(out[ok].mean()) * 0.1 if n else float("nan")
    log(f"clim {m:02d}: {len(used)} years, {n / 1e6:.1f} M px, mean {mean:.1f} mm/month, {time.time() - t0:.0f}s")
    return {"month": m, "years": used, "valid_px": n, "mean": mean}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--years", default="2016-2024")
    ap.add_argument("--min-years", type=int, default=1)
    ap.add_argument("--prefix", default="KP_ET30m_")
    ap.add_argument("--procs", type=int, default=12)
    ap.add_argument("--rows", type=int, default=0, help="work through the grid this many rows at a time (0: all at once)")
    ap.add_argument("--ovr-level", type=int, default=-1, help="read this overview of the monthly maps (0 = half resolution)")
    a = ap.parse_args()
    global OVR_LEVEL
    OVR_LEVEL = a.ovr_level
    y0, y1 = map(int, a.years.split("-"))
    years = list(range(y0, y1 + 1))
    os.makedirs(a.out_dir, exist_ok=True)
    gdal.UseExceptions()

    jobs = [(a.src_dir, a.out_dir, years, m, a.min_years, a.prefix) + ((a.rows,) if a.rows else ()) for m in range(1, 13)]
    with Pool(a.procs) as pool:
        res = pool.map(month_clim_rows if a.rows else month_clim, jobs)

    log("annual total ...")
    if a.rows:
        summary = {"months": res, "annual": annual_rows(a.out_dir, a.years, a.min_years, a.rows, a.procs)}
        with open(os.path.join(a.out_dir, "clim_summary.json"), "w") as fh:
            json.dump(summary, fh, indent=1)
        log("annual: %(valid_px)d px, mean %(mean).1f, p5 %(p05).0f, p50 %(p50).0f, p95 %(p95).0f, "
            "p99.9 %(p99.9).0f, max %(max).0f mm/year" % summary["annual"])
        return
    tot = allok = ref = None
    for m in range(1, 13):
        ds = gdal.Open(os.path.join(a.out_dir, f"clim_{m:02d}.tif"))
        arr = ds.GetRasterBand(1).ReadAsArray()
        if tot is None:
            tot = np.zeros(arr.shape, np.uint32)
            allok = np.ones(arr.shape, bool)
            ref = {"gt": ds.GetGeoTransform(), "prj": ds.GetProjection()}
        ds = None
        v = arr != NODATA
        np.add(tot, arr, out=tot, where=v)
        allok &= v
    if int(tot[allok].max()) >= NODATA:
        sys.exit("annual total overflows uint16")
    out = np.full(tot.shape, NODATA, np.uint16)
    out[allok] = tot[allok]
    tags = {"layer": "clim_annual", "years": a.years, "min_years": str(a.min_years), "scale_factor": "0.1",
            "units": "mm year-1", "definition": "sum of the 12 monthly climatology means; only where all 12 exist"}
    write_tif(os.path.join(a.out_dir, "clim_annual.tif"), out, ref, NODATA, gdal.GDT_UInt16, tags)
    v = out[allok].astype(np.float64) * 0.1
    q = np.percentile(v[::97], [1, 5, 50, 95, 99, 99.9, 99.99])
    summary = {"months": res, "annual": {"valid_px": int(allok.sum()), "mean": float(v.mean()),
               "p01": q[0], "p05": q[1], "p50": q[2], "p95": q[3], "p99": q[4], "p99.9": q[5],
               "p99.99": q[6], "max": float(v.max())}}
    with open(os.path.join(a.out_dir, "clim_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    log("annual: %(valid_px)d px, mean %(mean).1f, p5 %(p05).0f, p50 %(p50).0f, p95 %(p95).0f, "
        "p99.9 %(p99.9).0f, max %(max).0f mm/year" % summary["annual"])


if __name__ == "__main__":
    main()
