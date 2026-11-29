from .errors import ReviewError

"""Bounded regional Polygon validation and dependency-free GIS writers.

No coverage inference or tower buffers. Inputs must be reviewed EPSG:4326 polygons;
unsupported multipart input is rejected, never filled, simplified or repaired.
"""
import io
import json
import math
import sqlite3
import struct
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from pyproj import CRS
from .specs import POLYGON_HEADERS


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def on(a, b, p):
    return (
        abs(cross(a, b, p)) < 1e-12
        and min(a[0], b[0]) - 1e-12 <= p[0] <= max(a[0], b[0]) + 1e-12
        and min(a[1], b[1]) - 1e-12 <= p[1] <= max(a[1], b[1]) + 1e-12
    )


def intersects(a, b, c, d):
    x, y, z, w = cross(a, b, c), cross(a, b, d), cross(c, d, a), cross(c, d, b)
    return (x * y < 0 and z * w < 0) or any(
        [on(a, b, c), on(a, b, d), on(c, d, a), on(c, d, b)]
    )


def inside_ring(p, ring, boundary=False):
    result = False
    for a, b in zip(ring, ring[1:]):
        if on(a, b, p):
            return boundary
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (
            b[1] - a[1]
        ) + a[0]:
            result = not result
    return result


def inside(p, geom, boundary=False):
    r = geom["coordinates"]
    return inside_ring(p, r[0], boundary) and not any(
        inside_ring(p, h, not boundary) for h in r[1:]
    )


def area(r):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:])) / 2


def validate_geometry(g):
    if (
        not isinstance(g, dict)
        or set(g) != {"type", "coordinates"}
        or g["type"] != "Polygon"
    ):
        raise ReviewError(
            "Reviewed singlepart GeoJSON Polygon required; explode multipart externally"
        )
    rings = g["coordinates"]
    if (
        not isinstance(rings, list)
        or not 1 <= len(rings) <= 8
        or sum(len(r) for r in rings) > 128
    ):
        raise ReviewError("Geometry exceeds bounded regional profile")
    for r in rings:
        if len(r) < 4 or r[0] != r[-1] or len(set(map(tuple, r[:-1]))) != len(r) - 1:
            raise ReviewError("Closed distinct ring vertices required")
        for p in r:
            if (
                not isinstance(p, list)
                or len(p) != 2
                or any(
                    isinstance(v, bool)
                    or not isinstance(v, (int, float))
                    or not math.isfinite(v)
                    for v in p
                )
                or not (-180 <= p[0] <= 180 and -90 <= p[1] <= 90)
            ):
                raise ReviewError("Finite WGS84 longitude/latitude required")
        if abs(area(r)) < 1e-12:
            raise ReviewError("Degenerate ring")
        edges = list(zip(r, r[1:]))
        for i, (a, b) in enumerate(edges):
            for j, (c, d) in enumerate(edges):
                if (
                    j > i + 1
                    and not (i == 0 and j == len(edges) - 1)
                    and intersects(a, b, c, d)
                ):
                    raise ReviewError("Self-intersection/touching ring")
    for i, h in enumerate(rings[1:], 1):
        if not all(inside_ring(p, rings[0]) for p in h[:-1]):
            raise ReviewError("Hole outside exterior")
        for r in rings[:i]:
            if any(
                intersects(a, b, c, d)
                for a, b in zip(h, h[1:])
                for c, d in zip(r, r[1:])
            ):
                raise ReviewError("Intersecting rings")
        if any(inside_ring(h[0], r) or inside_ring(r[0], h) for r in rings[1:i]):
            raise ReviewError("Nested/overlapping holes")
    xs = [p[0] for p in rings[0]]
    ys = [p[1] for p in rings[0]]
    if max(xs) - min(xs) > 10 or max(ys) - min(ys) > 10:
        raise ReviewError(
            "Use bounded regional polygons, not global/antimeridian geometry"
        )
    return g


