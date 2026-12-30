"""Desktop station. Capture runs independently of Tk, only the newest frame is displayed."""

import json
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

from . import me_trials as trials
from .calibration import Calibration
from .export import save_image
from .me_calib import (
    PATTERNS,
    PITCH,
    board_grid,
    find_board,
    fit_lens,
    make_plane,
    undistort,
    validate_lens,
    validate_profile,
    write_json,
)
from .me_demo import demo_profile, scene
from .me_pipeline import Session, dimensions
from .me_run import Recording, file_source, new_folder, open_camera, save_set
from .me_shapes import NAMES
from .segmentation import Settings

BOARDS = {f"{cols + 1} × {rows + 1}": (cols, rows) for cols, rows in PATTERNS}


def capture_loop(out, stop, source, index, backend, resolution, path):
    def send(value):
        try:
            out.put_nowait(value)
        except queue.Full:
            try:
                out.get_nowait()
            except queue.Empty:
                pass
            out.put_nowait(value)

    cap = video = None
    try:
        if source == "camera":
            cap = open_camera(index, backend, resolution)
            fps = cap.get(cv2.CAP_PROP_FPS)
            fps = fps if 1 <= fps <= 120 else 30
        elif source == "file":
            video = file_source(path)
            fps = video.fps
        else:
            sim = demo_profile()
            fps = 30
        i = 0
        # On Windows with Python 3.12 monotonic() can tick only every 15.6 ms.
        # DirectShow can deliver buffered camera frames closer together.
        start = time.perf_counter()
        last_live = -1.0
        while not stop.is_set():
            if cap is not None:
                ok, frame = cap.read()
                if not ok or frame is None:
                    raise ValueError("Mất hình từ iVCam. Kiểm tra kết nối rồi nhấn Mở iVCam.")
                stamp = time.perf_counter() - start
                if stamp <= last_live:
                    continue
                last_live = stamp
            elif video:
                item = video.read()
                if item is None:
                    break
                i, stamp, frame = item
            else:
                frame, stamp = scene(sim, i), i / fps
            send(("frame", (i, stamp, frame, fps)))
            i += 1
            if not cap:
                stop.wait(max(0, start + i / fps - time.perf_counter()))
    except Exception as error:
        send(("error", str(error)))
    finally:
        if cap is not None:
            cap.release()
        if video:
            video.close()


