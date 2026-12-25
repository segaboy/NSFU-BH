# SPDX-License-Identifier: Apache-2.0
"""Compile isolated chase views from the player's indexed LOD A stock solids.

The guest selects and places these transparent assets at run time. Format reference
is Michael Malura's re-nfsu, Apache-2.0, via convert.py and textures.py.
"""
from dataclasses import dataclass
import math
from pathlib import Path
import struct

import numpy as np
from PIL import Image

if __package__:
    from .convert import CARS, MAX_BYTES, aligned, chunks, require, solid_key, unpack
    from .textures import TextureIndex
else:
    from convert import CARS, MAX_BYTES, aligned, chunks, require, solid_key, unpack
    from textures import TextureIndex


WIDTH, HEIGHT = 176, 104
ANGLES = tuple(range(-15, 16, 3))
SAMPLES = 3
PARTS = ("BODY ROOF HOOD TRUNK FRONT_BUMPER REAR_BUMPER BRAKELIGHT HEADLIGHT SKIRT "
         "EXHAUST ENGINE SPOILER WHEEL LEFT_SIDE_MIRROR RIGHT_SIDE_MIRROR").split()
VERTEX = np.dtype([("p", "<f4", 3), ("n", "<f4", 3), ("colour", "<u4"), ("uv", "<f4", 2)])
PAINT, GLASS, BADGE, UNDER = 0xd6d6080a, 0x12c9453c, 0x02a05578, 0x52bf4c34
CHROME, MIRROR, TIRE, RIM = 0x54949afd, 0x6bfa56da, 0x78743ca1, 0x22719fa9
LAMP, LENS, PLATE = 0x05bc3a3c, 0xd79597d6, 0x4c95c6f8
CLEAR = 0x33a26cb6
DECAL, BORDER = 0x471a1dca, 0x3ed70c43
WHEEL_BACK = 0x010cb64a
MANUFACTURER = {
    car: brand for brand, models in {
        "NISSAN": "240SX 350Z SENTRA SKYLINE", "TOYOTA": "CELICA SUPRA", "HONDA": "CIVIC S2000",
        "MITSUBISHI": "ECLIPSE LANCER", "FORD": "FOCUS", "VOLKSWAGEN": "GOLF", "SUBARU": "IMPREZA",
        "ACURA": "INTEGRA RSX", "MAZDA": "MIATA RX7", "DODGE": "NEON", "PEUGEOT": "PEUGOT",
        "HYUNDAI": "TIBURON",
    }.items() for car in models.split()
}


def key(name):
    return solid_key(name.encode("ascii"))


def source(data, name):
    root = Path(data).resolve(strict=True)
    path = (root / name).resolve(strict=True)
    require(path.is_relative_to(root) and path.is_file() and 0 < path.stat().st_size <= MAX_BYTES,
            f"invalid source {name}")
    return unpack(path.read_bytes())


@dataclass
class Solid:
    vertices: np.ndarray
    faces: np.ndarray
    markers: dict


