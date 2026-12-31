# SPDX-License-Identifier: Apache-2.0
"""A made-up garage that is as heavy as a real one, to find frames that come late before a build with game data does.

    python scripts/demo_heavy.py --package <made-up v19 package> --out <new v19 package>

The cars of demo_car.py have fewer triangles than the ones that kits.py makes, and the made-up tables have fewer colours than there is
room for. In the copy every part of a car has as many points as kits.py allows, and every table of colours is full. The cars look the
same. hub.py makes a menu package of it, and check_hub.py checks that one like any other.
"""
import argparse
import heapq
import json
from pathlib import Path
import shutil

import numpy as np

import bodywork
import car_art as art
from convert import require
import demo
import demo_car
import kits
import looks
import mesh
import shapes

# As in kits.py, but a few more, because the corners of these parts have fewer seams than real ones. It has no budget for rims.
POINTS = {**{kind: points*9//8 for kind, (points, faces) in kits.BUDGET.items()}, "rims": 270}


def finer(surface, points):
    """Split the longest edges until a surface has so many points. The panes stay as they are, because stickers lie on them.
    Returns it, and which of its old faces each new one belongs to."""
    xyz, faces, uv, normals = list(surface.xyz), surface.faces.tolist(), list(surface.uv), list(surface.normals)
    of, edges = list(range(len(faces))), {}

    def edge(a, b):
        return -float(np.linalg.norm(xyz[a]-xyz[b])), *sorted((a, b))

    def sides(i):
        a, b, c = faces[i]
        return frozenset((a, b)), frozenset((b, c)), frozenset((c, a))

    for i in range(len(faces)):
        for side in sides(i):
            edges.setdefault(side, set()).add(i)
    rest = [edge(*side) for side in edges]
    heapq.heapify(rest)
    while rest and len(xyz) < points:
        _, a, b = heapq.heappop(rest)
        owners = sorted(edges.get(frozenset((a, b)), ()))
        if not owners or any(surface.mat[of[i]] == art.GLASS for i in owners):
            continue
        middle = len(xyz)
        xyz.append((xyz[a]+xyz[b])/2)
        for i in owners:
            first, second = faces[i].index(a), faces[i].index(b)
            normal = normals[i][first]+normals[i][second]
            between = (uv[i][first]+uv[i][second])/2, normal/max(np.linalg.norm(normal), 1e-9)
            for side in sides(i):
                edges[side].discard(i)
            for corner in (second, first):  # This face keeps the first corner, and a new one the second.
                corners, places, ways = list(faces[i]), uv[i].copy(), normals[i].copy()
                corners[corner], places[corner], ways[corner] = middle, *between
                if corner == second:
                    kept = corners, places, ways
                else:
                    for rows, row in zip((faces, uv, normals, of), (corners, places, ways, of[i])):
                        rows.append(row)
            faces[i], uv[i], normals[i] = kept
            for face in (i, len(faces)-1):
                for side in sides(face):
                    edges.setdefault(side, set()).add(face)
                    if middle in side:
                        heapq.heappush(rest, edge(*side))
    of = np.array(of)
    return mesh.Surface(np.array(xyz), np.array(faces), surface.mat[of], np.array(uv), np.array(normals)), of


def large(surface, kind, wide):
    """A part of demo_car.blocks() with as many points as one of kits.py has at most. A wide body has the bumpers and the skirts in it."""
    return finer(surface, sum(POINTS[one] for one in (kind, *(shapes.OWN if wide else ()))))


def full(table):
    """A table of colours with as many of each kind as it has room for: the same ones several times."""
    found = {}
    for kind, most in looks.MOST.items():
        rows = table[kind+"s"]
        groups = [[row for row in rows if row["finish"] == i] for i in range(len(looks.FINISHES))] if kind == "paint" else [rows]
        ends = np.cumsum([0, *map(len, groups)])*most//len(rows)
        found[kind+"s"] = [dict(group[i*len(group)//(b-a)]) for group, a, b in zip(groups, ends, ends[1:]) for i in range(b-a)]
    return found


def copy(package, out):
    package, out = Path(package).resolve(strict=True), Path(out).resolve()
    require((package/bodywork.FOLDER/"index.json").is_file(), "the package needs its made-up garage first")
    shutil.copytree(package, out)
    index = out/bodywork.FOLDER/"index.json"
    base = json.loads(index.read_text(encoding="utf-8"))["base_sha256"]
    shutil.rmtree(out/bodywork.FOLDER)
    bodywork.keep(out, base, {car: demo_car.choices(car, large) for car in demo.CARS})
    (out/looks.FILE).write_text(json.dumps(full(demo.looks()))+"\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(dict(package=str(copy(args.package, args.out)))))