def overlaps(a, b):
    for ra in a["coordinates"]:
        for rb in b["coordinates"]:
            for p, q in zip(ra, ra[1:]):
                for r, s in zip(rb, rb[1:]):
                    if (
                        cross(p, q, r) * cross(p, q, s) < -1e-20
                        and cross(r, s, p) * cross(r, s, q) < -1e-20
                    ):
                        return True
    for g, other in [(a, b), (b, a)]:
        ring = g["coordinates"][0]
        sign = 1 if area(ring) > 0 else -1
        for p, q in zip(ring, ring[1:]):
            if inside(p, other):
                return True
            dx, dy = q[0] - p[0], q[1] - p[1]
            length = math.hypot(dx, dy)
            for epsilon in (1e-8, 1e-10):
                t = [
                    (p[0] + q[0]) / 2 - sign * dy / length * epsilon,
                    (p[1] + q[1]) / 2 + sign * dx / length * epsilon,
                ]
                if inside(t, g) and inside(t, other):
                    return True
    return False


def wkb(g):
    return (
        b"\x01"
        + struct.pack("<II", 3, len(g["coordinates"]))
        + b"".join(
            struct.pack("<I", len(r)) + b"".join(struct.pack("<dd", *p) for p in r)
            for r in g["coordinates"]
        )
    )


def geopackage(features):
    # Fixed identifiers and bound SQL values only; never execute imported SQL.
    with tempfile.TemporaryDirectory(prefix="noc-bdc-") as tmp:
        p = Path(tmp) / "availability.gpkg"
        with sqlite3.connect(p) as db:
            db.executescript("""PRAGMA application_id=1196444487; PRAGMA user_version=10300;
CREATE TABLE gpkg_spatial_ref_sys(srs_name TEXT NOT NULL,srs_id INTEGER NOT NULL PRIMARY KEY,organization TEXT NOT NULL,organization_coordsys_id INTEGER NOT NULL,definition TEXT NOT NULL,description TEXT);
CREATE TABLE gpkg_contents(table_name TEXT NOT NULL PRIMARY KEY,data_type TEXT NOT NULL,identifier TEXT UNIQUE,description TEXT DEFAULT '',last_change DATETIME NOT NULL,min_x DOUBLE,min_y DOUBLE,max_x DOUBLE,max_y DOUBLE,srs_id INTEGER);
CREATE TABLE gpkg_geometry_columns(table_name TEXT NOT NULL,column_name TEXT NOT NULL,geometry_type_name TEXT NOT NULL,srs_id INTEGER NOT NULL,z TINYINT NOT NULL,m TINYINT NOT NULL,PRIMARY KEY(table_name,column_name));
CREATE TABLE availability(fid INTEGER PRIMARY KEY,geom BLOB NOT NULL,providerid INTEGER,brandname TEXT,technology INTEGER,maxdown INTEGER,maxup INTEGER,lowlatency INTEGER,bizrescode TEXT);""")
            for v in [
                ("Undefined Cartesian", -1, "NONE", -1, "undefined"),
                ("Undefined geographic", 0, "NONE", 0, "undefined"),
                (
                    "WGS84",
                    4326,
                    "EPSG",
                    4326,
                    CRS.from_epsg(4326).to_wkt(version="WKT1_GDAL"),
                ),
            ]:
                db.execute(
                    "INSERT INTO gpkg_spatial_ref_sys VALUES (?,?,?,?,?,NULL)", v
                )
            pts = [p for f in features for p in f["geometry"]["coordinates"][0]]
            bounds = (
                min(p[0] for p in pts),
                min(p[1] for p in pts),
                max(p[0] for p in pts),
                max(p[1] for p in pts),
            )
            db.execute(
                "INSERT INTO gpkg_contents VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    "availability",
                    "features",
                    "availability",
                    "Operator-reviewed BDC preparation",
                    datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                    *bounds,
                    4326,
                ),
            )
            db.execute(
                "INSERT INTO gpkg_geometry_columns VALUES ('availability','geom','POLYGON',4326,0,0)"
            )
            for f in features:
                db.execute(
                    "INSERT INTO availability(geom,providerid,brandname,technology,maxdown,maxup,lowlatency,bizrescode) VALUES (?,?,?,?,?,?,?,?)",
                    (
                        b"GP\x00\x01" + struct.pack("<i", 4326) + wkb(f["geometry"]),
                        *[f["properties"][k] for k in POLYGON_HEADERS],
                    ),
                )
        return p.read_bytes()


