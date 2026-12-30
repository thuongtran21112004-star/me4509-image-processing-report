"""Tk UI; capture/processing/export run on a worker, widgets stay on main thread."""

import json
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

from .calibration import Calibration
from .capture import Source
from .demo import profile
from .export import Recorder, save_image
from .features import Features
from .pipeline import Pipeline
from .segmentation import Settings


class App:
    def __init__(self, root, project, args):
        self.root, self.project, self.args = root, project, args
        root.title("PlanarVision | Đo kích thước & theo dõi vật thể")
        root.geometry(
            f"{min(1280, root.winfo_screenwidth() - 80)}x{min(800, root.winfo_screenheight() - 120)}"
        )
        root.minsize(900, 620)
        self.messages = queue.Queue(maxsize=2)
        self.stop_event = threading.Event()
        self.worker = None
        self.pending = None
        self.last = None
        self.calibration = None
        self.intrinsics = None
        self.calibrating = False
        self.points = []
        self.cal_frame = None
        self.display_transform = None
        self.source_kind = tk.StringVar(value="demo")
        self.source_value = tk.StringVar(value="0")
        self.tracking_enabled = tk.BooleanVar(value=not args.no_tracking)
        self.orientation_enabled = tk.BooleanVar(value=args.orientation)
        self.dimensions_enabled = tk.BooleanVar(value=args.dimensions)
        self.polarity = tk.StringVar(value="light" if args.light else "dark")
        self.threshold = tk.IntVar(value=args.threshold)
        self.min_area = tk.DoubleVar(value=args.min_area)
        self.width = tk.DoubleVar(value=400)
        self.height = tk.DoubleVar(value=260)
        self.export_csv = tk.BooleanVar(value=True)
        self.export_video = tk.BooleanVar(value=args.record_video)
        self.show_mask = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Sẵn sàng. Chọn Demo rồi nhấn Bắt đầu.")
        self.profile_text = tk.StringVar(value="Chưa hiệu chuẩn — chỉ đo pixel")
        self._build()
        if args.video or args.image or args.camera is not None:
            self.source_kind.set("video" if args.video else ("image" if args.image else "camera"))
            self.source_value.set(args.video or args.image or str(args.camera))
        if args.profile:
            try:
                self.calibration = Calibration.load(args.profile)
                self._profile_label()
            except Exception as exc:
                messagebox.showerror("Profile", str(exc))
        root.protocol("WM_DELETE_WINDOW", lambda: self.stop(root.destroy))
        root.after(40, self.poll)

    def _build(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Title.TLabel", font=("Segoe UI", 19, "bold"))
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="PlanarVision", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            outer, text="Một hệ thống • Tracking trước • Hướng và kích thước bật riêng khi cần"
        ).pack(anchor="w", pady=(0, 10))
        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True)
        side_wrap = ttk.Frame(body, width=295)
        side_wrap.pack(side="left", fill="y", padx=(0, 12))
        side_wrap.pack_propagate(False)
        side_canvas = tk.Canvas(side_wrap, width=275, highlightthickness=0, background="#d9d9d9")
        side_scroll = ttk.Scrollbar(side_wrap, orient="vertical", command=side_canvas.yview)
        side_scroll.pack(side="right", fill="y")
        side_canvas.pack(side="left", fill="both", expand=True)
        side_canvas.configure(yscrollcommand=side_scroll.set)
        sidebar = ttk.Frame(side_canvas)
        side_window = side_canvas.create_window((0, 0), window=sidebar, anchor="nw")
        sidebar.bind(
            "<Configure>", lambda event: side_canvas.configure(scrollregion=side_canvas.bbox("all"))
        )
        side_canvas.bind(
            "<Configure>", lambda event: side_canvas.itemconfigure(side_window, width=event.width)
        )
        self.side_canvas = side_canvas
        source_box = ttk.LabelFrame(sidebar, text="1. Nguồn hình", padding=10)
        source_box.pack(fill="x", pady=4)
        combo = ttk.Combobox(
            source_box,
            textvariable=self.source_kind,
            values=["demo", "camera", "video", "image"],
            state="readonly",
            width=25,
        )
        combo.pack(fill="x")
        combo.bind("<<ComboboxSelected>>", self.change_source)
        ttk.Entry(source_box, textvariable=self.source_value).pack(fill="x", pady=5)
        ttk.Button(source_box, text="Chọn video / ảnh…", command=self.browse).pack(fill="x")
        controls = ttk.Frame(source_box)
        controls.pack(fill="x", pady=6)
        ttk.Button(controls, text="Bắt đầu", command=self.start).pack(
            side="left", expand=True, fill="x"
        )
        ttk.Button(controls, text="Dừng", command=self.stop).pack(
            side="left", expand=True, fill="x"
        )
        functions = ttk.LabelFrame(sidebar, text="2. Chức năng độc lập", padding=10)
        functions.pack(fill="x", pady=4)
        ttk.Checkbutton(
            functions,
            text="Tracking — ID, tâm, quỹ đạo",
            variable=self.tracking_enabled,
            command=self.features_changed,
        ).pack(anchor="w")
        ttk.Checkbutton(
            functions,
            text="Hướng — góc xoay của vật",
            variable=self.orientation_enabled,
            command=self.features_changed,
        ).pack(anchor="w")
        ttk.Checkbutton(
            functions,
            text="Kích thước — dài và rộng",
            variable=self.dimensions_enabled,
            command=self.features_changed,
        ).pack(anchor="w")
        ttk.Label(
            functions,
            text="Mặc định: chỉ tracking.\nÁp dụng khi Bắt đầu lần chạy mới.",
            wraplength=250,
        ).pack(anchor="w", pady=(4, 0))
        seg = ttk.LabelFrame(sidebar, text="3. Tách vật", padding=10)
        seg.pack(fill="x", pady=4)
        ttk.Label(seg, text="Vật tối: dark • Vật sáng: light").pack(anchor="w")
        ttk.Combobox(
            seg, textvariable=self.polarity, values=["dark", "light"], state="readonly"
        ).pack(fill="x")
        for label, variable in [
            ("Ngưỡng: -1 = Otsu, hoặc 0–255", self.threshold),
            ("Diện tích tối thiểu (pixel²)", self.min_area),
        ]:
            ttk.Label(seg, text=label).pack(anchor="w", pady=(5, 0))
            ttk.Entry(seg, textvariable=variable).pack(fill="x")
        cal = ttk.LabelFrame(sidebar, text="4. Hiệu chuẩn mặt bàn (khi cần mm)", padding=10)
        cal.pack(fill="x", pady=4)
        row = ttk.Frame(cal)
        row.pack(fill="x")
        for label, variable in [("Rộng (mm)", self.width), ("Cao (mm)", self.height)]:
            col = ttk.Frame(row)
            col.pack(side="left", expand=True, fill="x")
            ttk.Label(col, text=label).pack(anchor="w")
            ttk.Entry(col, textvariable=variable, width=12).pack(fill="x")
        ttk.Button(
            cal,
            text="Nạp nội tại camera… (tùy chọn)",
            command=lambda: self.stop(self.load_intrinsics),
        ).pack(fill="x", pady=(6, 0))
        ttk.Button(
            cal, text="Chọn 4 góc trên ảnh", command=lambda: self.stop(self.begin_calibration)
        ).pack(fill="x", pady=4)
        row = ttk.Frame(cal)
        row.pack(fill="x")
        ttk.Button(row, text="Nạp profile", command=lambda: self.stop(self.load_profile)).pack(
            side="left", expand=True, fill="x"
        )
        ttk.Button(row, text="Lưu profile", command=self.save_profile).pack(
            side="left", expand=True, fill="x"
        )
        ttk.Button(
            cal, text="Hủy chọn / Xóa hiệu chuẩn", command=lambda: self.stop(self.clear_profile)
        ).pack(fill="x", pady=4)
        ttk.Label(cal, textvariable=self.profile_text, wraplength=260).pack(anchor="w")
        output = ttk.LabelFrame(sidebar, text="5. Kết quả", padding=10)
        output.pack(fill="x", pady=4)
        ttk.Checkbutton(output, text="Ghi CSV và thông tin phiên", variable=self.export_csv).pack(
            anchor="w"
        )
        ttk.Checkbutton(output, text="Ghi thêm video AVI", variable=self.export_video).pack(
            anchor="w"
        )
        ttk.Checkbutton(
            output, text="Xem mask phân vùng", variable=self.show_mask, command=self.render
        ).pack(anchor="w")
        ttk.Button(output, text="Lưu ảnh hiện tại…", command=self.snapshot).pack(fill="x", pady=5)

        def bind_scroll(widget):
            widget.bind(
                "<MouseWheel>",
                lambda event: side_canvas.yview_scroll(-int(event.delta / 120), "units"),
            )
            for child in widget.winfo_children():
                bind_scroll(child)

        bind_scroll(sidebar)
        side_canvas.bind(
            "<MouseWheel>", lambda event: side_canvas.yview_scroll(-int(event.delta / 120), "units")
        )
        view = ttk.Frame(body)
        view.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(view, background="#17212b", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda event: self.render())
        self.canvas.bind("<Button-1>", self.click)
        columns = ["ID", "Trạng thái", "X", "Y", "Dài", "Rộng", "Góc", "Đơn vị"]
        self.table = ttk.Treeview(view, columns=columns, show="headings", height=6)
        for col in columns:
            self.table.heading(col, text=col)
            self.table.column(col, width=85, anchor="center")
        self.table.pack(fill="x", pady=(8, 0))
        self.configure_table(
            Features(not self.args.no_tracking, self.args.orientation, self.args.dimensions)
        )
        ttk.Label(outer, textvariable=self.status, wraplength=1180).pack(fill="x", pady=(8, 0))

    def selected_features(self):
        return Features(
            self.tracking_enabled.get(),
            self.orientation_enabled.get(),
            self.dimensions_enabled.get(),
        )

    def features_changed(self):
        self.status.set("Đã chọn chức năng. Dừng rồi Bắt đầu để áp dụng cho phiên mới.")

    def configure_table(self, features):
        columns = (["ID"] if features.tracking else []) + ["Trạng thái", "X", "Y"]
        if features.dimensions:
            columns += ["Dài", "Rộng"]
        if features.orientation:
            columns += ["Góc"]
        columns += ["Đơn vị"]
        self.table.configure(displaycolumns=columns)

    def _profile_label(self):
        c = self.calibration
        self.profile_text.set(
            ("MÔ PHỎNG • " if c and c.synthetic else "")
            + (
                f"{c.width_mm:g} × {c.height_mm:g} mm | {c.image_size[0]} × {c.image_size[1]} px\n"
                + ("Đã có nội tại" if c.camera_matrix is not None else "Chưa sửa méo ống kính")
                if c
                else "Chưa hiệu chuẩn — chỉ đo pixel"
            )
        )

    def change_source(self, event=None):
        def clear():
            self.clear_profile()
            self.intrinsics = None
            self.last = None
            self.render()

        self.stop(clear)

    def browse(self):
        path = filedialog.askopenfilename(title="Chọn video hoặc ảnh")
        if path:
            self.source_kind.set(
                "image"
                if Path(path).suffix.lower() in (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")
                else "video"
            )
            self.source_value.set(path)
            self.change_source()

    def start(self):
        if self.worker and self.worker.is_alive():
            return
        try:
            kind, value = self.source_kind.get(), self.source_value.get()
            c = self.calibration
            features = self.selected_features()
            if kind == "demo" and c is None and (features.orientation or features.dimensions):
                c = profile()
                self.calibration = c
            if kind != "demo" and c and c.synthetic:
                raise ValueError(
                    "Không dùng profile mô phỏng cho camera/video thật. Xóa hoặc nạp profile thật."
                )
            settings = Settings(
                polarity=self.polarity.get(),
                threshold=self.threshold.get(),
                min_area=self.min_area.get(),
            )
            if settings.min_area <= 0 or not -1 <= settings.threshold <= 255:
                raise ValueError("Diện tích phải > 0; ngưỡng từ -1 đến 255.")
        except Exception as exc:
            messagebox.showerror("Cấu hình", str(exc))
            return
        self._profile_label()
        self.calibrating = False
        self.stop_event.clear()
        self.pending = None
        while not self.messages.empty():
            self.messages.get_nowait()
        self.configure_table(features)
        export = self.export_csv.get() or self.export_video.get()
        video = self.export_video.get()
        self.worker = threading.Thread(
            target=self.run, args=(kind, value, c, settings, export, video, features), daemon=True
        )
        self.worker.start()
        self.status.set("Đang chạy. Thay đổi thông số có hiệu lực khi Bắt đầu lại.")

    def post(self, kind, value):
        while True:
            try:
                self.messages.put_nowait((kind, value))
                break
            except queue.Full:
                try:
                    self.messages.get_nowait()
                except queue.Empty:
                    pass

    def run(self, kind, value, calibration, settings, export, video, features):
        source = recorder = None
        ending = ""
        try:
            source = Source(kind, value)
            pipeline = Pipeline(calibration, settings, features, synthetic=kind == "demo")
            deadline = time.perf_counter()
            count = 0
            while not self.stop_event.is_set():
                item = source.read()
                if item is None:
                    break
                index, timestamp, frame = item
                result = pipeline.process(frame, index, timestamp)
                result["raw"] = frame
                result["source_identity"] = (kind, value)
                if export:
                    if recorder is None:
                        recorder = Recorder(
                            self.args.output,
                            dict(kind=kind, value=value),
                            source.fps,
                            pipeline,
                            video,
                        )
                    recorder.write(result)
                self.post("frame", result)
                count += 1
                if kind in ("demo", "video"):
                    deadline += 1 / source.fps
                    self.stop_event.wait(max(0, deadline - time.perf_counter()))
            ending = f"Đã dừng: {count} frame." + (
                f" Kết quả: {recorder.directory}" if recorder else ""
            )
        except Exception as exc:
            ending = "Lỗi: " + str(exc)
        finally:
            if source:
                source.close()
            try:
                if recorder:
                    recorder.close()
            except Exception as exc:
                ending += " | Lỗi đóng kết quả: " + str(exc)
            self.post("done", ending)

    def stop(self, action=None):
        self.stop_event.set()
        if self.worker and self.worker.is_alive():
            self.pending = action
            self.status.set("Đang dừng nguồn hình và hoàn tất file kết quả…")
        elif action:
            action()

    def poll(self):
        fresh = None
        try:
            while True:
                kind, value = self.messages.get_nowait()
                if kind == "frame":
                    self.last = fresh = value
                else:
                    self.status.set(value)
        except queue.Empty:
            pass
        if fresh is not None and not self.calibrating:
            # Draw only the newest frame; older queued frames are already stale.
            self.render()
            self.table.delete(*self.table.get_children())
            for r in fresh["rows"]:
                unit = "mm" if r["calibration_id"] else "px"
                self.table.insert(
                    "",
                    "end",
                    values=[
                        r["track_id"],
                        r["status"],
                        r["x_" + unit],
                        r["y_" + unit],
                        r["length_" + unit],
                        r["width_" + unit],
                        r["axis_angle_deg"],
                        unit,
                    ],
                )
        if self.pending and (not self.worker or not self.worker.is_alive()):
            action, self.pending = self.pending, None
            action()
            try:
                if not self.root.winfo_exists():
                    return
            except tk.TclError:
                return
        self.root.after(40, self.poll)

    def render(self):
        if self.calibrating and self.cal_frame is not None:
            image = self.cal_frame.copy()
            for i, point in enumerate(self.points):
                cv2.circle(image, tuple(map(int, point)), 7, (0, 0, 255), -1)
                cv2.putText(
                    image,
                    str(i + 1),
                    tuple(map(int, point)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (255, 0, 0),
                    2,
                )
        elif self.last:
            image = self.last["mask"] if self.show_mask.get() else self.last["image"]
        else:
            self.canvas.delete("all")
            self.canvas.create_text(
                max(self.canvas.winfo_width(), 100) // 2,
                180,
                text="Chọn nguồn hình rồi nhấn Bắt đầu",
                fill="#c5d5e5",
                font=("Segoe UI", 16),
            )
            return
        h, w = image.shape[:2]
        cw, ch = max(self.canvas.winfo_width(), 1), max(self.canvas.winfo_height(), 1)
        scale = min(cw / w, ch / h)
        dw, dh = max(1, int(w * scale)), max(1, int(h * scale))
        ox, oy = (cw - dw) // 2, (ch - dh) // 2
        if (dw, dh) != (w, h):
            image = cv2.resize(
                image, (dw, dh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
            )
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB) if image.ndim == 3 else image
        self.photo = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.canvas.delete("all")
        self.canvas.create_image(ox, oy, image=self.photo, anchor="nw")
        self.display_transform = (ox, oy, dw / w, dh / h, w, h)

    def begin_calibration(self):
        if not self.last:
            messagebox.showinfo("Hiệu chuẩn", "Chạy nguồn hình để lấy một frame trước.")
            return
        try:
            if self.last.get("source_identity") != (
                self.source_kind.get(),
                self.source_value.get(),
            ):
                raise ValueError("Nguồn đã đổi. Chạy nguồn mới trước khi chọn góc.")
            self.cal_frame = self.last["raw"].copy()
            if self.intrinsics:
                d = self.intrinsics
                if list(self.cal_frame.shape[1::-1]) != d["image_size"]:
                    raise ValueError("Độ phân giải nội tại không khớp ảnh.")
                self.cal_frame = cv2.undistort(
                    self.cal_frame, np.asarray(d["camera_matrix"]), np.asarray(d["distortion"])
                )
            elif self.calibration and self.calibration.camera_matrix is not None:
                self.cal_frame = self.calibration.undistort(self.cal_frame)
                self.intrinsics = self.calibration.as_dict()
            self.points = []
            self.calibrating = True
            self.show_mask.set(False)
            self.status.set(
                "Bấm 4 góc theo thứ tự: TRÊN TRÁI → TRÊN PHẢI → DƯỚI PHẢI → DƯỚI TRÁI. Kích thước nhập là kích thước thật của vùng này."
            )
            self.render()
        except Exception as exc:
            messagebox.showerror("Hiệu chuẩn", str(exc))

    def click(self, event):
        if not self.calibrating or not self.display_transform:
            return
        ox, oy, sx, sy, w, h = self.display_transform
        x, y = (event.x - ox) / sx, (event.y - oy) / sy
        if not (0 <= x <= w - 1 and 0 <= y <= h - 1):
            return
        self.points.append([x, y])
        self.render()
        if len(self.points) == 4:
            try:
                extra = (
                    {}
                    if not self.intrinsics
                    else dict(
                        camera_matrix=self.intrinsics["camera_matrix"],
                        distortion=self.intrinsics["distortion"],
                    )
                )
                self.calibration = Calibration.create(
                    (w, h),
                    self.points,
                    self.width.get(),
                    self.height.get(),
                    synthetic=self.source_kind.get() == "demo",
                    camera_note=self.source_kind.get() + ": " + self.source_value.get(),
                    **extra,
                )
                self.calibrating = False
                self._profile_label()
                self.status.set(
                    "Đã tạo profile. Nhấn Bắt đầu để áp dụng, rồi kiểm tra bằng vật chuẩn độc lập."
                )
                self.render()
            except Exception as exc:
                self.points = []
                messagebox.showerror("Hiệu chuẩn", str(exc))
                self.render()

    def load_intrinsics(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if path:
            try:
                d = json.loads(Path(path).read_text(encoding="utf-8"))
                k = np.asarray(d["camera_matrix"], float)
                distortion = np.asarray(d["distortion"], float)
                if (
                    k.shape != (3, 3)
                    or distortion.size not in (4, 5, 8, 12, 14)
                    or not np.isfinite(k).all()
                    or not np.isfinite(distortion).all()
                    or len(d["image_size"]) != 2
                ):
                    raise ValueError("File nội tại không hợp lệ.")
                self.intrinsics = d
                self.calibration = None
                self._profile_label()
                self.status.set("Đã nạp nội tại. Chọn lại 4 góc trên ảnh được khử méo.")
            except Exception as exc:
                messagebox.showerror("Nội tại", str(exc))

    def load_profile(self):
        path = filedialog.askopenfilename(
            initialdir=self.project / "calibration", filetypes=[("JSON", "*.json")]
        )
        if path:
            try:
                c = Calibration.load(path)
                if c.synthetic and self.source_kind.get() != "demo":
                    raise ValueError("Profile này chỉ dành cho mô phỏng.")
                self.calibration = c
                self.intrinsics = c.as_dict() if c.camera_matrix is not None else None
                self.width.set(c.width_mm)
                self.height.set(c.height_mm)
                self.calibrating = False
                self._profile_label()
            except Exception as exc:
                messagebox.showerror("Profile", str(exc))

    def save_profile(self):
        if not self.calibration:
            messagebox.showinfo("Profile", "Chưa có hiệu chuẩn để lưu.")
            return
        path = filedialog.asksaveasfilename(
            initialdir=self.project / "calibration",
            defaultextension=".json",
            filetypes=[("JSON", "*.json")],
        )
        if path:
            try:
                self.calibration.save(path)
                self.status.set("Đã lưu profile: " + path)
            except Exception as exc:
                messagebox.showerror("Lưu profile", str(exc))

    def clear_profile(self):
        self.calibration = None
        self.calibrating = False
        self.points = []
        self._profile_label()
        self.render()

    def snapshot(self):
        if not self.last:
            return
        path = filedialog.asksaveasfilename(
            initialdir=self.project / "results",
            defaultextension=".png",
            filetypes=[("PNG", "*.png")],
        )
        if path:
            try:
                save_image(path, self.last["image"])
                self.status.set("Đã lưu ảnh: " + path)
            except Exception as exc:
                messagebox.showerror("Lưu ảnh", str(exc))


def launch(project, args):
    root = tk.Tk()
    App(root, project, args)
    root.mainloop()
