"""A single stationary capture per placement, independent of the tracking stream."""

import csv
import math
from pathlib import Path
from statistics import mean

from .me_calib import write_json
from .me_run import save_set
from .me_shapes import NAMES, PERIOD, normalized

REFERENCE = {"CN": "length", "TR": "radius", "TG": "a"}
HEAD = [
    "trial",
    "shape",
    "point",
    "repeat",
    "planned_angle",
    "size_ref",
    "x_ref",
    "y_ref",
    "angle_ref",
    "detected",
    "correct",
    "size",
    "x",
    "y",
    "angle",
    "calibration_id",
    "note",
]

TOTAL = 5 * 2 * len(NAMES)  # Two placements per shape at each of five positions.
TARGET = math.ceil(0.95 * TOTAL)  # Table 9 requires at least 29 correct trials out of 30.


def template(path):
    with Path(path).open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, HEAD)
        writer.writeheader()
        for label in NAMES:
            for p in range(1, 6):
                for index, angle in enumerate((0, 30), 1):
                    writer.writerow(
                        dict(
                            trial=f"{label}-P{p}-{index}",
                            shape=label,
                            point=f"P{p}",
                            repeat=index,
                            planned_angle="" if label == "TR" else angle,
                        )
                    )


def read(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != HEAD:
            raise ValueError("Giữ nguyên tiêu đề và dấu phẩy của trials.csv.")
        rows = list(reader)
    expected = {f"{x}-P{p}-{i}" for x in NAMES for p in range(1, 6) for i in (1, 2)}
    if len(rows) != TOTAL or {r["trial"] for r in rows} != expected:
        raise ValueError(f"Cần đủ {TOTAL} mã lượt duy nhất, chỉ gồm CN, TG, TR.")
    for r in rows:
        if r["trial"] != "-".join([r["shape"], r["point"], r["repeat"]]):
            raise ValueError("Mã lượt và thông tin đặt vật không khớp.")
    return rows


def capture(path, result, refs=None):
    path = Path(path)
    data = read(path)
    row = next((r for r in data if not r["detected"]), None)
    if row is None:
        raise ValueError(f"Đã đủ {TOTAL} lượt. Mở bảng tổng hợp hoặc tạo đợt mới.")
    if any(x["synthetic"] or x["unit"] != "mm" for x in result["rows"]):
        raise ValueError("Cần ảnh thật đã hiệu chuẩn theo mm.")
    now = [r for r in result["rows"] if r["status"] == "measured"]
    bad = [r for r in result["rows"] if r["status"] == "invalid"]
    calid = result["rows"][0]["calibration_id"]
    if any(d["detected"] and d["calibration_id"] != calid for d in data):
        raise ValueError("Hồ sơ đã đổi. Tách đợt đánh giá mới.")
    if refs:
        row.update(refs)
    row["calibration_id"] = calid
    row["detected"] = "+".join([x["label"] for x in now + bad]) or "Bỏ sót"
    row["correct"] = int(len(now) == 1 and not bad and now[0]["label"] == row["shape"])
    if row["correct"]:
        x = now[0]
        row.update(size=x[REFERENCE[row["shape"]]], x=x["x"], y=x["y"], angle=x["angle_deg"])
    target = path.parent / row["trial"]
    save_set(target, result)
    pending = path.with_suffix(".pending.csv")
    with pending.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, HEAD)
        writer.writeheader()
        writer.writerows(data)
    pending.replace(path)
    return row


def analyze(path):
    rows = read(path)
    done = [r for r in rows if r["detected"]]
    valid = [r for r in done if r["correct"] == "1"]
    errors = []

    def num(row, name):
        value = float(row[name].replace(",", "."))
        if not math.isfinite(value):
            raise ValueError("Giá trị không hợp lệ tại " + row["trial"])
        return value

    for r in valid:
        e = dict(trial=r["trial"], point=r["point"], shape=r["shape"])
        if r["size_ref"] and r["size"]:
            e["size_mm"] = abs(num(r, "size") - num(r, "size_ref"))
        if all(r[k] for k in ("x", "x_ref", "y", "y_ref")):
            e["center_mm"] = math.hypot(
                num(r, "x") - num(r, "x_ref"), num(r, "y") - num(r, "y_ref")
            )
        if r["shape"] in PERIOD and r["angle_ref"] and r["angle"]:
            e["angle_deg"] = abs(
                normalized(num(r, "angle") - num(r, "angle_ref"), PERIOD[r["shape"]])
            )
        errors.append(e)

    def metrics(group):
        summary = {}
        for key, goal in [("size_mm", 1), ("center_mm", 1), ("angle_deg", 3)]:
            numbers = [e[key] for e in group if key in e]
            summary[key] = dict(
                n=len(numbers),
                mean=mean(numbers) if numbers else None,
                max=max(numbers, default=None),
                goal=goal,
            )
        return summary

    summary = dict(
        completed=len(done),
        correct=len(valid),
        errors=len(done) - len(valid),
        accuracy=len(valid) / TOTAL if len(done) == TOTAL else None,
        target_correct=TARGET,
        metrics=metrics(errors),
        by_position={
            p: metrics([e for e in errors if e["point"] == p])
            for p in ["P1", "P2", "P3", "P4", "P5"]
        },
        by_shape={s: metrics([e for e in errors if e["shape"] == s]) for s in NAMES},
        valid_trials=errors,
    )
    write_json(Path(path).parent / "summary.json", summary)
    return summary
