"""Extract contours [7] and classify their geometry. See docs/THAM_KHAO.md for sources."""

from dataclasses import dataclass

import cv2
import numpy as np

from .geometry import transform
from .segmentation import _roi_masks

NAMES = {"CN": "Chữ nhật", "TG": "Tam giác đều", "TR": "Tròn"}
PERIOD = {"CN": 180, "TG": 120}  # Rotational symmetry in degrees. A circle has no preferred axis.


@dataclass
class Shape:
    label: str
    center: np.ndarray
    length: float
    width: float
    angle: float | None
    fields: dict
    outline: np.ndarray


@dataclass
class Observation:
    contour: np.ndarray
    measurement: Shape


def normalized(theta, period):
    return float((theta + period / 2) % period - period / 2)


def direction(v, period):
    return normalized(np.degrees(np.arctan2(v[1], v[0])), period)


def subpixel(gray, contour, local=False):
    """Move contour pixels to the half-level crossing between object and background.

    findContours returns centres of the outermost object pixels, about half a pixel inside the edge.
    """
    c = contour[:, 0].astype(np.float32)
    tangent = np.roll(c, -3, axis=0) - np.roll(c, 3, axis=0)
    normal = np.c_[tangent[:, 1], -tangent[:, 0]] * np.sign(cv2.contourArea(contour, oriented=True))
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-6)
    t = np.arange(-4, 4.01, 0.25)
    sample = cv2.remap(
        gray,
        (c[:, :1] + normal[:, :1] * t).astype(np.float32),
        (c[:, 1:] + normal[:, 1:] * t).astype(np.float32),
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    ).astype(float)
    if local:
        # Sample both sides of each normal to estimate the local half-intensity level.
        # A shadow can lower the background intensity on just one side of a block.
        inner = np.median(sample[:, :5], axis=1, keepdims=True)
        outer = np.median(sample[:, -5:], axis=1, keepdims=True)
    else:
        inner, outer = np.median(sample[:, 0]), np.median(sample[:, -1])
    value = (sample - (inner + outer) / 2) * np.where(outer >= inner, 1, -1)
    left, right = value[:, :-1], value[:, 1:]
    crossing = (left < 0) & (right >= 0)
    where = t[:-1] + 0.25 * left / np.where(crossing, left - right, 1)
    where = np.where(crossing & (np.abs(where - 0.5) <= 2), where, np.inf)
    best = where[np.arange(len(c)), np.argmin(np.abs(where - 0.5), axis=1)]
    return c + normal * np.where(np.isfinite(best), best, 0.5)[:, None]


def top_face(points, eye):
    """Remove the visible side wall from the silhouette of a convex block.

    Seen from the lens, the base is the top face scaled by k about the foot of the camera.
    An edge facing away from the foot is a top edge; an edge facing it is a base edge.
    """
    foot, k = eye
    hull = cv2.convexHull(np.asarray(points, np.float32))[:, 0].astype(float) - foot
    t = np.linspace(0, 2 * np.pi, 1440, endpoint=False)
    n = np.c_[np.cos(t), np.sin(t)]
    support = (n @ hull.T).max(axis=1)
    support = np.where(support < 0, support / k, support)
    m = cv2.moments(hull.astype(np.float32))
    if m["m00"] <= 0:
        return None
    inside = np.array([m["m10"], m["m01"]]) / m["m00"]
    gap = support - n @ inside
    if gap.min() <= 0:
        return None
    # Intersect the half-planes n · x <= support through their polar dual.
    dual = n / gap[:, None]
    u = dual[np.sort(cv2.convexHull(dual.astype(np.float32), returnPoints=False).ravel())]
    v = np.roll(u, -1, axis=0)
    det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    vertices = np.c_[v[:, 1] - u[:, 1], u[:, 0] - v[:, 0]] / det[:, None]
    return (vertices + inside + foot).astype(np.float32)


def refine_edges(silhouette, corners, eye=None):
    """Discard the outer 12% at each end of a side, then intersect the fitted lines."""
    lines = []
    middle = corners.mean(axis=0)
    for a, b in zip(corners, np.roll(corners, -1, axis=0)):
        vec = b - a
        points = silhouette
        if eye:
            foot, k = eye
            out = np.array([vec[1], -vec[0]])
            out = out if out @ (a - middle) > 0 else -out
            if out @ (a - foot) < 0:
                points = foot + (silhouette - foot) / k
        unit = vec / np.linalg.norm(vec)
        t = (points - a) @ unit / np.linalg.norm(vec)
        normal = np.array([-unit[1], unit[0]])
        keep = (
            (t > 0.12) & (t < 0.88) & (np.abs((points - a) @ normal) < 0.07 * np.linalg.norm(vec))
        )
        if np.count_nonzero(keep) < 5:
            return corners
        vx, vy, x, y = cv2.fitLine(points[keep], cv2.DIST_L2, 0, 0.01, 0.01).ravel()
        lines.append([-vy, vx, vy * x - vx * y])
    lines = np.array(lines)
    meets = np.cross(np.roll(lines, 1, axis=0), lines)
    if np.min(np.abs(meets[:, 2])) < 0.35:
        return corners
    result = meets[:, :2] / meets[:, 2:]
    return (
        result
        if np.max(np.linalg.norm(result - corners, axis=1)) < 0.09 * np.ptp(corners, axis=0).max()
        else corners
    )