def shape_files(features):
    bodies = []
    entries = []
    offset = 50
    allpts = [p for f in features for p in f["geometry"]["coordinates"][0]]
    bbox = (
        min(p[0] for p in allpts),
        min(p[1] for p in allpts),
        max(p[0] for p in allpts),
        max(p[1] for p in allpts),
    )
    for index, f in enumerate(features, 1):
        rings = []
        for n, r in enumerate(f["geometry"]["coordinates"]):
            rings.append(list(reversed(r)) if (area(r) > 0) == (n == 0) else r)
        pts = [p for r in rings for p in r]
        starts = []
        pos = 0
        for r in rings:
            starts.append(pos)
            pos += len(r)
        box = (
            min(p[0] for p in pts),
            min(p[1] for p in pts),
            max(p[0] for p in pts),
            max(p[1] for p in pts),
        )
        body = (
            struct.pack("<i4d2i", 5, *box, len(rings), len(pts))
            + struct.pack("<" + "i" * len(starts), *starts)
            + b"".join(struct.pack("<dd", *p) for p in pts)
        )
        entries.append(struct.pack(">2i", offset, len(body) // 2))
        bodies.append(struct.pack(">2i", index, len(body) // 2) + body)
        offset += 4 + len(body) // 2

    def header(length):
        return struct.pack(">7i", 9994, 0, 0, 0, 0, 0, length) + struct.pack(
            "<2i8d", 1000, 5, *bbox, 0, 0, 0, 0
        )

    fields = [
        ("providerid", "N", 6),
        ("brandname", "C", 254),
        ("technology", "N", 3),
        ("maxdown", "N", 10),
        ("maxup", "N", 10),
        ("lowlatency", "N", 1),
        ("bizrescode", "C", 1),
    ]
    now = datetime.now(timezone.utc)
    hlen = 32 + 32 * len(fields) + 1
    rlen = 1 + sum(x[2] for x in fields)
    dbf = bytearray(
        struct.pack(
            "<BBBBIHH20x",
            3,
            now.year - 1900,
            now.month,
            now.day,
            len(features),
            hlen,
            rlen,
        )
    )
    for name, kind, length in fields:
        dbf.extend(
            name.encode().ljust(11, b"\0")
            + kind.encode()
            + b"\0" * 4
            + bytes([length, 0])
            + b"\0" * 14
        )
    dbf.extend(b"\r")
    for f in features:
        dbf.extend(b" ")
        for name, kind, length in fields:
            value = str(f["properties"][name]).encode("utf8")
            if len(value) > length:
                raise ReviewError("DBF attribute exceeds field width")
            dbf.extend(
                value.rjust(length, b" ") if kind == "N" else value.ljust(length, b" ")
            )
    dbf.extend(b"\x1a")
    return {
        "availability.shp": header(offset) + b"".join(bodies),
        "availability.shx": header(50 + 4 * len(features)) + b"".join(entries),
        "availability.dbf": bytes(dbf),
        "availability.prj": CRS.from_epsg(4326).to_wkt(version="WKT1_ESRI").encode(),
        "availability.cpg": b"UTF-8",
    }


def gis_files(features):
    if not features or len(features) > 100:
        raise ReviewError("Require1–100 bounded reviewed polygons per package")
    return {
        "availability.geojson": json.dumps(
            {"type": "FeatureCollection", "features": features}, allow_nan=False
        ).encode(),
        "availability.gpkg": geopackage(features),
        **shape_files(features),
    }
