"""Camera calibration [1, Ch. 8, slides 51–55] and planar measurement [2–4]."""

import json
from pathlib import Path

import cv2
import numpy as np

from .calibration import Calibration
from .geometry import transform

PATTERN = (9, 6)  # Count inner corners. A board with 10 × 7 squares has 9 × 6 corners.
PATTERNS = ((9, 6), (10, 7))
PITCH = 20.0


def board_grid(pattern=PATTERN, pitch=PITCH):
    if pattern not in PATTERNS:
        raise ValueError("Chọn bảng 10 × 7 hoặc 11 × 8 ô.")
    if not np.isfinite(pitch) or pitch <= 0:
        raise ValueError("Cạnh ô phải là một số dương theo mm.")
    cols, rows = pattern  # Object points lie on the board at Z = 0, in mm.
    return np.indices((rows, cols))[::-1].reshape(2, -1).T.astype(np.float32) * float(pitch)


GRID = board_grid()


# Find inner corners and refine their pixel coordinates [1, Ch. 8, slides 53–54].
def find_board(frame, pattern=PATTERN):
    if pattern not in PATTERNS:
        raise ValueError("Chọn bảng 10 × 7 hoặc 11 × 8 ô.")
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    ok, corners = cv2.findChessboardCorners(
        gray, pattern, cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE
    )
    if ok:
        corners = cv2.cornerSubPix(
            gray,
            corners,
            (5, 5),
            (-1, -1),
            (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 40, 0.01),
        )
    else:
        ok, corners = cv2.findChessboardCornersSB(gray, pattern)
    if not ok or len(corners) != pattern[0] * pattern[1]:
        raise ValueError(
            f"Không thấy đủ {pattern[0]} × {pattern[1]} góc. Kiểm tra số ô, lề trắng và độ nét."
        )
    return corners.reshape(-1, 2).astype(np.float32)


def validate_lens(data, size):
    if tuple(data["image_size"]) != tuple(size):
        raise ValueError("Sai độ phân giải. Trả về cấu hình iVCam ban đầu hoặc hiệu chuẩn lại.")
    k = np.asarray(data["camera_matrix"], float)
    d = np.asarray(data["distortion"], float)
    if (
        k.shape != (3, 3)
        or min(k[0, 0], k[1, 1]) <= 0
        or d.size not in (4, 5, 8, 12, 14)
        or not np.isfinite(k).all()
        or not np.isfinite(d).all()
    ):
        raise ValueError("K hoặc D không hợp lệ.")
    return k, d.reshape(-1, 1)


def fit_lens(views, size, pattern=PATTERN, pitch=PITCH):
    if len(views) < 10:
        raise ValueError("Cần tối thiểu 10 ảnh rõ. Nên dùng 15–25 ảnh ở nhiều góc nghiêng.")
    grid = board_grid(pattern, pitch)
    obj = np.column_stack([grid, np.zeros(len(grid), np.float32)])  # Board coordinates (X, Y, 0)
    img = [np.asarray(v, np.float32).reshape(-1, 1, 2) for v in views]
    if any(len(v) != len(grid) or not np.isfinite(v).all() for v in img):
        raise ValueError("Bộ ảnh thiếu góc hoặc lẫn hai loại bảng. Hãy bắt đầu lại bộ ảnh nội tại.")
    rms, k, d, rotations, translations = cv2.calibrateCamera(
        [obj] * len(img), img, tuple(size), None, None
    )
    errors = []  # Compare observed and reprojected corners in pixels for each view [3].
    for v, r, t in zip(img, rotations, translations):
        projected, _ = cv2.projectPoints(obj, r, t, k, d)
        errors.append(float(np.sqrt(np.mean(np.sum((projected - v) ** 2, axis=2)))))
    if (
        not np.isfinite(rms)
        or max(k[0, 0], k[1, 1]) > 10 * max(size)
        or not 0 < k[0, 2] < size[0]
        or not 0 < k[1, 2] < size[1]
    ):
        raise ValueError(
            "Nội tại bất thường. Bổ sung ảnh nghiêng theo cả hai trục và các góc khung."
        )
    data = dict(
        schema_version=1,
        image_size=list(size),
        camera_matrix=k.tolist(),
        distortion=d.tolist(),
        rms_px=float(rms),
        errors_px=errors,
        board=dict(cols=pattern[0], rows=pattern[1], square_mm=float(pitch)),
    )
    validate_lens(data, size)
    return data