def _read_solid(raw, sub):
    def block(tag, align=1):
        require(tag in sub, f"missing car mesh section {tag:#x}")
        a, b = sub[tag]
        a = aligned(a, align)
        require(a < b, f"empty car mesh section {tag:#x}")
        return memoryview(raw)[a:b]

    desc = block(0x134900, 16)
    require(len(desc) >= 56, "short vertex descriptor")
    count = struct.unpack_from("<I", desc, 52)[0]
    positions = block(0x134b01, 128)
    require(0 < count <= 16384 and len(positions) == count * VERTEX.itemsize, "bad car vertex count")
    verts = np.frombuffer(positions, VERTEX)
    # A small texture can repeat hundreds of times over a lamp. Every reader wraps the coordinate.
    for attr, limit in (("p", 4), ("n", 2), ("uv", 4096)):
        require(np.all(np.abs(verts[attr]) <= limit), f"invalid car vertex {attr}")

    def keys(tag):
        table = block(tag)
        require(len(table) % 8 == 0 and len(table) <= 8 * 256, "bad car resource table")
        return [k for k, _ in struct.iter_unpack("<II", table)]

    materials = keys(0x134013)
    textures = keys(0x134012)
    indices = np.frombuffer(block(0x134b03, 16), "<u2")
    require(len(indices) <= 65536, "oversized car index buffer")
    groups = block(0x134b02, 16)
    require(len(groups) % 60 == 0 and len(groups) <= 60 * 256, "bad car material groups")
    parts = []
    cursor = 0
    for row in struct.iter_unpack("<15I", groups):
        start, n, tex, mat = row[13], row[3], row[7], row[8]
        require(tex < len(textures) and (mat == 0xff or mat < len(materials)), "material lookup outside table")
        require(start == cursor and n % 3 == 0 and start + n <= len(indices), "bad face range")
        tri = indices[start:start+n].reshape(-1, 3)
        require(np.all(tri < count), "car index outside vertex buffer")
        # 0xff requests the solid's default material.
        binding = [0 if mat == 0xff else materials[mat], textures[tex]]
        parts.append(np.column_stack((tri, np.tile(binding, (len(tri), 1)))))
        cursor += n
    require(0 < cursor <= 65536 and len(indices) - cursor < 8, "bad car triangle count")

    markers = {}
    if 0x13401a in sub:
        table = block(0x13401a, 16)
        require(len(table) % 80 == 0 and len(table) <= 80 * 256, "bad marker table")
        for off in range(0, len(table), 80):
            anchor = struct.unpack_from("<I", table, off)[0]
            matrix = np.frombuffer(table, "<f4", 16, off+16).reshape(4, 4)
            require(np.all(np.abs(matrix) <= 4), "invalid car attachment")
            markers.setdefault(anchor, []).append(matrix)
    return Solid(verts, np.vstack(parts), markers)


def _headers(raw):
    """The key, the name and the sections of every solid in a geometry file. Long names are cut."""
    for t, p, q in chunks(raw, recursive=True):
        if t != 0x80134010:
            continue
        sub = {tag: (a, b) for tag, a, b in chunks(raw, p, q, recursive=True)}
        require(0x134011 in sub, "missing solid header")
        a, b = sub[0x134011]
        a = aligned(a, 16)
        require(a + 148 < b, "short solid header")
        yield struct.unpack_from("<I", raw, a + 16)[0], raw[a+148:min(b, a+180)].split(b"\0")[0], sub


def _solids(raw, names):
    wanted = {key(name): (part, name.encode("ascii")) for part, name in names.items()}
    result = {}
    for h, stem, sub in _headers(raw):
        if h in wanted:
            part, full = wanted[h]
            require(stem == full[:27] and part not in result, "unexpected car solid")
            result[part] = _read_solid(raw, sub)
    require(names.keys() - result.keys() <= {"SPOILER", "TRUNK"}, "incomplete stock geometry")
    return result


def car_types(raw):
    """The names of all cars in the car types table, with their rows."""
    for tag, a, b in chunks(raw):
        if tag != 0x34600:
            continue
        a = aligned(a, 16)
        require((b-a) % 3216 == 0, "bad car types table")
        for start in range(a, b, 3216):
            yield raw[start:start+32].split(b"\0")[0].decode("ascii"), raw[start:start+3216]


def _car_type(raw, car):
    """The row of a car in the car types table, and its number there."""
    for number, (name, row) in enumerate(car_types(raw)):
        if name == car:
            return row, number
    raise ValueError(f"missing car type {car}")


def _wheel_mounts(raw, car):
    """Four local mount positions and tire sizes from the car types table."""
    wheels = np.frombuffer(_car_type(raw, car)[0], "<f4", 4*12, 288).reshape(4, 12)
    require(np.all(np.abs(wheels[:, :3]) < 2.5) and
            np.all((wheels[:, 4:6] > .08) & (wheels[:, 4:6] < .6)), "bad wheel mounts")
    return wheels


