"""Select and save the center of a bubble in eight consecutive frames."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2
import matplotlib.pyplot as plt


DEFAULT_VIDEO = "/Users/usuario/Desktop/transporte/Agua.mp4"
CM_PER_PIXEL = 17.0 / 303.367


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Recorre fotogramas y selecciona el centro de una burbuja."
    )
    parser.add_argument("video", nargs="?", default=DEFAULT_VIDEO)
    parser.add_argument(
        "--cm-per-pixel",
        type=float,
        default=CM_PER_PIXEL,
        help="Escala vertical calibrada; por defecto usa la calibracion actual.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Carpeta donde se guardaran CSV y JSON.",
    )
    return parser.parse_args()


def save_points(
    output_dir: Path,
    video_path: Path,
    fps: float,
    cm_per_pixel: float,
    frame_height: int,
    points: list[dict],
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "burbuja_8_fotogramas.csv"
    json_path = output_dir / "burbuja_8_fotogramas.json"

    fieldnames = [
        "frame",
        "time_s",
        "x_pixel",
        "y_pixel",
        "x_cm",
        "y_cm_desde_arriba",
        "y_cm_desde_abajo",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(points)

    payload = {
        "video": str(video_path),
        "fps": fps,
        "cm_per_pixel": cm_per_pixel,
        "frame_height": frame_height,
        "points": points,
    }
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return csv_path, json_path


def main() -> None:
    args = parse_args()
    video_path = Path(args.video).expanduser()
    if not video_path.is_file():
        raise FileNotFoundError(f"No existe el video: {video_path}")
    if args.cm_per_pixel <= 0:
        raise ValueError("cm-per-pixel debe ser mayor que cero")

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"No se pudo abrir el video: {video_path}")

    fps = float(cap.get(cv2.CAP_PROP_FPS))
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    if fps <= 0 or frame_count <= 0:
        cap.release()
        raise RuntimeError("No se pudo obtener FPS o el numero de fotogramas")

    state = {"frame": 0, "points": []}

    def read_frame(frame_index: int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(f"No se pudo leer el fotograma {frame_index}")
        return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    fig, ax = plt.subplots(figsize=(7, 11))
    fig.canvas.manager.set_window_title("Seleccionar burbuja - 8 fotogramas")
    frame = read_frame(state["frame"])
    image_artist = ax.imshow(frame)
    ax.set_axis_on()
    ax.set_title(
        "Flechas izquierda/derecha: navegar | Clic: marcar centro\n"
        "Z: deshacer | R: reiniciar | S: guardar"
    )
    marker_artist, = ax.plot([], [], "ro", markersize=7, markerfacecolor="none", linewidth=2)

    def draw() -> None:
        frame_index = state["frame"]
        image_artist.set_data(read_frame(frame_index))
        selected = [
            point
            for point in state["points"]
            if point["frame"] == frame_index
        ]
        if selected:
            marker_artist.set_data([selected[-1]["x_pixel"]], [selected[-1]["y_pixel"]])
        else:
            marker_artist.set_data([], [])

        ax.set_title(
            f"Fotograma {frame_index + 1}/{frame_count} | "
            f"{frame_index / fps:.3f} s | "
            f"puntos: {len(state['points'])}/8\n"
            "Flechas: navegar | Clic: marcar | Z: deshacer | R: reiniciar | S: guardar"
        )
        fig.canvas.draw_idle()

    def on_key(event) -> None:
        if event.key == "left":
            state["frame"] = max(0, state["frame"] - 1)
            draw()
        elif event.key == "right":
            state["frame"] = min(frame_count - 1, state["frame"] + 1)
            draw()
        elif event.key.lower() == "z":
            if state["points"]:
                removed = state["points"].pop()
                state["frame"] = removed["frame"]
                print(f"Deshecho punto del fotograma {removed['frame']}")
                draw()
        elif event.key.lower() == "r":
            state["frame"] = 0
            state["points"].clear()
            print("Seleccion reiniciada")
            draw()
        elif event.key.lower() == "s":
            if len(state["points"]) != 8:
                print(f"Aun faltan {8 - len(state['points'])} puntos")
                return
            state["points"].sort(key=lambda point: point["frame"])
            csv_path, json_path = save_points(
                args.output_dir,
                video_path,
                fps,
                args.cm_per_pixel,
                frame_height,
                state["points"],
            )
            print(f"Guardado: {csv_path}")
            print(f"Guardado: {json_path}")

    def on_click(event) -> None:
        if event.inaxes != ax or event.xdata is None or event.ydata is None:
            return

        frame_index = state["frame"]
        x_pixel = float(event.xdata)
        y_pixel = float(event.ydata)
        point = {
            "frame": frame_index,
            "time_s": frame_index / fps,
            "x_pixel": x_pixel,
            "y_pixel": y_pixel,
            "x_cm": x_pixel * args.cm_per_pixel,
            "y_cm_desde_arriba": y_pixel * args.cm_per_pixel,
            "y_cm_desde_abajo": (frame_height - y_pixel) * args.cm_per_pixel,
        }

        existing_index = next(
            (
                index
                for index, existing in enumerate(state["points"])
                if existing["frame"] == frame_index
            ),
            None,
        )
        if existing_index is not None:
            state["points"][existing_index] = point
            print(
                f"Punto reemplazado en fotograma {frame_index} "
                f"({frame_index / fps:.3f} s)"
            )
        else:
            if len(state["points"]) >= 8:
                print("Ya hay 8 puntos. Pulsa Z para deshacer o S para guardar.")
                return
            state["points"].append(point)
            print(
                f"Punto {len(state['points'])}/8 agregado en fotograma "
                f"{frame_index} ({frame_index / fps:.3f} s)"
            )

            if len(state["points"]) < 8 and frame_index < frame_count - 1:
                state["frame"] = frame_index + 1
        draw()

        if len(state["points"]) == 8:
            print("8 puntos completos. Pulsa S para guardar.")

    fig.canvas.mpl_connect("key_press_event", on_key)
    fig.canvas.mpl_connect("button_press_event", on_click)
    draw()
    plt.show()
    cap.release()


if __name__ == "__main__":
    main()