def undistort(frame, lens):
    if lens is None:
        return frame.copy()
    k, d = validate_lens(lens, frame.shape[1::-1])
    return cv2.undistort(frame, k, d)


def make_plane(clean, lens, width, height, note="", manual=None, pattern=PATTERN, pitch=PITCH):
    size = clean.shape[1::-1]
    if not np.isfinite([width, height]).all() or min(width, height) <= 0:
        raise ValueError("Kích thước vùng đo phải là số dương.")
    k, d = (None, None) if lens is None else validate_lens(lens, size)
    preview = clean.copy()
    rms = None
    if manual is None:
        xy = board_grid(
            pattern, pitch
        )  # Translate the grid centre, then flip Y to get plane coordinates [4].
        cols, rows = pattern
        grid = find_board(clean, pattern).reshape(rows, cols, 2)
        if grid[0, 0, 0] > grid[0, -1, 0]:
            grid = grid[:, ::-1]
        if grid[0, 0, 1] > grid[-1, 0, 1]:
            grid = grid[::-1]
        pixels = np.ascontiguousarray(grid.reshape(-1, 2))
        direction = pixels[cols - 1] - pixels[0]
        if abs(direction[1]) > direction[0]:
            raise ValueError(f"Đặt bàn cờ nằm ngang, cạnh {cols + 1} ô hướng sang phải.")
        mm = (xy - xy[-1] / 2) * [1, -1] + [width / 2, height / 2]
        H, _ = cv2.findHomography(pixels, mm, 0)
        if H is None or not np.isfinite(H).all():
            raise ValueError("Không xác lập được mặt phẳng.")
        rms = float(np.sqrt(np.mean(np.sum((transform(pixels, H) - mm) ** 2, axis=1))))
        if rms > 1:
            raise ValueError(f"Sai lệch khớp bàn cờ {rms:.2f} mm. Kiểm tra độ phẳng, K và D.")
        manual = transform([[0, height], [width, height], [width, 0], [0, 0]], np.linalg.inv(H))
        if np.any(manual < 0) or np.any(manual > np.array(size) - 1):
            raise ValueError(
                "Vùng đo vượt ảnh. Giảm rộng/cao vùng đo hoặc đưa bàn cờ về giữa rồi tính H lại."
            )
        cv2.drawChessboardCorners(preview, pattern, pixels.reshape(-1, 1, 2), True)
    cal = Calibration.create(
        size, manual, width, height, camera_matrix=k, distortion=d, camera_note=note
    )
    outline = np.rint(cal.points).astype(np.int32)
    cv2.polylines(preview, [outline], True, (20, 160, 45), 2)
    for p, label in zip(outline, ["+Y", "XY", "+X", "O"]):
        x, y = np.clip(p + [4, -5], [0, 22], np.array(size) - [42, 4])
        cv2.putText(
            preview,
            label,
            (int(x), int(y)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (30, 60, 220),
            2,
            cv2.LINE_AA,
        )
    return cal, preview, rms


def camera_eye(cal, thickness):
    """Foot of the lens on the measured plane (mm) and the apparent scale of a base `thickness` below it.

    Use K to recover pose [4]. The project uses k = Z / (Z + thickness) for the base.
    """
    if not cal or cal.camera_matrix is None or thickness <= 0:
        return None
    b = np.linalg.inv(cal.camera_matrix) @ cal.inverse
    b *= 2 / (np.linalg.norm(b[:, 0]) + np.linalg.norm(b[:, 1])) * np.sign(b[2, 2])
    # Recover the rotation from b = [r1 r2 t]. Positive Z points towards the camera.
    u, _, vt = np.linalg.svd(np.c_[b[:, :2], np.cross(b[:, 0], b[:, 1])])
    lens = -(u @ vt).T @ b[:, 2]
    if not np.isfinite(lens).all() or lens[2] <= 0:
        raise ValueError(
            "K và H không khớp nhau, không xác định được vị trí camera. Hiệu chuẩn lại."
        )
    return lens[:2], float(lens[2] / (lens[2] + thickness))


def write_json(path, obj):
    Path(path).write_text(
        json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )


def validate_profile(cal, size, camera=None):
    if cal.synthetic:
        raise ValueError("Không thể dùng hồ sơ mô phỏng cho nguồn thật.")
    cal.validate_size(size)
    if camera is not None and cal.camera_note.startswith("ivcam:"):
        if cal.camera_note != "ivcam:" + str(camera):
            raise ValueError("Sai camera hoặc chế độ mở. Chọn đúng nguồn rồi nạp lại hồ sơ.")
    return cal