class Station:
    def __init__(self, root, project):
        self.root, self.base = root, Path(project)
        self.out = self.base / "results"
        self.profiles = self.base / "calibration"
        self.profiles.mkdir(exist_ok=True)
        self.out.mkdir(exist_ok=True)
        self.worker = self.recorder = self.cal = self.lens = self.result = None
        self.source = self.identity = self.size = self.session = self.trial_file = None
        self.view_folder = self.freeze = None
        self.messages = queue.Queue(maxsize=1)
        self.stop_event = threading.Event()
        self.views, self.checks, self.points = [], [], []
        self.waiting = False
        self.last_update = self.frame_wall = 0
        self.img_mode = tk.StringVar(value="Kết quả")
        self.index = tk.IntVar(value=0)
        self.api = tk.StringVar(value="Auto")
        self.res = tk.StringVar(value="Auto")
        self.board = tk.StringVar(value=next(iter(BOARDS)))
        self.pitch = tk.StringVar(value=f"{PITCH:g}")
        self.board_preview = None
        self.width = tk.DoubleVar(value=300)
        self.height = tk.DoubleVar(value=200)
        self.threshold = tk.IntVar(value=-1)
        self.shadow_filter = tk.BooleanVar(value=True)
        self.area = tk.DoubleVar(value=280)
        self.polarity = tk.StringVar(value="dark")
        self.track = tk.BooleanVar(value=True)
        self.gate = tk.DoubleVar(value=75)
        self.missing = tk.DoubleVar(value=0.65)
        self.thick = tk.DoubleVar(value=15)
        self.movie = tk.BooleanVar(value=False)
        self.msg = tk.StringVar(
            value="Kết nối điện thoại với iVCam trên PC rồi chọn camera. Có thể chạy thử Demo trước."
        )
        self.info = tk.StringVar(value="Chưa có nguồn ảnh")
        self.state = tk.StringVar(value="Chưa hiệu chuẩn • px")
        self.lens_text = tk.StringVar(value="0 ảnh • Cần 10 ảnh, nên dùng 15–25 ảnh")
        self.check_text = tk.StringVar(value="Chưa kiểm tra đoạn chuẩn")
        self.trial_text = tk.StringVar(value="Chưa tạo đợt đo")
        self.build()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(30, self.tick)

    def call(self, fn):
        try:
            fn()
        except Exception as exc:
            self.msg.set(str(exc))
            messagebox.showerror("ME4509", str(exc), parent=self.root)

    def build(self):
        r = self.root
        r.title("ME4509   /   PlanarVision     •     Đo và theo dõi ba khối")
        r.geometry(
            f"{min(1420, r.winfo_screenwidth() - 30)}x{min(890, r.winfo_screenheight() - 80)}"
        )
        r.minsize(910, 610)
        r.configure(bg="#f1f5f8")
        st = ttk.Style(r)
        st.theme_use("clam")
        st.configure(".", font=("Segoe UI", 10))
        st.configure("TFrame", background="#f1f5f8")
        st.configure("TLabel", background="#f1f5f8", foreground="#163449")
        st.configure("TCheckbutton", background="#f1f5f8")
        st.configure("TButton", padding=(6, 6), background="#e1eaf1", foreground="#123249")
        st.configure("Go.TButton", background="#086759", foreground="white")
        st.map("Go.TButton", background=[("active", "#034c45")])
        st.configure("Treeview", rowheight=25, font=("Segoe UI", 9))
        st.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        top = tk.Frame(r, bg="#102f42", pady=10, padx=14)
        top.pack(fill="x")
        tk.Label(
            top,
            text="ME4509   /   PlanarVision",
            bg="#102f42",
            fg="white",
            font=("Segoe UI", 15, "bold"),
        ).pack(side="left")
        tk.Label(
            top, textvariable=self.info, bg="#102f42", fg="#b5f0df", font=("Segoe UI", 10)
        ).pack(side="right")
        ttk.Label(r, textvariable=self.msg, wraplength=880, padding=7, foreground="#084f52").pack(
            side="bottom", fill="x"
        )
        left = ttk.Frame(r, width=350, padding=(8, 8))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        self.tabs = ttk.Notebook(left)
        self.tabs.pack(fill="both", expand=True)

        def page(name):
            panel = ttk.Frame(self.tabs)
            self.tabs.add(panel, text=name)
            scroll = ttk.Scrollbar(panel)
            scroll.pack(side="right", fill="y")
            view = tk.Canvas(panel, bg="#f1f5f8", highlightthickness=0, yscrollcommand=scroll.set)
            scroll.configure(command=view.yview)
            view.pack(fill="both", expand=True)
            group = ttk.Frame(view, padding=9)
            win = view.create_window((0, 0), window=group, anchor="nw")
            group.bind("<Configure>", lambda e: view.configure(scrollregion=view.bbox("all")))
            view.bind("<Configure>", lambda e: view.itemconfigure(win, width=e.width))
            return group

        def label(p, s, bold=False):
            args = {"text": s} if isinstance(s, str) else {"textvariable": s}
            ttk.Label(
                p,
                **args,
                wraplength=285,
                justify="left",
                font=("Segoe UI", 10, "bold" if bold else "normal"),
            ).pack(fill="x", pady=(6, 3))

        def button(p, name, fn, main=False):
            b = ttk.Button(
                p,
                text=name,
                style="Go.TButton" if main else "TButton",
                command=lambda: self.call(fn),
            )
            b.pack(fill="x", pady=3)
            return b

        def field(p, name, var, values=None):
            row = ttk.Frame(p)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=name).pack(side="left")
            widget = (
                ttk.Entry(row, textvariable=var, width=12)
                if not values
                else ttk.Combobox(row, textvariable=var, values=values, width=11, state="readonly")
            )
            widget.pack(side="right")
            return widget

        a = page("1  Nguồn")
        label(a, "Điện thoại qua iVCam", True)
        label(a, "Mở iVCam ở cả hai thiết bị. Nếu thấy webcam khác, đổi chỉ số và mở lại.")
        field(a, "Chỉ số camera", self.index)
        field(a, "Chế độ mở", self.api, ["Auto", "DirectShow", "MSMF"])
        field(a, "Độ phân giải", self.res, ["Auto", "640x480", "1280x720", "1920x1080"])
        button(a, "Mở iVCam", lambda: self.start("camera"), True)
        button(a, "Dừng nguồn và kết thúc ghi", self.stop)
        label(a, "Thử ngoại tuyến", True)
        button(a, "Demo • 3 khối chuyển động", lambda: self.start("demo"))
        button(a, "Mở ảnh hoặc video…", self.browse)
        label(
            a,
            "Đặt camera sau nhìn xuống, giữ nguyên chiều ảnh, tiêu cự và zoom. Kiểm tra đúng kích thước ảnh nhận ở thanh trên.",
        )
        label(
            a,
            "Sau khi mở đúng nguồn, chọn 2 Calib. Dùng 3 Đo để điều chỉnh tracking và lưu kết quả.",
        )
        b = page("2  Calib")
        label(b, "A  •  Nội tại camera", True)
        self.board_box = field(b, "Số ô ngang × dọc", self.board, list(BOARDS))
        self.pitch_entry = field(b, "Cạnh một ô (mm)", self.pitch)
        label(b, "Đo 5 ô rồi chia 5. Giữ cố định điện thoại, di chuyển và nghiêng bảng.")
        button(b, "Kiểm tra góc  •  không lưu", self.check_board)
        label(b, self.lens_text)
        self.grab_button = button(b, "", self.grab)
        button(b, "Tính và lưu K, D", self.solve)
        button(b, "Nạp K, D từ tệp…", self.load_lens)
        button(b, "Bắt đầu lại bộ ảnh nội tại", self.reset_views)
        label(b, "B  •  Mặt phẳng đo", True)
        label(b, "Kê bàn cờ ngang mặt trên vật. Đặt bảng nằm ngang, tâm bảng ở giữa vùng đo.")
        field(b, "Rộng vùng đo (mm)", self.width)
        field(b, "Cao vùng đo (mm)", self.height)
        self.plane_button = button(b, "", self.auto_plane, True)
        self.board.trace_add("write", self.update_board)
        self.update_board()
        button(b, "Chọn thủ công 4 góc vùng đo", lambda: self.begin("manual"))
        button(b, "Nạp hồ sơ đã lưu…", self.load_profile)
        button(b, "Xóa hiệu chuẩn khỏi phiên", self.clear_profile)
        c = page("3  Đo")
        label(c, "Đối chứng 100 mm", True)
        label(
            c,
            "Dùng thước ngang mặt trên vật. Đặt giữa đoạn 100 mm ở P1 giữa, P2 trên trái, P3 trên phải, P4 dưới trái, P5 dưới phải.",
        )
        label(c, self.check_text)
        button(c, "Đóng băng ảnh và chọn 2 điểm", lambda: self.begin("check"), True)
        button(c, "Hủy chọn điểm  •  Esc", self.cancel)
        label(c, "Nhận dạng và theo dõi", True)
        ttk.Checkbutton(c, text="Theo dõi ID và quỹ đạo", variable=self.track).pack(anchor="w")
        field(c, "Vật tối / sáng", self.polarity, ["dark", "light"])
        field(c, "Ngưỡng −1 = tự động", self.threshold)
        ttk.Checkbutton(
            c, text="Khử bóng trên giấy sáng (dark, −1)", variable=self.shadow_filter
        ).pack(anchor="w")
        field(c, "Diện tích tối thiểu px²", self.area)
        field(c, "Ghép ID tối đa (mm)", self.gate)
        field(c, "Giữ ID khi mất (s)", self.missing)
        field(c, "Chiều dày khối (mm)", self.thick)
        label(
            c,
            "Dùng chiều dày để loại thành bên cùng màu, cần có K, D. Nhập 0 nếu thành bên đã dán trắng.",
        )
        button(c, "Áp dụng và khởi tạo lại ID", self.restart)
        ttk.Checkbutton(c, text="Ghi thêm video có chú thích", variable=self.movie).pack(
            anchor="w", pady=4
        )
        self.record_button = button(c, "Bắt đầu ghi CSV", self.toggle_record, True)
        button(c, "Lưu bộ ảnh và số đo hiện tại", self.snapshot)
        d = page("4  Thử")
        label(d, f"Kiểm tra {trials.TOTAL} lượt", True)
        label(
            d,
            "Mỗi lượt chỉ đặt một vật. Đo chuẩn lần lượt ở P1 giữa, P2 trên trái, P3 trên phải, P4 dưới trái, P5 dưới phải.",
        )
        label(
            d, "Hai góc 0° và 30°. Tròn nhấc lên rồi đặt lại. Cảnh ba vật lưu riêng bằng mục 3 Đo."
        )
        button(d, "Tạo đợt đo mới", self.new_trials)
        button(d, "Tiếp tục từ trials.csv…", self.resume)
        label(d, self.trial_text, True)
        button(d, "Chốt lượt và nhập chuẩn…", self.capture_trial, True)
        button(d, "Tính sai số và lưu báo cáo", self.summary)
        label(
            d,
            "Ghi cả lần sai hoặc bỏ sót. Nếu để trống chuẩn, có thể bổ sung vào trials.csv khi ứng dụng ngừng ghi rồi tính lại.",
        )
        self.root.bind("<Escape>", lambda e: self.cancel())
        right = ttk.Frame(r, padding=(3, 9, 12, 0))
        right.pack(side="left", fill="both", expand=True)
        bar = ttk.Frame(right)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, textvariable=self.state, wraplength=390).pack(side="left")
        sel = ttk.Combobox(
            bar,
            textvariable=self.img_mode,
            state="readonly",
            width=14,
            values=["Kết quả", "Ảnh gốc", "Đã khử méo", "Nhị phân"],
        )
        sel.pack(side="right")
        sel.bind("<<ComboboxSelected>>", lambda e: self.render())
        bottom = ttk.Frame(right)
        bottom.pack(side="bottom", fill="x", pady=(7, 0))
        cols = ["ID", "Hình", "Trạng thái", "X", "Y", "Kích thước", "Góc °", "S", "P", "Đơn vị"]
        table = self.table = ttk.Treeview(bottom, columns=cols, show="headings", height=5)
        for col, width in zip(cols, [40, 96, 88, 66, 66, 196, 63, 78, 72, 59]):
            table.heading(col, text=col)
            table.column(col, width=width, minwidth=width, anchor="center")
        scroll = ttk.Scrollbar(bottom, orient="horizontal", command=table.xview)
        table.configure(xscrollcommand=scroll.set)
        table.pack(fill="x")
        scroll.pack(fill="x")
        self.canvas = tk.Canvas(right, bg="#13293b", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.render())
        self.canvas.bind("<Button-1>", lambda e: self.call(lambda: self.click(e)))
        self.render()

    def start_calibration(self, index=0):
        """Open the iVCam setup used in the lab. Capturing a board remains manual."""
        self.index.set(index)
        self.api.set("DirectShow")
        self.res.set("640x480")
        self.board.set(next(name for name, pattern in BOARDS.items() if pattern == (10, 7)))
        self.tabs.select(1)
        self.start("camera")

    def browse(self):
        path = filedialog.askopenfilename(title="Chọn ảnh hoặc video")
        if path:
            self.start("file", path)

    def start(self, source, path=None):
        index, api, res = self.index.get(), self.api.get(), self.res.get()
        if source == "camera" and index < 0:
            raise ValueError("Chỉ số camera phải từ 0.")
        self.stop()
        if self.worker and self.worker.is_alive():
            self.waiting = True

            def retry():
                if not self.waiting:
                    return
                if self.worker.is_alive():
                    self.root.after(80, retry)
                else:
                    self.call(lambda: self.start(source, path))

            self.root.after(80, retry)
            return
        self.source = source
        self.identity = f"{index}/{api}" if source == "camera" else str(path or "demo")
        self.size = self.result = self.cal = self.lens = self.freeze = None
        self.checks = []
        self.reset_views()
        if source == "demo":
            self.cal = demo_profile()
        self.restart()
        self.render()
        self.stop_event = threading.Event()
        self.messages = queue.Queue(maxsize=1)
        self.worker = threading.Thread(
            target=capture_loop,
            args=(self.messages, self.stop_event, source, index, api, res, path),
            daemon=True,
        )
        self.worker.start()
        self.msg.set("Đang mở nguồn hình…")
        self.info.set("Đang kết nối")

    def stop(self):
        self.waiting = False
        self.stop_event.set()
        self.finish_record()
        self.cancel()
        self.msg.set("Đã dừng nguồn. Mở lại nguồn sẽ tạo phiên mới.")
        self.info.set("Đã dừng")

    def close(self):
        try:
            self.stop()
        finally:
            if self.worker:
                self.worker.join(timeout=0.6)
            self.root.destroy()

    def restart(self):
        threshold, area = self.threshold.get(), self.area.get()
        gate, missing, thick = self.gate.get(), self.missing.get(), self.thick.get()
        if not np.isfinite(thick) or not 0 <= thick <= 100:
            raise ValueError("Chiều dày khối từ 0 đến 100 mm.")
        if (
            not np.isfinite([area, gate, missing]).all()
            or not -1 <= threshold <= 255
            or min(area, gate, missing) <= 0
            or missing > 10
        ):
            raise ValueError(
                "Ngưỡng từ −1 đến 255. Diện tích và khoảng ghép phải dương. Giữ ID tối đa 10 giây."
            )
        self.finish_record()
        self.session = Session(
            self.cal,
            Settings(
                polarity=self.polarity.get(),
                threshold=threshold,
                min_area=area,
                shadow_filter=self.shadow_filter.get(),
            ),
            self.track.get(),
            gate if self.cal else 160,
            missing,
            thick,
        )
        self.status()
        if self.result:
            self.process(self.item)
        self.msg.set("Đã áp dụng cấu hình. Các ID bắt đầu lại trong phiên mới.")

    def status(self):
        c = self.cal
        if not c:
            self.state.set("Chưa có H  •  px" + ("  •  Đã nạp K, D" if self.lens else ""))
        else:
            tag = (
                "MÔ PHỎNG"
                if c.synthetic
                else ("K, D và H" if c.camera_matrix is not None else "Chỉ H")
            )
            check = " • Đã kiểm tra" if len(self.checks) == 5 else " • Chưa kiểm đủ 5 điểm"
            wall = (
                " • Bù thành bên" if self.session and self.session.eye else " • Không bù thành bên"
            )
            self.state.set(
                f"{tag}  •  {c.width_mm:g} × {c.height_mm:g} mm"
                + ("" if c.synthetic else wall + check)
            )
        positions = ["P1 giữa", "P2 trên trái", "P3 trên phải", "P4 dưới trái", "P5 dưới phải"]
        self.check_text.set(
            f"Đạt {len(self.checks)}/5"
            + (
                " • Tiếp theo " + positions[len(self.checks)]
                if len(self.checks) < 5
                else " • Hoàn tất"
            )
        )

    def tick(self):
        try:
            if not self.stop_event.is_set() and self.freeze is None and not self.messages.empty():
                kind, value = self.messages.get_nowait()
                if kind == "error":
                    raise ValueError(value)
                first = self.size is None
                self.process(value)
                if first:
                    if self.source == "demo":
                        self.msg.set(
                            "Dữ liệu mô phỏng. CN, TG, TR là mã ba hình. S là diện tích và P là chu vi."
                        )
                    elif self.source == "camera" and self.tabs.index("current") == 1:
                        self.msg.set(
                            "Đưa trọn bàn cờ vào ảnh, chọn Kiểm tra góc rồi xác nhận cạnh ô trước khi chụp."
                        )
                    else:
                        self.msg.set(
                            "Đã nhận ảnh. Chọn 2 Calib để xác lập mặt phẳng hoặc nạp hồ sơ."
                        )
            if (
                self.worker
                and not self.worker.is_alive()
                and self.messages.empty()
                and self.recorder
            ):
                self.finish_record()
        except queue.Empty:
            pass
        except Exception as error:
            self.stop()
            self.msg.set("Lỗi nguồn hoặc xử lý • " + str(error))
        self.root.after(18, self.tick)

    def process(self, item):
        i, stamp, frame, fps = item
        self.size = frame.shape[1::-1]
        self.item = item
        self.result = self.session.process(frame, i, stamp)
        if self.recorder:
            self.recorder.write(self.result)
        self.frame_wall = time.monotonic()
        source = {"demo": "Demo", "file": "Ảnh / video", "camera": "Camera " + str(self.identity)}[
            self.source
        ]
        self.info.set(
            f"{source}   •   {self.size[0]} × {self.size[1]} px   •   {i}"
            + ("   •   REC" if self.recorder else "")
        )
        self.render()
        if self.frame_wall - self.last_update > 0.1 or self.source == "file" or i == 0:
            self.last_update = self.frame_wall
            self.table.delete(*self.table.get_children())
            for row in self.result["rows"]:
                state = {
                    "measured": "Đã đo",
                    "pixel": "Pixel",
                    "predicted": "Dự đoán",
                    "invalid": "Loại",
                    "empty": "Trống",
                }[row["status"]]
                vals = [
                    row["id"],
                    NAMES.get(row["label"], row["label"]),
                    state,
                    row["x"],
                    row["y"],
                    dimensions(row),
                    row["angle_deg"] if row["label"] != "TR" else "N/A",
                    row["area"],
                    row["perimeter"],
                    row["unit"],
                ]
                self.table.insert(
                    "", "end", values=[f"{v:.2f}" if isinstance(v, float) else v for v in vals]
                )

    def render(self):
        self.canvas.delete("all")
        cw, ch = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        if self.freeze is not None:
            image = self.freeze.copy()
            for i, xy in enumerate(self.points, 1):
                cv2.drawMarker(
                    image, tuple(np.rint(xy).astype(int)), (0, 0, 240), cv2.MARKER_CROSS, 18, 2
                )
        elif self.board_preview is not None and time.monotonic() < self.board_preview[0]:
            image = self.board_preview[1]
        elif self.result:
            self.board_preview = None
            key = {"Kết quả": "image", "Ảnh gốc": "raw", "Đã khử méo": "clean", "Nhị phân": "mask"}[
                self.img_mode.get()
            ]
            if key == "clean" and self.lens is not None and not self.cal:
                image = undistort(self.result["raw"], self.lens)
            else:
                image = self.result[key]
        else:
            self.canvas.create_text(
                cw / 2,
                ch / 2,
                text="Mở iVCam hoặc chạy Demo",
                font=("Segoe UI", 16),
                fill="#cceae8",
            )
            return
        h, w = image.shape[:2]
        scale = min(cw / w, ch / h)
        dw, dh = max(1, round(w * scale)), max(1, round(h * scale))
        ox, oy = (cw - dw) // 2, (ch - dh) // 2
        resized = cv2.resize(
            image, (dw, dh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
        )
        pic = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB) if resized.ndim == 3 else resized
        self.photo = ImageTk.PhotoImage(Image.fromarray(pic))
        self.canvas.create_image(ox, oy, anchor="nw", image=self.photo)
        self.display = ox, oy, dw / w, dh / h

    def raw(self, real=False):
        if not self.result:
            raise ValueError("Mở nguồn và đợi khung hình đầu tiên.")
        if self.source == "camera" and (
            self.stop_event.is_set() or time.monotonic() - self.frame_wall > 3
        ):
            raise ValueError("Camera đang dừng hoặc ảnh quá cũ. Mở lại nguồn và kiểm tra iVCam.")
        if real and self.source == "demo":
            raise ValueError("Không dùng Demo để hiệu chuẩn hoặc đánh giá camera thật.")
        return self.result["raw"]

    def update_board(self, *_):
        self.board_preview = None
        cols, rows = BOARDS[self.board.get()]
        self.grab_button.configure(text=f"Chụp bàn cờ  •  {cols} × {rows} góc trong")
        self.plane_button.configure(text=f"Tìm {cols * rows} góc, tính H và lưu")

    def board_params(self):
        pattern = BOARDS[self.board.get()]
        try:
            pitch = float(self.pitch.get().replace(",", "."))
        except ValueError:
            raise ValueError("Nhập cạnh một ô theo mm, ví dụ 20 hoặc 19,8.") from None
        board_grid(pattern, pitch)
        return pattern, pitch

    def check_board(self):
        raw = self.raw(True)
        if self.freeze is not None:
            raise ValueError("Bấm Esc để kết thúc chọn điểm trước.")
        # Try 70 inner corners first. The 54-corner grid also fits inside the larger board.
        candidates = [self.board.get()] if self.views else list(reversed(BOARDS))
        for name in candidates:
            pattern = BOARDS[name]
            try:
                corners = find_board(raw, pattern)
            except ValueError:
                continue
            self.board.set(name)
            preview = raw.copy()
            cv2.drawChessboardCorners(preview, pattern, corners.reshape(-1, 1, 2), True)
            self.board_preview = (time.monotonic() + 3, preview)
            self.msg.set(
                f"Tìm thấy {len(corners)} góc trong trên bảng {name} ô. Chưa lưu ảnh. Kiểm tra cạnh ô trước khi chụp."
            )
            self.render()
            self.root.after(3100, self.render)
            return
        raise ValueError(
            "Chưa thấy đủ góc. Đưa trọn bảng và viền trắng vào hình, giữ yên và kiểm tra nét."
        )

    def reset_views(self):
        self.board_preview = None
        self.board_box.configure(state="readonly")
        self.pitch_entry.configure(state="normal")
        self.views, self.view_folder = [], None
        self.lens_text.set("0 ảnh • Cần 10 ảnh, nên dùng 15–25 ảnh")

    def grab(self):
        raw = self.raw(True)
        pattern, _ = self.board_params()
        corners = find_board(raw, pattern)
        if any(
            min(
                np.mean(np.linalg.norm(corners - v, axis=1)),
                np.mean(np.linalg.norm(corners[::-1] - v, axis=1)),
            )
            < 0.015 * min(self.size)
            for v in self.views
        ):
            raise ValueError("Tư thế gần trùng. Đổi vị trí hoặc nghiêng bảng thêm.")
        if not self.view_folder:
            self.view_folder = new_folder(self.profiles, "lens")
        save_image(self.view_folder / f"view_{len(self.views) + 1:02}.png", raw)
        self.views.append(corners)
        self.board_box.configure(state="disabled")
        self.pitch_entry.configure(state="disabled")
        self.board_preview = None
        self.lens_text.set(f"{len(self.views)} ảnh đủ {len(corners)} góc • nên dùng 15–25 ảnh")
        self.msg.set("Đã lưu ảnh bàn cờ. Thay đổi vị trí và góc nghiêng của bảng.")

    def solve(self):
        self.raw(True)
        data = fit_lens(self.views, self.size, *self.board_params())
        rms = data["rms_px"]
        if rms > 1 and not messagebox.askyesno(
            "Kiểm tra độ nét", f"RMS {rms:.2f} px khá cao. Vẫn dùng bộ ảnh này?"
        ):
            return
        path = self.view_folder / "intrinsics.json"
        if path.exists():
            path = self.view_folder / f"intrinsics_{time.time_ns()}.json"
        write_json(path, data)
        save_image(self.view_folder / "undistorted.png", undistort(self.result["raw"], data))
        self.apply_lens(data)
        self.msg.set(f"RMS tái chiếu {rms:.3f} px. Đã lưu {path}")

    def apply_lens(self, data):
        validate_lens(data, self.size)
        self.cancel()
        self.lens = data
        self.cal = None
        self.checks = []
        self.restart()
        self.lens_text.set("Đã có K, D. Tiếp tục bước B.")

    def load_lens(self):
        self.raw(True)
        path = filedialog.askopenfilename(
            initialdir=self.profiles, filetypes=[("Nội tại", "*.json")]
        )
        if path:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if data.get("synthetic"):
                raise ValueError("Không dùng hồ sơ mô phỏng.")
            self.apply_lens(data)

    def clear_profile(self):
        self.raw(True)
        self.cal = self.lens = None
        self.cancel()
        self.checks = []
        self.reset_views()
        self.restart()

    def auto_plane(self):
        raw = self.raw(True)
        if self.lens is None and not messagebox.askyesno(
            "Chưa có nội tại", "Tính H nhanh khi chưa khử méo? Hãy kiểm tra chuẩn trước khi đo."
        ):
            return
        self.set_plane(undistort(raw, self.lens))

    def set_plane(self, clean, points=None):
        note = "ivcam:" + self.identity if self.source == "camera" else "offline"
        params = {} if points is not None else dict(zip(("pattern", "pitch"), self.board_params()))
        cal, preview, rms = make_plane(
            clean, self.lens, self.width.get(), self.height.get(), note, points, **params
        )
        folder = new_folder(self.profiles, "plane")
        cal.save(folder / "profile.json")
        save_image(folder / "reference.png", preview)
        save_image(folder / "source.png", self.result["raw"])
        details = dict(fit_rms_mm=rms, source=note, method="manual", H=cal.matrix.tolist())
        if points is None:
            cols, rows = params["pattern"]
            details.update(
                method=f"board{cols * rows}",
                board=dict(cols=cols, rows=rows, square_mm=params["pitch"]),
            )
        write_json(folder / "fit.json", details)
        self.board_preview = None
        self.cancel()
        self.cal = cal
        self.checks = []
        self.restart()
        self.msg.set(f"Đã lưu {folder.name}/profile.json. Bỏ bảng và kiểm tra chuẩn ở mục 3 Đo.")
        self.tabs.select(2)

    def load_profile(self):
        self.raw(True)
        path = filedialog.askopenfilename(initialdir=self.profiles, filetypes=[("Hồ sơ", "*.json")])
        if path:
            c = validate_profile(
                Calibration.load(path),
                self.size,
                self.identity if self.source == "camera" else None,
            )
            if not messagebox.askyesno(
                "Xác nhận vị trí",
                "Tripod, điện thoại, chiều ảnh, ống kính, zoom và vùng đo vẫn như lúc lưu? Nếu đã đổi vị trí, nạp K, D và tính lại H.",
            ):
                return
            self.cancel()
            self.lens = c.as_dict() if c.camera_matrix is not None else None
            self.width.set(c.width_mm)
            self.height.set(c.height_mm)
            self.cal = c
            self.checks = []
            self.restart()
            self.tabs.select(2)
            self.msg.set("Đã nạp hồ sơ. Kiểm tra lại chuẩn tại 5 vị trí trước khi thử nghiệm.")

    def begin(self, mode):
        raw = self.raw(True)
        if mode == "check" and not self.cal:
            raise ValueError("Cần tính H trước.")
        if mode == "check" and len(self.checks) == 5:
            self.checks = []
            self.status()
        self.finish_record()
        self.mode = mode
        self.points = []
        self.freeze = undistort(raw, self.lens)
        self.msg.set(
            "Chọn góc trên trái → trên phải → dưới phải → dưới trái của vùng đúng kích thước đã nhập. Esc để hủy."
            if mode == "manual"
            else "Bấm hai đầu đoạn 100 mm trên ảnh. Esc để hủy."
        )
        self.render()

    def cancel(self):
        self.freeze = None
        self.points = []
        self.render()

    def click(self, event):
        if self.freeze is None:
            return
        ox, oy, sx, sy = self.display
        x, y = (event.x - ox) / sx, (event.y - oy) / sy
        if not (0 <= x <= self.size[0] - 1 and 0 <= y <= self.size[1] - 1):
            return
        self.points.append([x, y])
        self.render()
        if self.mode == "manual" and len(self.points) == 4:
            try:
                self.set_plane(self.freeze, self.points)
            finally:
                self.cancel()
        elif self.mode == "check" and len(self.points) == 2:
            pts = self.cal.to_world(self.points)
            self.cancel()
            if np.any(pts < 0) or np.any(pts > [self.cal.width_mm, self.cal.height_mm]):
                raise ValueError("Hai đầu thước phải nằm trong vùng đo.")
            length = float(np.linalg.norm(pts[1] - pts[0]))
            good = abs(length - 100) <= 1
            point = len(self.checks) + 1
            midpoint = pts.mean(axis=0) / [self.cal.width_mm, self.cal.height_mm]
            targets = np.array([[0.5, 0.5], [0.2, 0.78], [0.8, 0.78], [0.2, 0.22], [0.8, 0.22]])
            nearest = int(np.argmin(np.linalg.norm(targets - midpoint, axis=1))) + 1
            if nearest != point:
                raise ValueError(f"Giữa đoạn thước ở gần P{nearest}. Hãy đặt lại tại P{point}.")
            entry = dict(
                position="P" + str(point), length_mm=length, endpoints=pts.tolist(), passed=good
            )
            if point == 1:
                self.check_folder = new_folder(self.out, "checks")
            folder = new_folder(self.check_folder, "P" + str(point))
            write_json(folder / "check.json", dict(entry, calibration_id=self.cal.calibration_id))
            save_image(folder / "raw.png", self.result["raw"])
            if good:
                self.checks.append(entry)
            self.status()
            self.msg.set(
                f"P{point} đo được {length:.2f} mm. "
                + (
                    "Đạt."
                    if good
                    else "Chưa đạt. Kiểm tra điểm chọn, cao độ và H trước khi thử lại."
                )
            )

    def finish_record(self):
        if self.recorder:
            record, self.recorder = self.recorder, None
            self.record_button.configure(text="Bắt đầu ghi CSV")
            record.close()
            self.msg.set(f"Đã lưu {record.frames} khung hình tại {record.folder}")

    def toggle_record(self):
        if self.recorder:
            self.finish_record()
            return
        self.raw()
        if not self.worker or not self.worker.is_alive() or self.freeze is not None:
            raise ValueError("Cần nguồn đang phát. Với ảnh tĩnh, dùng Lưu bộ ảnh.")
        self.recorder = Recording(
            self.out, self.session, self.identity, self.size, self.item[3], self.movie.get()
        )
        self.recorder.write(self.result)
        self.record_button.configure(text="Dừng ghi và lưu")
        self.msg.set("Đang ghi tại " + str(self.recorder.folder))

    def snapshot(self):
        self.raw()
        folder = new_folder(self.out, "sample")
        save_set(folder, self.result)
        if self.cal:
            self.cal.save(folder / "profile.json")
        self.msg.set("Đã lưu " + str(folder))

    def new_trials(self):
        self.trial_file = new_folder(self.out, "trials") / "trials.csv"
        trials.template(self.trial_file)
        self.next_trial()

    def resume(self):
        path = filedialog.askopenfilename(
            initialdir=self.out, filetypes=[("Thử nghiệm", "trials.csv")]
        )
        if path:
            trials.read(path)
            self.trial_file = Path(path)
            self.next_trial()

    def next_trial(self):
        if not self.trial_file:
            raise ValueError("Tạo hoặc mở đợt đo trước.")
        data = trials.read(self.trial_file)
        todo = [r for r in data if not r["detected"]]
        self.msg.set(str(self.trial_file))
        if not todo:
            self.trial_text.set(f"Đủ {trials.TOTAL} lượt. Xem báo cáo.")
            return None
        row = todo[0]
        angle = row["planned_angle"] + "°" if row["planned_angle"] else "Đặt lại"
        self.trial_text.set(
            f"{trials.TOTAL - len(todo)}/{trials.TOTAL}  •  {row['trial']}  •  {NAMES[row['shape']]}  •  {angle}"
        )
        return row

    def capture_trial(self):
        self.raw(True)
        if self.freeze is not None:
            raise ValueError("Hãy hoàn thành chọn điểm trước.")
        row = self.next_trial()
        if not row:
            return
        if not self.cal or self.cal.synthetic:
            raise ValueError("Cần H của nguồn thật.")
        if len(self.checks) != 5 and not messagebox.askyesno(
            "Chưa kiểm đủ chuẩn", "Bạn muốn ghi lượt thử khi chưa kiểm đủ 5 điểm?"
        ):
            return
        result = self.result
        line = ", ".join(
            str(x["label"] or x["status"]) for x in result["rows"] if x["status"] != "predicted"
        )
        key = {"CN": "L", "TR": "R", "TG": "a"}[row["shape"]]
        fields = ["size_ref", "x_ref", "y_ref"] + ([] if row["shape"] == "TR" else ["angle_ref"])
        caption = " / ".join(
            [key + " (mm)", "X", "Y"] + ([] if row["shape"] == "TR" else ["góc thực (°)"])
        )
        values = simpledialog.askstring(
            row["trial"],
            f"Đã chốt ảnh lúc nhấn nút. Phát hiện {line or 'bỏ sót'}.\nChuẩn {caption}. Tách bằng dấu cách.\nĐể trống để bổ sung sau. Hủy để bỏ ảnh này.",
            parent=self.root,
        )
        if values is None:
            return
        refs = {}
        if values.strip():
            parts = values.replace(",", ".").split()
            if len(parts) != len(fields):
                raise ValueError("Sai số lượng giá trị chuẩn.")
            refs = dict(zip(fields, map(float, parts)))
            if not np.isfinite(list(refs.values())).all() or refs["size_ref"] <= 0:
                raise ValueError("Giá trị chuẩn không hợp lệ.")
        done = trials.capture(self.trial_file, result, refs)
        write_json(
            self.trial_file.parent / done["trial"] / "conditions.json",
            dict(
                checks=self.checks,
                profile=self.cal.as_dict(),
                settings=vars(self.session.settings),
                thickness_mm=self.session.thickness,
                side_wall_removed=self.session.eye is not None,
            ),
        )
        self.next_trial()

    def summary(self):
        if not self.trial_file:
            raise ValueError("Chọn trials.csv trước.")
        info = trials.analyze(self.trial_file)
        lines = [f"Nhận đúng {info['correct']}/{info['completed']} lượt đã ghi."]
        for key, title in [
            ("size_mm", "Kích thước (mm)"),
            ("center_mm", "Tâm (mm)"),
            ("angle_deg", "Góc (°)"),
        ]:
            m = info["metrics"][key]
            value = f"{m['mean']:.3f}" if m["n"] else "chưa có chuẩn"
            lines.append(f"{title}   {value}   (n={m['n']})")
        lines.append(str(self.trial_file.parent / "summary.json"))
        messagebox.showinfo("Sai số trung bình", "\n".join(lines))