def _banner(base, car):
    """Scale the banner to the rear-window decal mesh's UV chart."""
    for texture in np.unique(base.faces[base.faces[:, 3] == DECAL, 4]):
        zone = (base.faces[:, 3] == DECAL) & (base.faces[:, 4] == texture)
        idx = np.unique(base.faces[zone, :3])
        centre = base.vertices["p"][idx].mean(0)
        if centre[0] < -.65 and abs(centre[1]) < .25:
            base.vertices = base.vertices.copy()
            uv = base.vertices["uv"][idx]
            # A few cars use a mirrored or split atlas. Reparameterize
            # just those surfaces from the rear-window vertices.
            if car in ("ECLIPSE", "GOLF", "SENTRA"):
                p = base.vertices["p"][idx]
                uv = np.column_stack((-p[:, 1], -p[:, 0]-p[:, 2]))
            base.vertices["uv"][idx] = (uv-uv.min(0)) / np.maximum(np.ptp(uv, axis=0), .01)
        else:
            base.faces[zone, 3] = GLASS


def _attached(matrix):
    """How an exhaust or a plate turns with its marker. The marker's local Z points out of the car.
    Exhaust and plate solids use +X inwards and +Z up."""
    return matrix[[2, 1, 0], :3] * np.array([[-1], [1], [1]])


@dataclass
class Model:
    vertices: np.ndarray
    faces: np.ndarray
    lights: np.ndarray
    exhaust: np.ndarray
    images: dict
    parts: list


def _assemble(data, car):
    require(car in CARS, "unknown garage car")
    folder = f"Cars/{car}"
    names = {p: f"{car}_KIT00_{p}_A" for p in PARTS}
    names["BASE"] = f"{car}_BASE_A"
    parts = _solids(source(data, folder+"/GEOMETRY.BIN"), names)
    parts.update(_solids(source(data, "Cars/PLATES/GEOMETRY.BIN"), {"PLATE": "LICENSE_PLATE_STYLE01_A"}))
    wheels = _wheel_mounts(source(data, "Global/GLOBALB.BUN"), car)
    vertices, faces = [], []

    def mount(part, offset=None, transform=None):
        solid = parts[part]
        v, f = solid.vertices.copy(), solid.faces.copy()
        if transform is not None:
            v["p"] = v["p"] @ transform
            v["n"] = v["n"] @ transform
        if offset is not None:
            v["p"] += offset
        f[:, :3] += sum(len(group) for group in vertices)
        vertices.append(v)
        faces.append(f)

    # Some lamp covers are filed under the common clear material.
    brakes = parts["BRAKELIGHT"].faces
    brakes[brakes[:, 3] == CLEAR, 3] = LENS
    base = parts["BASE"]
    _banner(base, car)
    for part in parts.values():
        if part is not base:
            part.faces[part.faces[:, 3] == DECAL, 3] = GLASS

    # The inner tire wall cards use a cutout in the tire texture.
    wheel = parts["WHEEL"]
    wheel.faces[wheel.faces[:, 3] == WHEEL_BACK, 3] = TIRE
    for part in sorted(parts.keys() - {"WHEEL", "EXHAUST", "PLATE"}):
        mount(part)
    # Wheel bearing marker locates the axle, with local +Y directed inboard.
    require(0xea8dfb05 in parts["WHEEL"].markers, "missing wheel hub")
    hub = parts["WHEEL"].markers[0xea8dfb05][0][3, :3]
    for wheel in wheels:
        sign = -np.sign(wheel[1])
        rot = np.diag([sign, sign, 1])
        mount("WHEEL", wheel[:3] - hub @ rot, rot)

    bumper = parts["REAR_BUMPER"].markers
    lamps = parts["BRAKELIGHT"].markers
    lights, exhaust = [], []
    def mount_accessory(part, matrix):
        mount(part, matrix[3, :3], _attached(matrix))

    for side in ("LEFT", "RIGHT"):
        group = lamps.get(key(side + "_BRAKELIGHT"))
        require(group, "missing brake light")
        lights.append(np.mean([m[3, :3] for m in group], axis=0))
        pipes = bumper.get(key(side + "_EXHAUST"), ())
        require(len(pipes) <= 1, "duplicate exhaust attachment")
        for matrix in pipes:
            mount_accessory("EXHAUST", matrix)
            exhaust.append(matrix[3, :3])
    require(exhaust and key("REAR_LICENSE_PLATE") in bumper, "missing rear bumper attachments")
    mount_accessory("PLATE", bumper[key("REAR_LICENSE_PLATE")][0])

    index = TextureIndex(data, [folder+"/TEXTURES.BIN", "Global/GLOBALB.BUN", "Cars/TEXTURES.BIN"])
    images = {mat: np.asarray(index.require(name)) for mat, name in (
        (PAINT, car+"_DOORLINE"), (LAMP, car+"_KIT00_BRAKELIGHT_ON"),
        (TIRE, car+"_TIRE"), (BADGE, car+"_BADGING"),
        (UNDER, "CARBOTTOM"), (PLATE, "LICENSE_PLATE"), (DECAL, MANUFACTURER[car]+"_WHITE_WIDE"))}
    return Model(np.concatenate(vertices), np.vstack(faces), np.array(lights),
                 np.array(exhaust), images, sorted(parts))


