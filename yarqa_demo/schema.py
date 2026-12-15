"""Stage 2: schema, identifier, coordinate, time, unit and QC checks.

Declared admission policy (same as the pre-read teaching replay):
  delayed mode (DATA_MODE == 'D'); profile POSITION_QC and JULD_QC == '1';
  adjusted PRES/TEMP/PSAL QC == '1'; finite values; finite non-negative errors;
  exact source units. Rejected levels are retained with reasons, never dropped silently.
"""
import math
from collections import Counter
from pathlib import Path

import numpy as np
from netCDF4 import Dataset, num2date

VARIABLES = ("PRES", "TEMP", "PSAL")
EXPECTED_UNITS = {"PRES": "decibar", "TEMP": "degree_Celsius", "PSAL": "psu"}
REQUIRED_VARS = ["PLATFORM_NUMBER", "CYCLE_NUMBER", "DATA_MODE", "JULD", "JULD_QC", "LATITUDE",
                 "LONGITUDE", "POSITION_QC", "DATE_UPDATE"] + [
    f"{v}{s}" for v in VARIABLES for s in ("_ADJUSTED", "_ADJUSTED_QC", "_ADJUSTED_ERROR")]
POLICY = ("delayed_mode; profile JULD_QC=1 and POSITION_QC=1; adjusted PRES/TEMP/PSAL QC=1; "
          "finite values; finite non-negative errors; exact source units")


class SchemaError(Exception):
    pass


def _scalar(v):
    if np.ma.is_masked(v):
        raise ValueError("masked")
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, (bytes, np.bytes_)):
        return v.decode("ascii").strip()
    x = float(v)
    if not math.isfinite(x):
        raise ValueError("nonfinite")
    return x


def _text(arr) -> str:
    return b"".join(x if isinstance(x, bytes) else bytes(x) for x in np.ma.filled(arr, b" ")).decode("ascii").strip()


def check_file(path: Path, source_url: str, sha256: str, profile_index: int = 0) -> dict:
    with Dataset(path) as ds:
        missing = [v for v in REQUIRED_VARS if v not in ds.variables]
        if missing:
            raise SchemaError(f"{path.name}: missing variables {missing}")
        n_prof = ds.dimensions["N_PROF"].size
        if n_prof < 1:
            raise SchemaError(f"{path.name}: no profiles")
        wmo = _text(ds["PLATFORM_NUMBER"][profile_index])
        cycle = int(ds["CYCLE_NUMBER"][profile_index])
        mode = _scalar(ds["DATA_MODE"][profile_index])
        pos_qc = _scalar(ds["POSITION_QC"][profile_index])
        time_qc = _scalar(ds["JULD_QC"][profile_index])
        lat = _scalar(ds["LATITUDE"][profile_index])
        lon = _scalar(ds["LONGITUDE"][profile_index])
        juld = _scalar(ds["JULD"][profile_index])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise SchemaError(f"{path.name}: coordinates out of range")
        time_utc = num2date(juld, ds["JULD"].units).strftime("%Y-%m-%dT%H:%M:%SZ")
        date_update = _text(ds["DATE_UPDATE"][:])
        unit_report = {}
        for v in VARIABLES:
            unit_report[v] = {"value_units": ds[v + "_ADJUSTED"].units,
                              "error_units": ds[v + "_ADJUSTED_ERROR"].units,
                              "expected": EXPECTED_UNITS[v]}
        n_levels = ds.dimensions["N_LEVELS"].size
        admitted, rejected = [], []
        reasons_count = Counter()
        for i in range(n_levels):
            reasons, meas = [], {}
            if mode != "D":
                reasons.append("not_delayed_mode")
            if pos_qc != "1" or time_qc != "1":
                reasons.append("profile_time_or_position_qc")
            for v in VARIABLES:
                if unit_report[v]["value_units"] != EXPECTED_UNITS[v] or unit_report[v]["error_units"] != EXPECTED_UNITS[v]:
                    reasons.append(f"{v}_units_mismatch")
                try:
                    qc = _scalar(ds[v + "_ADJUSTED_QC"][profile_index, i])
                except (ValueError, TypeError):
                    qc = "missing"
                if qc != "1":
                    reasons.append(f"{v}_qc_{qc}")
                try:
                    val = _scalar(ds[v + "_ADJUSTED"][profile_index, i])
                    err = _scalar(ds[v + "_ADJUSTED_ERROR"][profile_index, i])
                    if err < 0:
                        reasons.append(f"{v}_negative_error")
                    meas[v] = {"value": round(val, 6), "error": round(err, 6), "units": EXPECTED_UNITS[v], "qc": qc}
                except (ValueError, TypeError):
                    reasons.append(f"{v}_missing_or_nonfinite")
            if reasons:
                rejected.append({"level_index": i, "reasons": sorted(set(reasons))})
                reasons_count.update(set(reasons))
            else:
                admitted.append({"level_index": i, "measurements": meas})
    profile = {
        "file": path.name, "source_url": source_url, "source_sha256": sha256,
        "source_revision_date_update": date_update, "float_wmo": wmo, "cycle": cycle,
        "profile_index": profile_index, "profile_count": n_prof, "data_mode": mode,
        "position_qc": pos_qc, "time_qc": time_qc, "latitude": round(lat, 6), "longitude": round(lon, 6),
        "time_utc": time_utc, "units": unit_report, "levels": n_levels,
        "admitted": len(admitted), "rejected": len(rejected),
        "rejection_reason_counts": dict(sorted(reasons_count.items())),
        "status": "ANSWERABLE" if admitted else "ABSTAIN",
    }
    return {"profile": profile, "admitted_levels": admitted, "rejected_levels": rejected}


def check_all(manifest: dict, data_dir: Path) -> dict:
    out = []
    for f in manifest["files"]:
        out.append(check_file(data_dir / f["name"], f["source_url"], f["sha256"]))
    return {"policy": POLICY, "files": out,
            "totals": {"levels": sum(r["profile"]["levels"] for r in out),
                       "admitted": sum(r["profile"]["admitted"] for r in out),
                       "rejected": sum(r["profile"]["rejected"] for r in out)}}
