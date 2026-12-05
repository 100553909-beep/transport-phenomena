"""Analiza la trayectoria aproximada de una burbuja y genera sus graficas."""

import argparse
from pathlib import Path

import cv2
import numpy as np

import matplotlib.pyplot as plt
from matplotlib.patches import Circle


VIDEO_POR_DEFECTO = (
    Path.home()
    / "Downloads"
    / "9842afea-5f64-40b5-bc93-255d40e95cc5.mp4"
)
ESCALA_CM_POR_PIXEL = 0.08
INCERTIDUMBRE_ESCALA_CM_POR_PIXEL = 0.005
INCERTIDUMBRE_POSICION_PX = 0.5

# Muestreo real: se conservan niveles verticales distintos dentro del intervalo.
TIEMPOS_S = np.array([])
POSICIONES_CM = np.array([])
MIN_MUESTRAS = 8
MAX_MUESTRAS = 16

# Centro y radio aproximados de la burbuja en el fotograma de 1.8 s.
CENTRO_BURBUJA_PX = (136, 428)
RADIO_BURBUJA_PX = 4
INCERTIDUMBRE_RADIO_PX = 1.0
TIEMPO_FOTOGRAMA_S = 1.8
INCERTIDUMBRE_POSICION_CM = (
    np.sqrt(
        (INCERTIDUMBRE_POSICION_PX * ESCALA_CM_POR_PIXEL) ** 2
        + (RADIO_BURBUJA_PX * INCERTIDUMBRE_ESCALA_CM_POR_PIXEL) ** 2
    )
)

INCERTIDUMBRE_RADIO_CM = (
    np.sqrt(
        (INCERTIDUMBRE_RADIO_PX * ESCALA_CM_POR_PIXEL) ** 2
        + (RADIO_BURBUJA_PX * INCERTIDUMBRE_ESCALA_CM_POR_PIXEL) ** 2
    )
)


def medir_trayectoria(video: Path) -> tuple[np.ndarray, np.ndarray]:
    """Rastrea fotogramas reales y conserva posiciones verticales distintas."""
    captura = cv2.VideoCapture(str(video))
    if not captura.isOpened():
        raise RuntimeError(f"No se pudo abrir el video: {video}")

    captura.set(cv2.CAP_PROP_POS_MSEC, TIEMPO_FOTOGRAMA_S * 1000)
    correcto, fotograma_referencia = captura.read()
    if not correcto:
        captura.release()
        raise RuntimeError("No se pudo leer el fotograma de referencia.")

    cx, cy = CENTRO_BURBUJA_PX
    margen = 7
    plantilla = fotograma_referencia[
        cy - margen:cy + margen + 1,
        cx - margen:cx + margen + 1,
    ]

    fps = float(captura.get(cv2.CAP_PROP_FPS))
    captura.set(cv2.CAP_PROP_POS_MSEC, 1500)
    candidatos = []

    while True:
        correcto, fotograma = captura.read()
        if not correcto:
            break

        indice_fotograma = int(captura.get(cv2.CAP_PROP_POS_FRAMES)) - 1
        tiempo = indice_fotograma / fps
        if tiempo < 1.5:
            continue
        if tiempo > 2.1:
            break

        roi = fotograma[300:520, 120:155]
        coincidencias = cv2.matchTemplate(
            roi, plantilla, cv2.TM_CCOEFF_NORMED
        )
        _, confianza, _, mejor_posicion = cv2.minMaxLoc(coincidencias)
        if confianza <= 0.60:
            continue

        y_match = 300 + mejor_posicion[1] + plantilla.shape[0] / 2
        candidatos.append((tiempo, round(y_match, 1), confianza))

    captura.release()

    if len(candidatos) < MIN_MUESTRAS:
        raise RuntimeError(
            f"Solo se encontraron {len(candidatos)} muestras fiables; "
            f"se requieren al menos {MIN_MUESTRAS}."
        )

    # Conserva el nivel vertical mas alto de confianza por cada posicion distinta.
    candidatos_por_posicion = {}
    for tiempo, y_px, confianza in candidatos:
        anterior = candidatos_por_posicion.get(y_px)
        if anterior is None or confianza > anterior[2]:
            candidatos_por_posicion[y_px] = (tiempo, y_px, confianza)

    seleccion = sorted(candidatos_por_posicion.values(), key=lambda dato: dato[0])
    seleccion = seleccion[:MAX_MUESTRAS]

    tiempos = np.array([dato[0] for dato in seleccion], dtype=float)
    centros_y_px = np.array([dato[1] for dato in seleccion], dtype=float)
    y_referencia_px = float(np.max(centros_y_px))
    posiciones_cm = (y_referencia_px - centros_y_px) * ESCALA_CM_POR_PIXEL

    if tiempos.size < MIN_MUESTRAS:
        raise RuntimeError(
            f"Solo hay {tiempos.size} posiciones verticales distintas; "
            f"el minimo solicitado es {MIN_MUESTRAS}."
        )

    return tiempos, posiciones_cm