@dataclass
class Camera:
    yaw: int
    matrix: np.ndarray
    eye: np.ndarray
    focal: float = 1.
    cx: float = 0.
    cy: float = 0.

    def project(self, points):
        p = (points - self.eye) @ self.matrix
        require(np.all(p[:, 2] > 1), "invalid car camera depth")
        p[:, :2] *= self.focal / p[:, 2:3]
        p[:, :2] += (self.cx, self.cy)
        return p


def _cameras(model):
    # +X forward, +Y left, +Z up. Positive yaw moves the nose right.
    p = model.vertices["p"]
    height = 2.8 + float(p[:, 2].min())
    pitch = math.atan2(height-.48, 7.8)
    c, s = math.cos(pitch), math.sin(pitch)
    views, boxes = [], []
    for yaw in ANGLES:
        a = math.radians(yaw)
        co, si = math.cos(a), math.sin(a)
        matrix = np.array([[si, -co*s, co*c], [-co, -si*s, si*c], [0, -c, -s]])
        view = Camera(yaw, matrix, np.array([-7.8*co, -7.8*si, height]))
        xy = view.project(p)[:, :2]
        views.append(view)
        boxes.append([*xy.min(0), *xy.max(0)])
    # Same lens and road contact for every yaw. Pan inside the atlas slot
    # only when the nose or tail would otherwise extend beyond its bounds.
    left, top, right, bottom = np.asarray(boxes).T
    require((right-left).max() > .01 and bottom.max()-top.min() > .01, "empty car projection")
    focal = min((WIDTH-4)/(right-left).max(), (HEIGHT-4)/(bottom.max()-top.min()))
    for cam, a, b in zip(views, left, right):
        cam.focal = focal
        cam.cx = np.clip(WIDTH/2, 2-a*focal, WIDTH-2-b*focal)
        cam.cy = HEIGHT-2-bottom.max()*focal
    return views


def _ranges(start, end):
    sizes = np.maximum(end-start, 0)
    stops = np.cumsum(sizes)
    count = stops[-1] if len(stops) else 0
    require(count < 3000000, "car raster budget exceeded")
    owners = np.repeat(np.arange(len(sizes)), sizes)
    coord = np.arange(count) + (end-stops)[owners]
    return owners, coord


