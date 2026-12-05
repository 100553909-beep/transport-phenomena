"""Oil bubble trajectory analysis with interactive candidate selection.

Set VIDEO_PATH at the top to a default video. The GUI also lets you load a
new video and displays candidate bubbles before generating the final analysis.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import tkinter as tk
from tkinter import filedialog, messagebox

import cv2
import matplotlib.pyplot as plt
import numpy as np


# Change this variable to make another video the default.
VIDEO_PATH = "glycerol .mp4"

PIXELS_PER_CM = 27.0
CM_PER_PIXEL = 1.0 / PIXELS_PER_CM
POSITION_ERROR_PX = 0.5
TIME_ERROR_S = 0.5 / 30.0
SAMPLES = 10
RADIUS_SAMPLES = 5


@dataclass
class Candidate:
    label: str
    points: list[tuple[int, float, float, float]]

    @property
    def start_frame(self) -> int:
        return self.points[0][0]

    @property
    def end_frame(self) -> int:
        return self.points[-1][0]

    @property
    def mean_radius(self) -> float:
        return float(np.mean([point[3] for point in self.points]))

    @property
    def duration(self) -> float:
        return len({point[0] for point in self.points})


class BubbleAnalysis:
    def __init__(self, video_path: str) -> None:
        self.video_path = Path(video_path)
        self.cap = cv2.VideoCapture(str(self.video_path))
        if not self.cap.isOpened():
            raise RuntimeError(f"No se pudo abrir el video: {self.video_path}")

        self.fps = float(self.cap.get(cv2.CAP_PROP_FPS))
        self.frame_count = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.duration = self.frame_count / self.fps

    def read_frame(self, frame_index: int) -> np.ndarray:
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        ok, frame = self.cap.read()
        if not ok:
            raise RuntimeError(f"No se pudo leer el fotograma {frame_index}")
        return frame

    def detect_candidates(self, limit: int = 8) -> list[Candidate]:
        """Detect small, circular objects and form continuous trajectories."""
        detections: list[tuple[int, float, float, float]] = []
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

        for frame_index in range(self.frame_count):
            ok, frame = self.cap.read()
            if not ok:
                break

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            roi_y1, roi_y2 = 220, min(self.height, 520)
            roi_x1, roi_x2 = 90, min(self.width, 180)
            roi = cv2.GaussianBlur(gray[roi_y1:roi_y2, roi_x1:roi_x2], (5, 5), 1)
            circles = cv2.HoughCircles(
                roi,
                cv2.HOUGH_GRADIENT,
                dp=1,
                minDist=7,
                param1=90,
                param2=9,
                minRadius=2,
                maxRadius=8,
            )

            if circles is not None:
                for cx, cy, radius in circles[0]:
                    detections.append(
                        (
                            frame_index,
                            float(roi_x1 + cx),
                            float(roi_y1 + cy),
                            float(radius),
                        )
                    )

        active: list[dict] = []
        finished: list[dict] = []

        by_frame: dict[int, list[tuple[float, float, float]]] = {}
        for frame_index, x, y, radius in detections:
            by_frame.setdefault(frame_index, []).append((x, y, radius))

        for frame_index in range(self.frame_count):
            current = by_frame.get(frame_index, [])
            used: set[int] = set()

            for track in active:
                if frame_index - track["last_frame"] > 3:
                    track["active"] = False

            active_tracks = [track for track in active if track["active"]]

            for x, y, radius in current:
                match_index = None
                match_distance = 18.0

                for track_index, track in enumerate(active_tracks):
                    lx, ly = track["points"][-1][1], track["points"][-1][2]
                    distance = float(np.hypot(x - lx, y - ly))
                    if distance < match_distance:
                        match_distance = distance
                        match_index = track_index

                if match_index is not None:
                    track = active_tracks[match_index]
                    track["points"].append((frame_index, x, y, radius))
                    track["last_frame"] = frame_index
                    track["active"] = True
                    used.add(match_index)
                else:
                    active_tracks.append(
                        {
                            "points": [(frame_index, x, y, radius)],
                            "last_frame": frame_index,
                            "active": True,
                        }
                    )

            active = active_tracks

        finished = [track for track in active if len(track["points"]) >= 8]

        candidates: list[Candidate] = []
        for track in finished:
            points = track["points"]
            span_frames = points[-1][0] - points[0][0] + 1
            if span_frames < int(1.0 * self.fps):
                continue

            xs = np.array([point[1] for point in points])
            ys = np.array([point[2] for point in points])
            radii = np.array([point[3] for point in points])
            movement = float(np.hypot(xs[-1] - xs[0], ys[-1] - ys[0]))

            # Prefer small bubbles, long visibility, and meaningful movement.
            rank = (
                span_frames * 2.0
                + len(points) * 0.02
                + movement * 0.08
                - float(np.mean(radii)) * 2.0
            )
            points.sort(key=lambda point: point[0])
            candidates.append(Candidate("", points))

        candidates.sort(
            key=lambda candidate: (
                candidate.end_frame - candidate.start_frame,
                len(candidate.points),
            ),
            reverse=True,
        )

        # Remove candidates with almost identical first/last coordinates.
        unique: list[Candidate] = []
        for candidate in candidates:
            first = candidate.points[0]
            last = candidate.points[-1]
            duplicate = False
            for kept in unique:
                kf = kept.points[0]
                kl = kept.points[-1]
                if np.hypot(first[1] - kf[1], first[2] - kf[2]) < 18:
                    duplicate = True
                    break
                if np.hypot(last[1] - kl[1], last[2] - kl[2]) < 18:
                    duplicate = True
                    break
            if not duplicate:
                candidate.label = chr(65 + len(unique))
                unique.append(candidate)
            if len(unique) >= limit:
                break

        return unique

    def candidate_montage(self, candidates: list[Candidate]) -> np.ndarray:
        cards: list[np.ndarray] = []
        target_height = 220

        for candidate in candidates:
            points = candidate.points
            sample_indices = np.linspace(0, len(points) - 1, 6).astype(int)
            row: list[np.ndarray] = []

            for point_index in sample_indices:
                frame_index, cx, cy, radius = points[int(point_index)]
                frame = self.read_frame(frame_index)
                cx, cy = int(round(cx)), int(round(cy))
                margin = 38
                x1, x2 = max(0, cx - margin), min(self.width, cx + margin)
                y1, y2 = max(0, cy - margin), min(self.height, cy + margin)
                crop = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2RGB)
                crop = cv2.resize(crop, (220, target_height), interpolation=cv2.INTER_NEAREST)
                bgr_crop = cv2.cvtColor(crop, cv2.COLOR_RGB2BGR)
                cv2.putText(
                    bgr_crop,
                    f"{candidate.label} {frame_index / self.fps:.2f}s",
                    (8, 24),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (40, 40, 220),
                    2,
                    cv2.LINE_AA,
                )
                crop = cv2.cvtColor(bgr_crop, cv2.COLOR_BGR2RGB)
                row.append(crop)

            card = np.hstack(row)
            cards.append(card)

        return np.vstack(cards)

    def close(self) -> None:
        self.cap.release()


class CandidatePicker:
    def __init__(self, parent: tk.Tk, montage: np.ndarray, candidates: list[Candidate]) -> None:
        self.parent = parent
        self.candidates = candidates
        self.selected: Candidate | None = None
        self.window = tk.Toplevel(parent)
        self.window.title("Seleccionar burbuja candidata")

        tk.Label(
            self.window,
            text="Haz clic en una fila para seleccionar esa burbuja candidata.",
            font=("Helvetica", 13, "bold"),
        ).pack(padx=12, pady=(12, 6))

        rgb = cv2.resize(montage, None, fx=0.75, fy=0.75, interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(rgb, cv2.COLOR_BGR2RGB)

        import io
        from PIL import Image, ImageTk

        image = Image.fromarray(rgb)
        self.photo = ImageTk.PhotoImage(image)
        self.canvas = tk.Canvas(self.window, width=image.width, height=image.height)
        self.canvas.pack(padx=12, pady=6)
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)

        card_height = image.height / max(1, len(candidates))
        for index, candidate in enumerate(candidates):
            duration = (candidate.end_frame - candidate.start_frame) / 30.0
            self.canvas.create_rectangle(
                4,
                index * card_height + 3,
                image.width - 4,
                (index + 1) * card_height - 3,
                outline="#1769aa",
                width=3,
            )
            span = (
                candidate.end_frame - candidate.start_frame
            ) / 30.0
            self.canvas.create_text(
                118,
                index * card_height + 14,
                text=(
                    f"{candidate.label} - duracion {span:.2f} s - "
                    f"radio medio {candidate.mean_radius:.1f} px"
                ),
                anchor="w",
                fill="#c93636",
                font=("Helvetica", 11, "bold"),
            )

        self.canvas.bind("<Button-1>", self.pick)

        tk.Button(
            self.window,
            text="Confirmar seleccion",
            command=self.confirm,
            font=("Helvetica", 12),
        ).pack(pady=(6, 12))

    def pick(self, event: tk.Event) -> None:
        card_height = self.canvas.winfo_height() / max(1, len(self.candidates))
        index = int(event.y // card_height)
        if 0 <= index < len(self.candidates):
            self.selected = self.candidates[index]
            self.canvas.create_rectangle(
                0,
                index * card_height,
                self.canvas.winfo_width(),
                (index + 1) * card_height,
                outline="#d1495b",
                width=5,
            )

    def confirm(self) -> None:
        if self.selected is None:
            messagebox.showwarning("Seleccion requerida", "Haz clic en una fila candidata.")
            return
        self.window.destroy()


def choose_candidate(video_path: str) -> tuple[BubbleAnalysis, Candidate]:
    analysis = BubbleAnalysis(video_path)
    candidates = analysis.detect_candidates(limit=8)
    if not candidates:
        analysis.close()
        raise RuntimeError("No se encontraron candidatas suficientemente largas.")

    root = tk.Tk()
    root.withdraw()
    montage = analysis.candidate_montage(candidates)
    picker = CandidatePicker(root, montage, candidates)
    root.wait_window(picker.window)

    if picker.selected is None:
        analysis.close()
        root.destroy()
        raise RuntimeError("No se selecciono una burbuja candidata.")

    candidate = picker.selected
    root.destroy()
    return analysis, candidate


def template_track(analysis: BubbleAnalysis, candidate: Candidate) -> tuple[np.ndarray, np.ndarray]:
    """Refine candidate trajectory between first and last detection."""
    reference_frame = analysis.read_frame(candidate.start_frame)
    cx, cy, _ = candidate.points[0][1:]
    margin = 12
    cx, cy = int(round(cx)), int(round(cy))
    template = reference_frame[
        max(0, cy - margin):cy + margin + 1,
        max(0, cx - margin):cx + margin + 1,
    ]

    times = np.linspace(
        candidate.start_frame / analysis.fps,
        candidate.end_frame / analysis.fps,
        SAMPLES,
    )
    positions: list[tuple[float, float, float, float]] = []

    start_x = candidate.points[0][1]
    start_y = candidate.points[0][2]
    end_x = candidate.points[-1][1]
    end_y = candidate.points[-1][2]

    for time_s in times:
        fraction = (time_s - times[0]) / (times[-1] - times[0])
        predicted_x = start_x + fraction * (end_x - start_x)
        predicted_y = start_y + fraction * (end_y - start_y)

        frame_index = int(round(time_s * analysis.fps))
        frame = analysis.read_frame(frame_index)
        x1 = max(0, int(round(predicted_x)) - 28)
        x2 = min(analysis.width, int(round(predicted_x)) + 29)
        y1 = max(0, int(round(predicted_y)) - 28)
        y2 = min(analysis.height, int(round(predicted_y)) + 29)
        roi = frame[y1:y2, x1:x2]

        if roi.shape[0] >= template.shape[0] and roi.shape[1] >= template.shape[1]:
            result = cv2.matchTemplate(roi, template, cv2.TM_CCOEFF_NORMED)
            _, confidence, _, location = cv2.minMaxLoc(result)
            cx_match = x1 + location[0] + template.shape[1] / 2
            cy_match = y1 + location[1] + template.shape[0] / 2

            if confidence >= 0.50 and abs(cx_match - predicted_x) <= 15:
                predicted_x, predicted_y = cx_match, cy_match

        positions.append((float(time_s), float(predicted_x), float(predicted_y), float(confidence)))

    array = np.array(positions)
    return array[:, :3], array[:, 3]


def measure_radius(analysis: BubbleAnalysis, track: np.ndarray) -> tuple[float, float, np.ndarray]:
    """Measure five radial edge distances at separated positions."""
    indices = np.linspace(0, len(track) - 1, RADIUS_SAMPLES).astype(int)
    radii: list[float] = []

    for index in indices:
        time_s, cx, cy = track[index]
        frame = analysis.read_frame(int(round(time_s * analysis.fps)))
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (3, 3), 0)
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        magnitude = cv2.magnitude(gx, gy)

        radial: list[float] = []
        for angle in np.linspace(0, 2 * np.pi, 72, endpoint=False):
            edge_candidates: list[tuple[float, float]] = []
            for radius in np.arange(2.0, 11.0, 0.25):
                x = int(round(cx + radius * np.cos(angle)))
                y = int(round(cy + radius * np.sin(angle)))
                if 0 <= x < analysis.width and 0 <= y < analysis.height:
                    edge_candidates.append((float(magnitude[y, x]), radius))
            if edge_candidates:
                radial.append(max(edge_candidates, key=lambda item: item[0])[1])

        radii.append(float(np.median(radial)) if radial else 0.0)

    radii_array = np.asarray(radii)
    radius_mean_px = float(radii_array.mean())
    radius_std_px = float(radii_array.std(ddof=1))
    radius_sem_px = radius_std_px / np.sqrt(len(radii_array))
    margin95_px = 2.776 * radius_sem_px

    return radius_mean_px, margin95_px, radii_array


def uncertainties_and_fit(times: np.ndarray, positions: np.ndarray) -> dict:
    position_error_cm = POSITION_ERROR_PX * CM_PER_PIXEL

    slope, intercept = np.polyfit(times, positions, 1)
    fitted = slope * times + intercept
    residual = positions - fitted

    r2 = 1.0 - np.sum(residual ** 2) / np.sum((positions - positions.mean()) ** 2)
    n = len(times)
    sxx = np.sum((times - times.mean()) ** 2)
    residual_se = np.sqrt(np.sum(residual ** 2) / (n - 2) / sxx)

    rng = np.random.default_rng(20261204)
    slopes = []
    time_error = 0.5 / 30.0
    for _ in range(20000):
        perturbed_times = times + rng.uniform(-time_error, time_error, n)
        perturbed_positions = positions + rng.uniform(-position_error_cm, position_error_cm, n)
        perturbed_slope, _ = np.polyfit(perturbed_times, perturbed_positions, 1)
        slopes.append(perturbed_slope)

    measurement_se = float(np.std(slopes, ddof=1))
    slope_error = float(np.sqrt(residual_se ** 2 + measurement_se ** 2))
    slope_margin95 = 2.306 * slope_error

    dt = np.diff(times)
    dy = np.diff(positions)
    velocities = dy / dt
    velocity_times = (times[:-1] + times[1:]) / 2

    velocity_error = np.sqrt(
        (position_error_cm / dt) ** 2
        + (position_error_cm / dt) ** 2
        + (time_error * velocities / dt) ** 2
    )

    if len(velocities) >= 4:
        terminal_velocity = float(np.mean(velocities[-4:]))
        terminal_error = float(np.sqrt(np.sum(velocity_error[-4:] ** 2)) / 4)
    else:
        terminal_velocity = float(velocities[-1])
        terminal_error = float(velocity_error[-1])

    return {
        "slope": float(slope),
        "intercept": float(intercept),
        "r2": float(r2),
        "slope_error": slope_error,
        "slope_margin95": float(slope_margin95),
        "time_error": float(time_error),
        "time_margin95": float(2.306 * time_error),
        "position_error": float(position_error_cm),
        "velocity_times": velocity_times,
        "velocities": velocities,
        "velocity_error": velocity_error,
        "terminal_velocity": terminal_velocity,
        "terminal_error": terminal_error,
    }


def save_outputs(output_dir: Path, analysis: BubbleAnalysis, candidate: Candidate,
                 track: np.ndarray, confidence: np.ndarray,
                 radius_mean_px: float, radius_margin_px: float,
                 radii_px: np.ndarray, fit: dict) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    times = track[:, 0]
    xs = track[:, 1]
    ys = track[:, 2]
    positions = (ys[0] - ys) * CM_PER_PIXEL

    np.savetxt(
        output_dir / "datos_posicion.csv",
        np.column_stack((times, xs, ys, positions, confidence)),
        delimiter=",",
        header="tiempo_s,x_px,y_px,desplazamiento_cm_positivo_arriba,coincidencia",
        comments="",
        fmt="%.6f",
    )

    np.savetxt(
        output_dir / "datos_velocidad.csv",
        np.column_stack((
            fit["velocity_times"],
            fit["velocities"],
            fit["velocity_error"],
        )),
        delimiter=",",
        header="tiempo_medio_s,velocidad_cm_s,error_cm_s",
        comments="",
        fmt="%.6f",
    )

    np.savetxt(
        output_dir / "cinco_medidas_radio.csv",
        np.column_stack((radii_px, radii_px * CM_PER_PIXEL)),
        delimiter=",",
        header="radio_px,radio_cm",
        comments="",
        fmt="%.6f",
    )

    fig, ax = plt.subplots(figsize=(9, 5.5), layout="constrained")
    ax.errorbar(
        times,
        positions,
        xerr=fit["time_error"],
        yerr=fit["position_error"],
        fmt="o",
        color="#1769aa",
        ecolor="#7ba9cc",
        capsize=4,
        label="Posicion medido",
    )
    fitted = fit["slope"] * times + fit["intercept"]
    ax.plot(times, fitted, color="#d1495b", linewidth=2,
            label=f"Ajuste: y={fit['slope']:.3f}t{fit['intercept']:+.3f}")
    ax.set_title("Posicion vertical versus tiempo")
    ax.set_xlabel("Tiempo, t (s)")
    ax.set_ylabel("Desplazamiento vertical hacia arriba (cm)")
    ax.grid(True, alpha=0.28)
    ax.legend()
    ax.text(
        0.03,
        0.96,
        f"Pendiente = {fit['slope']:.3f} +/- {fit['slope_error']:.3f} cm/s\nR2 = {fit['r2']:.4f}",
        transform=ax.transAxes,
        va="top",
        bbox={"boxstyle": "round,pad=0.4", "facecolor": "white", "edgecolor": "#bbbbbb"},
    )
    fig.savefig(output_dir / "grafica_posicion_vs_tiempo.png", dpi=180, bbox_inches="tight")

    fig, ax = plt.subplots(figsize=(9, 5.5), layout="constrained")
    ax.errorbar(
        fit["velocity_times"],
        fit["velocities"],
        yerr=fit["velocity_error"],
        fmt="o",
        color="#1769aa",
        ecolor="#7ba9cc",
        capsize=4,
        label="Velocidad por intervalos",
    )
    ax.plot(fit["velocity_times"], fit["velocities"], color="#d1495b", linewidth=1.8)
    ax.axhline(
        fit["terminal_velocity"],
        color="#2a9d8f",
        linestyle="--",
        linewidth=2,
        label=(
            "Velocidad terminal = "
            f"{fit['terminal_velocity']:.3f} +/- {fit['terminal_error']:.3f} cm/s"
        ),
    )
    ax.set_title("Velocidad vertical versus tiempo")
    ax.set_xlabel("Tiempo medio del intervalo, t (s)")
    ax.set_ylabel("Velocidad hacia arriba (cm/s)")
    ax.grid(True, alpha=0.28)
    ax.legend()
    fig.savefig(output_dir / "grafica_velocidad_vs_tiempo.png", dpi=180, bbox_inches="tight")

    report = {
        "video": str(analysis.video_path),
        "fps": analysis.fps,
        "candidate": candidate.label,
        "start_s": float(times[0]),
        "end_s": float(times[-1]),
        "position_slope_cm_s": fit["slope"],
        "position_slope_error_cm_s": fit["slope_error"],
        "position_slope_margin95_cm_s": fit["slope_margin95"],
        "r_squared": fit["r2"],
        "time_error_s": fit["time_error"],
        "time_margin95_s": fit["time_margin95"],
        "position_error_cm": fit["position_error"],
        "terminal_velocity_cm_s": fit["terminal_velocity"],
        "terminal_velocity_error_cm_s": fit["terminal_error"],
        "radius_mean_px": radius_mean_px,
        "radius_mean_cm": radius_mean_px * CM_PER_PIXEL,
        "radius_margin95_px": radius_margin_px,
        "radius_margin95_cm": radius_margin_px * CM_PER_PIXEL,
        "radius_measurements_px": radii_px.tolist(),
    }

    (output_dir / "resultados.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def run_program(video_path: str) -> None:
    analysis, candidate = choose_candidate(video_path)
    try:
        track, confidence = template_track(analysis, candidate)
        radius_mean_px, radius_margin_px, radii_px = measure_radius(analysis, track)
        positions = (track[:, 2][0] - track[:, 2]) * CM_PER_PIXEL
        fit = uncertainties_and_fit(track[:, 0], positions)

        output_dir = Path("oil_analysis_output")
        save_outputs(output_dir, analysis, candidate, track, confidence,
                    radius_mean_px, radius_margin_px, radii_px, fit)

        print("Archivo de resultados:", output_dir / "resultados.json")
        print(json.dumps({
            "candidate": candidate.label,
            "duration_s": (candidate.end_frame - candidate.start_frame) / analysis.fps,
            "radius_cm": radius_mean_px * CM_PER_PIXEL,
            "radius_margin95_cm": radius_margin_px * CM_PER_PIXEL,
            "velocity_terminal_cm_s": fit["terminal_velocity"],
            "velocity_terminal_error_cm_s": fit["terminal_error"],
        }, indent=2, ensure_ascii=False))

        plt.show()
    finally:
        analysis.close()


if __name__ == "__main__":
    video_path = ""
    root = tk.Tk()
    root.withdraw()

    if Path(VIDEO_PATH).is_file():
        use_default = messagebox.askyesnocancel(
            "Elegir video",
            f"¿Usar el video definido en VIDEO_PATH?\n\n{VIDEO_PATH}\n\n"
            "Pulsa No para cargar otro video.",
        )
        if use_default is True:
            video_path = VIDEO_PATH
        elif use_default is False:
            video_path = filedialog.askopenfilename(
                title="Seleccionar video",
                filetypes=[("Video", "*.mp4 *.mov *.avi *.mkv"), ("Todos", "*")],
            )
    else:
        video_path = filedialog.askopenfilename(
            title="Seleccionar video",
            filetypes=[("Video", "*.mp4 *.mov *.avi *.mkv"), ("Todos", "*")],
        )

    root.destroy()
    if video_path:
        run_program(video_path)