def guardar_fotograma(video: Path, destino: Path) -> None:
    """Guarda el fotograma elegido, con la burbuja marcada y ampliada."""
    captura = cv2.VideoCapture(str(video))
    if not captura.isOpened():
        raise RuntimeError(f"No se pudo abrir el video: {video}")

    captura.set(cv2.CAP_PROP_POS_MSEC, TIEMPO_FOTOGRAMA_S * 1000)
    correcto, fotograma = captura.read()
    captura.release()
    if not correcto:
        raise RuntimeError(
            f"No se pudo leer el fotograma de {TIEMPO_FOTOGRAMA_S:.1f} s."
        )

    imagen = cv2.cvtColor(fotograma, cv2.COLOR_BGR2RGB)
    alto, ancho = imagen.shape[:2]
    cx, cy = CENTRO_BURBUJA_PX
    if not (0 <= cx < ancho and 0 <= cy < alto):
        raise ValueError("Las coordenadas marcadas quedan fuera del fotograma.")

    fig, (ax_fotograma, ax_ampliacion) = plt.subplots(
        1, 2, figsize=(10, 7), gridspec_kw={"width_ratios": [1, 1]}
    )
    ax_fotograma.imshow(imagen)
    ax_fotograma.add_patch(
        Circle(
            (cx, cy),
            RADIO_BURBUJA_PX,
            fill=False,
            edgecolor="red",
            linewidth=1.5,
        )
    )
    ax_fotograma.annotate(
        "Burbuja seleccionada",
        xy=(cx, cy),
        xytext=(cx + 45, cy - 80),
        color="red",
        arrowprops={"arrowstyle": "->", "color": "red"},
    )
    ax_fotograma.set_title(f"Fotograma original ({TIEMPO_FOTOGRAMA_S:.1f} s)")
    ax_fotograma.axis("off")

    margen = 14
    x1, x2 = max(0, cx - margen), min(ancho, cx + margen)
    y1, y2 = max(0, cy - margen), min(alto, cy + margen)
    ax_ampliacion.imshow(
        imagen[y1:y2, x1:x2],
        interpolation="nearest",
    )
    ax_ampliacion.add_patch(
        Circle(
            (cx - x1, cy - y1),
            RADIO_BURBUJA_PX,
            fill=False,
            edgecolor="red",
            linewidth=1.5,
        )
    )
    ax_ampliacion.set_title("Detalle ampliado (píxeles originales)")
    ax_ampliacion.axis("off")

    fig.suptitle("Burbuja seleccionada; contorno estimado")
    fig.tight_layout()
    fig.savefig(destino, dpi=180, bbox_inches="tight")


def guardar_grafica_posicion(destino: Path) -> tuple[float, float, float]:
    """Ajusta una recta a la posición y guarda la gráfica."""
    pendiente, intercepto = np.polyfit(TIEMPOS_S, POSICIONES_CM, 1)
    ajuste = pendiente * TIEMPOS_S + intercepto
    suma_residuos = np.sum((POSICIONES_CM - ajuste) ** 2)
    suma_total = np.sum((POSICIONES_CM - POSICIONES_CM.mean()) ** 2)
    r_cuadrado = 1 - suma_residuos / suma_total

    tiempos_linea = np.linspace(TIEMPOS_S.min(), TIEMPOS_S.max(), 200)
    fig, ax = plt.subplots(figsize=(8, 5.2), layout="constrained")
    ax.errorbar(
        TIEMPOS_S,
        POSICIONES_CM,
        yerr=INCERTIDUMBRE_POSICION_CM,
        fmt="o",
        color="#1769aa",
        ecolor="#7ba9cc",
        capsize=3,
        label="Datos estimados (±0,16 cm)",
    )
    ax.plot(
        tiempos_linea,
        pendiente * tiempos_linea + intercepto,
        color="#d1495b",
        linewidth=2,
        label="Ajuste lineal",
    )
    ax.set_title("Posición vertical estimada de la burbuja")
    ax.set_xlabel("Tiempo, t (s)")
    ax.set_ylabel("Desplazamiento vertical, y (cm; positivo hacia arriba)")
    ax.grid(True, alpha=0.28)
    ax.legend(loc="upper left")
    ax.text(
        0.98,
        0.04,
        f"y = {pendiente:.2f} t {intercepto:+.2f}\n"
        f"R² = {r_cuadrado:.4f}\nPendiente = {pendiente:.2f} cm/s",
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        bbox={
            "boxstyle": "round,pad=0.4",
            "facecolor": "white",
            "alpha": 0.9,
            "edgecolor": "#bbbbbb",
        },
    )
    fig.savefig(destino, dpi=180)
    return float(pendiente), float(intercepto), float(r_cuadrado)