def _fragments(screen, indices):
    """Intersect triangle edges with scanlines, then expand covered pixel runs."""
    x, y, z = screen[indices].transpose(2, 0, 1)
    x, y = x*SAMPLES-.5, y*SAMPLES-.5
    dx, dy = np.roll(x, -1, axis=1)-x, np.roll(y, -1, axis=1)-y
    area = dx[:, 0]*dy[:, 1] - dx[:, 1]*dy[:, 0]
    lo = np.ceil(y.min(1)).astype(int).clip(0, HEIGHT*SAMPLES)
    hi = np.ceil(y.max(1)).astype(int).clip(0, HEIGHT*SAMPLES)
    hi[abs(area) < 1e-7] = 0
    face, row = _ranges(lo, hi)
    intersect = x[face] + (row[:, None]-y[face]) * (dx/np.where(dy == 0, 1, dy))[face]
    above = row[:, None] >= y[face]
    crosses = above != np.roll(above, -1, axis=1)
    x0 = np.where(crosses, intersect, WIDTH*SAMPLES).min(1)
    x1 = np.where(crosses, intersect, 0).max(1)
    run, ix = _ranges(np.ceil(np.maximum(x0, 0)).astype(int),
                      np.ceil(np.minimum(x1, WIDTH*SAMPLES)).astype(int))
    f, iy = face[run], row[run]
    # Perspective-correct barycentric weights. 1/z is linear on screen.
    inv = 1 / (area[f, None]*z[f])
    weights = ((ix[:, None]-x[f])*dy[f] - (iy[:, None]-y[f])*dx[f])
    weights = -np.roll(weights, 2, axis=1) * inv
    depth = weights.sum(1)
    weights /= depth[:, None]
    return iy*WIDTH*SAMPLES+ix, f, weights, depth


def _sample(image, uv):
    h, w = image.shape[:2]
    coords = (uv % 1) * (w, h) - .5
    x, y = np.floor(coords).astype(int).T
    u, v = (coords - np.floor(coords)).T[:, :, None]
    a, b = (x+1) % w, (y+1) % h
    return ((1-v) * ((1-u) * image[y, x] + u * image[y, a])
            + v * ((1-u) * image[b, x] + u * image[b, a]))


def _visible(model, camera):
    # The separate clear lens must not hide the lit reflector beneath it.
    faces = model.faces[model.faces[:, 3] != LENS]
    screen = camera.project(model.vertices["p"])
    pixel, f, bary, depth = _fragments(screen, faces[:, :3])

    def attr(name, take):
        values = model.vertices[name][faces[f[take], :3]]
        return np.einsum("nij,ni->nj", values, bary[take])

    badge = faces[f, 3] == BADGE
    if np.any(badge):
        alpha = _sample(model.images[BADGE], attr("uv", badge))[:, 3]
        depth[badge] = np.where(alpha >= 107, depth[badge] + .0001, -1)
    tire = faces[f, 3] == TIRE
    if np.any(tire):
        alpha = _sample(model.images[TIRE], attr("uv", tire))[:, 3]
        depth[tire] = np.where(alpha >= 107, depth[tire], -1)
    near = np.zeros(WIDTH*HEIGHT*SAMPLES**2)
    np.maximum.at(near, pixel, depth)
    take = near[pixel] == depth
    return (pixel[take], faces[f[take], 3], attr("p", take), attr("n", take), attr("uv", take))


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-8)