def fit_center(p):
    origin = p.mean(axis=0)
    q = p - origin
    return (
        origin
        + np.linalg.lstsq(np.c_[2 * q, np.ones(len(p))], np.sum(q * q, axis=1), rcond=None)[0][:2]
    )


def _recover_corners(p, corners, area):
    """Seed the line fit even when the dark mask rounds off a vertex."""
    if not 3 <= len(corners) <= 6:
        return corners
    # Even a three-point approximation can cut deeply into a rounded tip.
    # With extra vertices, look for a short bevel before testing triangle fit.
    if len(corners) > 3:
        lengths = np.linalg.norm(corners - np.roll(corners, 1, axis=0), axis=1)
        if lengths.min() > 0.30 * lengths.max():
            return corners
    # Nearly collinear samples can destabilise the enclosing triangle at
    # some orientations. Retry on a lightly simplified hull if necessary.
    hull = cv2.convexHull(p)
    for simplify in (False, True):
        seed = cv2.approxPolyDP(hull, 0.001 * cv2.arcLength(hull, True), True) if simplify else hull
        try:
            enclosing, triangle = cv2.minEnclosingTriangle(seed)
        except cv2.error:
            continue
        if triangle is not None and 0 < 0.93 * enclosing <= min(area, cv2.contourArea(seed)):
            # The line fit and geometric checks still use the original points.
            return triangle.reshape(3, 2)
    if len(corners) == 5:
        box = cv2.minAreaRect(p)
        if area >= 0.92 * np.prod(box[1]):
            return cv2.boxPoints(box)
    return corners


def classify(points, eye=None, recover_corners=False):
    """Measure the top face. The contour tolerances in Table 2 are project settings."""
    p = silhouette = np.asarray(points, np.float32).reshape(-1, 2)
    if len(p) < 3:
        return None
    if eye:
        if cv2.contourArea(p) < 0.94 * cv2.contourArea(cv2.convexHull(p)):
            return None
        p = top_face(p, eye)
        if p is None or len(p) < 3:
            return None
    area = cv2.contourArea(p)
    perimeter = cv2.arcLength(p, True)
    if area < 1e-6 or perimeter <= 0 or area < 0.94 * cv2.contourArea(cv2.convexHull(p)):
        return None
    corners = cv2.approxPolyDP(p, 0.021 * perimeter, True).reshape(-1, 2)
    if recover_corners:
        corners = _recover_corners(p, corners, area)
    if len(corners) in (3, 4) and cv2.isContourConvex(corners):
        corners = refine_edges(silhouette, corners, eye)
        edges = np.roll(corners, -1, axis=0) - corners
        sizes = np.linalg.norm(edges, axis=1)
        if min(sizes) < 1e-5:
            return None
        center = corners.mean(axis=0)
        if abs(cv2.contourArea(corners) - area) > area * 0.09:
            return None
        if len(corners) == 3:
            if max(sizes) / min(sizes) > 1.1:
                return None
            angles = [np.degrees(np.arctan2(y, x)) for x, y in corners - center]
            i = int(np.argmin(np.abs(angles)))
            a, b, c = np.roll(sizes, -(i + 1))
            s = cv2.contourArea(corners)
            h = 2 * s / a
            return Shape(
                "TG",
                center,
                float(sizes.mean()),
                float(h),
                normalized(angles[i], 120),
                dict(a=a, b=b, c=c, h=h, area=s, perimeter=a + b + c),
                corners,
            )
        units = edges / sizes[:, None]
        if np.max(np.abs(np.sum(units * np.roll(units, 1, axis=0), axis=1))) > 0.15:
            return None
        if np.max(np.abs(sizes[:2] / sizes[2:] - 1)) > 0.1:
            return None
        means = (sizes[:2] + sizes[2:]) / 2
        i = int(np.argmax(means))
        L, W = float(means[i]), float(means[1 - i])
        theta = direction(edges[i] - edges[i + 2], PERIOD["CN"])
        return Shape(
            "CN",
            center,
            L,
            W,
            theta,
            dict(length=L, width=W, area=L * W, perimeter=2 * (L + W)),
            corners,
        )
    if len(corners) < 6 or 4 * np.pi * area / perimeter**2 < 0.78:
        return None
    # Check radial spread and area too. A square has circularity π/4, just above 0.78.
    center = fit_center(p)
    if eye:
        foot, k = eye
        n = silhouette - center
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
        base = (n @ (center - foot)) + np.linalg.norm(p - center, axis=1).mean() < 0
        p = np.where(base[:, None], foot + (silhouette - foot) / k, silhouette)
        center = fit_center(p)
    radii = np.linalg.norm(p - center, axis=1)
    radius = float(radii.mean())
    if radius <= 0 or radii.std() / radius > 0.033 or np.max(np.abs(radii / radius - 1)) > 0.09:
        return None
    if abs(area / (np.pi * radius**2) - 1) > 0.06:
        return None
    t = np.linspace(0, 2 * np.pi, 90, endpoint=False)
    return Shape(
        "TR",
        center,
        radius * 2,
        radius * 2,
        None,
        dict(
            radius=radius, diameter=radius * 2, area=np.pi * radius**2, perimeter=2 * np.pi * radius
        ),
        center + radius * np.c_[np.cos(t), np.sin(t)],
    )


