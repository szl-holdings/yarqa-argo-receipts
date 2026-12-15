"""Stage 3: build the retrieval corpus from admitted levels only, each carrying full provenance."""
import re

VAR_WORDS = {"temperature": "TEMP", "pressure": "PRES", "salinity": "PSAL"}


def build_corpus(schema_out: dict, manifest: dict) -> list:
    docs = []
    for r in schema_out["files"]:
        p = r["profile"]
        for lvl in r["admitted_levels"]:
            i = lvl["level_index"]
            docs.append({
                "id": f"{p['float_wmo']}:{p['cycle']}:{i}",
                "tokens": [f"cycle_{p['cycle']}", f"level_{i}", "pressure", "temperature", "salinity"],
                "provenance": {
                    "float_wmo": p["float_wmo"], "cycle": p["cycle"], "profile_index": p["profile_index"],
                    "level_index": i, "time_utc": p["time_utc"], "latitude": p["latitude"],
                    "longitude": p["longitude"], "data_mode": p["data_mode"],
                    "measurements": lvl["measurements"], "file": p["file"], "source_url": p["source_url"],
                    "source_sha256": p["source_sha256"],
                    "source_revision_date_update": p["source_revision_date_update"],
                    "dataset_doi": manifest["dataset"]["doi"],
                    "transformations": ["read *_ADJUSTED variables as stored (no unit conversion)",
                                        "rounded to 6 decimals for canonical JSON"],
                },
            })
    docs.sort(key=lambda d: (d["provenance"]["cycle"], d["provenance"]["level_index"]))
    if len({d["id"] for d in docs}) != len(docs):
        raise ValueError("duplicate document identifiers")
    return docs


def parse_query(text: str) -> dict:
    """Turn a short typed query into tokens plus any explicit identity request."""
    t = text.lower()
    c = re.search(r"cycle\s*[_:#]?\s*(\d+)", t)
    lv = re.search(r"level\s*[_:#]?\s*(\d+)", t)
    var = next((w for w in VAR_WORDS if w in t), None)
    tokens = []
    if c:
        tokens.append(f"cycle_{int(c.group(1))}")
    if lv:
        tokens.append(f"level_{int(lv.group(1))}")
    if var:
        tokens.append(var)
    return {"text": text, "tokens": tokens,
            "cycle": int(c.group(1)) if c else None, "level": int(lv.group(1)) if lv else None,
            "variable": var}