def guardar_grafica_velocidad(
    destino: Path, pendiente_global: float, intercepto_global: float
) -> tuple[np.ndarray, float, float, float]:
    """Grafica velocidades por intervalo y distingue pendiente global de terminal."""
    tiempos_medios = (TIEMPOS_S[:-1] + TIEMPOS_S[1:]) / 2
    velocidades = np.diff(POSICIONES_CM) / np.diff(TIEMPOS_S)
    # The final four intervals correspond to the final five position samples.
    velocidad_terminal = float(np.mean(velocidades[-4:]))
    residuos = POSICIONES_CM - (
        pendiente_global * TIEMPOS_S + intercepto_global
    )
    suma_cuadrados_tiempo = np.sum((TIEMPOS_S - TIEMPOS_S.mean()) ** 2)
    error_estandar_pendiente = float(
        np.sqrt(
            np.sum(residuos**2)
            / (len(TIEMPOS_S) - 2)
            / suma_cuadrados_tiempo
        )
    )
    # 95% two-sided Student-t critical value for five residual degrees of freedom.
    margen_ic95 = 2.571 * error_estandar_pendiente
    intervalos_s = np.diff(TIEMPOS_S)
    incertidumbre_tiempo_s = 0.5 / 30.0
    incertidumbre_velocidad = np.sqrt(
        (INCERTIDUMBRE_POSICION_CM / intervalos_s) ** 2
        + (INCERTIDUMBRE_POSICION_CM / intervalos_s) ** 2
        + (incertidumbre_tiempo_s * velocidades / intervalos_s) ** 2
    )

    fig, ax = plt.subplots(figsize=(8, 5.2), layout="constrained")
    ax.errorbar(
        tiempos_medios,
        velocidades,
        yerr=incertidumbre_velocidad,
        fmt="o",
        color="#1769aa",
        ecolor="#7ba9cc",
        capsize=4,
        markersize=7,
        label=(
            "Velocidad por intervalos "
            f"(incertidumbre media ±{np.mean(incertidumbre_velocidad):.2f} cm/s)"
        ),
    )
    ax.axhspan(
        pendiente_global - margen_ic95,
        pendiente_global + margen_ic95,
        color="#2a9d8f",
        alpha=0.15,
        label=f"IC 95% del ajuste global (±{margen_ic95:.2f} cm/s)",
    )
    ax.axhline(
        pendiente_global,
        color="#2a9d8f",
        linestyle=":",
        linewidth=2,
        label=f"Pendiente del ajuste global y(t): {pendiente_global:.2f} cm/s",
    )
    ax.axhline(
        velocidad_terminal,
        color="#d1495b",
        linestyle="--",
        linewidth=2,
        label=f"Media del tramo final (terminal tentativa): "
        f"{velocidad_terminal:.2f} cm/s",
    )
    ax.axvspan(
        tiempos_medios[-4] - 0.045,
        tiempos_medios[-1] + 0.045,
        color="#d1495b",
        alpha=0.08,
        label="Tramo final usado para estimar",
    )
    ax.set_title("Velocidad vertical estimada de la burbuja")
    ax.set_xlabel("Tiempo, t (s)")
    ax.set_ylabel("Velocidad vertical, v (cm/s; positiva hacia arriba)")
    ax.set_xticks(tiempos_medios)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="upper right", fontsize=9)
    ax.text(
        0.02,
        0.04,
        "La pendiente global resume todo el intervalo;\n"
        "la velocidad terminal se estima solo al final.\n"
        "IC estadístico: no incluye error sistemático de escala.\n"
        "Velocidad terminal aún no determinada con precisión.",
        transform=ax.transAxes,
        ha="left",
        va="bottom",
        fontsize=9,
        bbox={
            "boxstyle": "round,pad=0.4",
            "facecolor": "white",
            "alpha": 0.9,
            "edgecolor": "#bbbbbb",
        },
    )
    fig.savefig(destino, dpi=180)
    return (
        velocidades,
        velocidad_terminal,
        incertidumbre_velocidad,
        margen_ic95,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Genera fotograma, datos y gráficas de la burbuja."
    )
    parser.add_argument(
        "video",
        nargs="?",
        type=Path,
        default=VIDEO_POR_DEFECTO,
        help="Ruta al video MP4 (por defecto, el video de Downloads).",
    )
    args = parser.parse_args()
    if not args.video.is_file():
        parser.error(f"No existe el archivo de video: {args.video}")

    carpeta_salida = Path(__file__).resolve().parent
    global TIEMPOS_S, POSICIONES_CM
    TIEMPOS_S, POSICIONES_CM = medir_trayectoria(args.video)
    guardar_fotograma(args.video, carpeta_salida / "burbuja_seleccionada.png")
    pendiente, intercepto, r_cuadrado = guardar_grafica_posicion(
        carpeta_salida / "grafica_posicion_burbuja.png"
    )
    (
        velocidades,
        velocidad_terminal,
        incertidumbre_velocidad,
        margen_ic95,
    ) = (
        guardar_grafica_velocidad(
            carpeta_salida / "grafica_velocidad_burbuja.png",
            pendiente,
            intercepto,
        )
    )

    np.savetxt(
        carpeta_salida / "burbuja_posicion.csv",
        np.column_stack((TIEMPOS_S, POSICIONES_CM)),
        delimiter=",",
        header="tiempo_s,desplazamiento_cm",
        comments="",
        fmt="%.2f",
    )
    np.savetxt(
        carpeta_salida / "burbuja_velocidad.csv",
        np.column_stack(
            ((TIEMPOS_S[:-1] + TIEMPOS_S[1:]) / 2, velocidades)
        ),
        delimiter=",",
        header="tiempo_medio_s,velocidad_cm_s",
        comments="",
        fmt="%.2f",
    )

    print(f"Escala usada: {ESCALA_CM_POR_PIXEL:.2f} cm/pixel (provisional)")
    print(
        f"Radio medido: {RADIO_BURBUJA_PX * ESCALA_CM_POR_PIXEL:.2f} "
        f"± {INCERTIDUMBRE_RADIO_CM:.2f} cm "
        f"({RADIO_BURBUJA_PX:.1f} ± {INCERTIDUMBRE_RADIO_PX:.1f} px)"
    )
    print(
        f"Incertidumbre de posición por punto: "
        f"±{INCERTIDUMBRE_POSICION_CM:.3f} cm"
    )
    print(
        f"Muestras independientes usadas: {TIEMPOS_S.size}; "
        "una por posición vertical distinta."
    )
    print("\nPosición (y positiva hacia arriba):")
    print("tiempo (s) | desplazamiento (cm)")
    for tiempo, posicion in zip(TIEMPOS_S, POSICIONES_CM):
        print(f"{tiempo:10.1f} | {posicion:19.2f}")

    tiempos_medios = (TIEMPOS_S[:-1] + TIEMPOS_S[1:]) / 2
    print("\nVelocidad por intervalos:")
    print("tiempo medio (s) | velocidad (cm/s)")
    for tiempo, velocidad in zip(tiempos_medios, velocidades):
        print(f"{tiempo:16.2f} | {velocidad:16.2f}")

    print(
        f"\nAjuste de posición: y = {pendiente:.2f} t {intercepto:+.2f} cm"
        f" (R² = {r_cuadrado:.4f})"
    )
    print(
        f"Pendiente del ajuste global (promedio del tramo completo): "
        f"{pendiente:.2f} cm/s hacia arriba"
    )
    print(
        f"IC estadístico del 95% para la pendiente global: "
        f"{pendiente:.2f} ± {margen_ic95:.2f} cm/s"
    )
    print("El intervalo no incluye incertidumbre sistemática de calibración.")
    print(
        f"Velocidad terminal tentativa (promedio de los últimos cuatro "
        f"intervalos): {velocidad_terminal:.2f} cm/s hacia arriba"
    )
    print("Incertidumbre por intervalo (posición + tiempo + escala):")
    for tiempo, velocidad, incertidumbre in zip(
        tiempos_medios, velocidades, incertidumbre_velocidad
    ):
        print(f"  t medio {tiempo:.3f} s: v = {velocidad:.2f} ± {incertidumbre:.2f} cm/s")
    incertidumbre_terminal = float(
        np.std(velocidades[-4:], ddof=1) / np.sqrt(4)
    )
    print(
        f"Incertidumbre estadística de la velocidad terminal: "
        f"±{incertidumbre_terminal:.2f} cm/s"
    )
    print(f"Archivos generados en: {carpeta_salida}")
    print("Cierra las ventanas de las gráficas para terminar el programa.")
    plt.show()


if __name__ == "__main__":
    main()