def _shadow_threshold(gray, roi, otsu):
    """Limit the Otsu threshold [5] for dark blocks. The percentiles are project settings."""
    hist = cv2.calcHist([gray], [0], roi, [256], [0, 256]).ravel().cumsum()
    if not hist[-1]:
        return otsu
    paper = np.searchsorted(hist, 0.85 * hist[-1])
    core = np.searchsorted(hist, 0.25 * hist[int(otsu)])
    # Don't let a broad shadow become the dark reference on an empty sheet.
    core = min(core, 0.20 * paper)
    return min(otsu, round(core + 0.24 * (paper - core)))


def _outline_inside(shape, cal, inside):
    # A dark-core mask can stop a few pixels short of the true tip.
    h, w = inside.shape
    xy = cal.to_image(shape.outline) if cal else shape.outline * [1, -1] + [0, h - 1]
    x, y = np.rint(xy).astype(np.int32).T
    return np.all((x >= 0) & (x < w) & (y >= 0) & (y < h)) and np.all(inside[y, x])


# Apply opening, then closing [1, Ch. 5, slides 67–68] [6] before extracting contours [7].
def segment(frame, cal, settings, eye=None):
    h, w = frame.shape[:2]
    roi, inside = _roi_masks(h, w, cal)
    thresh = settings.threshold  # Global threshold [1, Ch. 6, slide 37]. Use Otsu [5] in auto mode.
    shadow = settings.shadow_filter and settings.polarity == "dark" and thresh < 0
    kernel_size = (3, 3) if shadow else (5, 5)  # Gaussian smoothing [1, Ch. 3, slide 92]
    gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), kernel_size, 0)
    if thresh < 0:
        sample = gray[roi > 0] if cal else gray
        thresh, _ = cv2.threshold(sample, 0, 255, cv2.THRESH_OTSU)
        if shadow:
            thresh = _shadow_threshold(gray, roi, thresh)
    mode = cv2.THRESH_BINARY_INV if settings.polarity == "dark" else cv2.THRESH_BINARY
    mask = cv2.threshold(gray, thresh, 255, mode)[1]
    mask = cv2.bitwise_and(mask, roi)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    for op in (cv2.MORPH_OPEN, cv2.MORPH_CLOSE):
        mask = cv2.morphologyEx(mask, op, kernel)
    mask = cv2.bitwise_and(mask, roi)
    contours = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
    found, rejected = [], []  # Preserve the reason for each rejected contour.
    for contour in sorted(contours, key=cv2.contourArea, reverse=True):
        if cv2.contourArea(contour) < settings.min_area:
            continue
        pts = contour[:, 0]
        if not np.all(inside[pts[:, 1], pts[:, 0]]):
            rejected.append((contour, "touches_roi"))
            continue
        edge = subpixel(gray, contour, local=shadow)
        world = (
            cal.to_world(edge) if cal else transform(edge, [[1, 0, 0], [0, -1, h - 1], [0, 0, 1]])
        )
        shape = classify(world, eye, recover_corners=shadow)
        if shape is None:
            rejected.append((contour, "other"))
        elif shadow and not _outline_inside(shape, cal, inside):
            rejected.append((contour, "touches_roi"))
        elif len(found) >= settings.max_objects:
            rejected.append((contour, "limit"))
        else:
            found.append(Observation(contour, shape))
    return mask, found, rejected