def _shade(model, camera, mat, p, n, uv):
    n = _unit(n)
    eye = _unit(camera.eye-p)
    v = np.sum(n*eye, axis=1, keepdims=True).clip(0, 1)
    refl = 2*n*v-eye
    x, y, z = n.T[:, :, None]
    rx, ry, rz = refl.T[:, :, None]
    # Mixed light strips on opposite sides of the street plus skylight.
    sky = (z*.5+.5).clip(.08, 1)
    fresnel = (1-v)**3
    dark = ((p[:, 2:3]+.05)*3).clip(.12, 1)
    keylight = (.3*z-.85*x+.35*y).clip(0, 1)
    diffuse = .08+.45*sky+.4*keylight
    cool = np.array([.52, .83, 1])
    amber = np.array([1, .56, .25])
    strips = np.zeros_like(p)
    for h, spread, power, tint in (
            (.02, .034, .36, cool), (.14, .033, .65, amber),
            (.26, .065, .64, cool), (.5, .025, .55, cool),
            (.82, .08, .3, cool), (.95, .034, .55, cool)):
        strips += np.exp(-((rz-h)/spread)**2) * power * tint
    strips *= (.14+.86*(np.sin(13*ry+4*rx)*.48+.5)**2)
    strips += np.exp(-((np.abs(ry)-.81)/.05)**2)*np.where(ry > 0, cool, amber)
    strips += np.exp(-((np.abs(ry)-.42)/.032)**2)*.7*cool
    env = strips + cool * (.06+.19*np.maximum(rz, 0)) + .08*np.maximum(-rz, 0)
    colour = (4+np.array([11, 16, 30])*sky) * dark

    paint = mat == PAINT
    tex = _sample(model.images[PAINT], uv[paint])/255
    mask = ((tex[:, 3:4]-.23)*1.22).clip(0, 1)
    metallic = (np.array([2, 12, 43]) + diffuse**2*np.array([0, 87, 234]))
    spec = env*(.12+.72*fresnel) + strips*.57
    base = (metallic + 255*spec + 160*fresnel*cool) * (.52+.48*dark)
    colour[paint] = (1-mask)*base[paint] + mask*(tex[:, :3]*220+12)
    glass = np.isin(mat, [GLASS, DECAL, BORDER])
    # Tinted rear glazing reflects the upper stories and overhead light boxes.
    panes = (np.sin(55*ry+13*rz+2*rx) > .28) & (np.cos(43*rz) > .31) & (rz > .27)
    tint = np.array([4, 8, 17]) + (28+fresnel*85)*env + 65*strips
    tint += panes * cool * 11
    colour[glass] = tint[glass]
    decal = mat == DECAL
    if np.any(decal):
        st = (uv[decal]-[.5, .205])/[.68, .185]+.5
        inside = np.all((st >= 0) & (st <= 1), axis=1)
        logo = _sample(model.images[DECAL], st)
        alpha = logo[:, 3:4]/255 * inside[:, None] * .84
        colour[decal] = colour[decal]*(1-alpha) + logo[:, :3]*alpha
    chrome = np.isin(mat, [CHROME, MIRROR, RIM])
    colour[chrome] = ((22 + 65*sky + 270*env) * (.66+.34*dark))[chrome]
    for item in (BADGE, PLATE, TIRE, UNDER, LAMP):
        here = mat == item
        if not np.any(here):
            continue
        rgb = _sample(model.images[item], uv[here])[:, :3]
        if item == TIRE:
            rgb = 5+rgb*(.14+.2*dark[here])+15*env[here]
        elif item == UNDER:
            rgb = 4+rgb*.21
        elif item == LAMP:
            emission = (rgb[:, :1] / 255)**3
            rgb = rgb*[1.75, .43, .41]+emission*[95, 112, 80]+14*env[here]
        elif item == PLATE:
            rgb = rgb * (.9+.2*sky[here])
        colour[here] = rgb
    return colour.clip(0, 255).astype(np.uint8)


def _render(model, camera):
    pix, *attributes = _visible(model, camera)
    rgba = np.zeros((HEIGHT*WIDTH*SAMPLES**2, 4), np.uint8)
    rgba[pix, :3] = _shade(model, camera, *attributes)
    rgba[pix, 3] = 255
    image = Image.fromarray(rgba.reshape(HEIGHT*SAMPLES, WIDTH*SAMPLES, 4))
    return image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def _pack(image):
    r, g, b, a = np.asarray(image, dtype=np.uint16).transpose(2, 0, 1)
    rgb = 0x8000 | (r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)
    return np.where(a >= 128, rgb, 0).astype("<u2").tobytes()


def bake(data: Path, car="RX7"):
    model = _assemble(data, car)
    frames, views = [], []

    def anchors(camera, points):
        projected = camera.project(points)[:, :2]
        require(np.all((projected >= 0) & (projected < (WIDTH, HEIGHT))), "attachment outside atlas")
        return projected.astype(int).tolist()

    for camera in _cameras(model):
        frames.append(_pack(_render(model, camera)))
        views.append({
            "yaw": camera.yaw,
            "lights": anchors(camera, model.lights),
            "exhaust": anchors(camera, model.exhaust),
        })
    return b"".join(frames), {
        "car": car, "width": WIDTH, "height": HEIGHT, "views": views,
        "triangles": len(model.faces), "vertices": len(model.vertices), "parts": model.parts,
    }
