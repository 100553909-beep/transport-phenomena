# transport-phenomena

Proyecto para analizar el movimiento de burbujas en videos de experimentos de
fenómenos de transporte.

## Requisitos

Instala las dependencias dentro del entorno virtual del proyecto:

```bash
.venv/bin/python -m pip install -r requirements.txt
```

El archivo `requirements.txt` incluye las bibliotecas usadas por los scripts
de selección y análisis:

- `numpy`: cálculos, ajustes y procesamiento numérico.
- `matplotlib`: ventanas interactivas y gráficas.
- `opencv-python`: lectura de videos y detección de movimiento.
- `Pillow`: montaje y conversión de imágenes.

Ejecuta todos los comandos desde la raíz del repositorio.

## Scripts disponibles

### 1. Calibrar la escala del video

`calibrate_scale.py` muestra un fotograma para medir cuántos centímetros
corresponde a una cantidad de píxeles.

```bash
.venv/bin/python calibrate_scale.py
```

Se abre el fotograma de 12 s. Haz clic en dos marcas de la regla. Usa `Z` para
deshacer el último clic o `R` para reiniciar. Cierra la ventana y escribe en
la consola la distancia real entre las marcas en centímetros.

Puedes elegir otro video y fotograma, por ejemplo:

```bash
.venv/bin/python calibrate_scale.py "/ruta/al/video.mp4" --time 8
```

El programa calcula `escala = distancia_cm / distancia_pixeles` y permite
configurar posteriormente esa escala en los scripts de análisis.

### 2. Seleccionar ocho fotogramas de una burbuja en agua

[bueno /water analysis.py](/Users/usuario/Documents/GitHub/transport-phenomena/bueno%20/water%20analysis.py)
abre una ventana interactiva para seleccionar el centro de una burbuja en ocho
fotogramas sucesivos.

```bash
.venv/bin/python "bueno /water analysis.py" "/ruta/al/video.mp4"
```

Controles:

- Flecha izquierda/derecha: avanzar o retroceder entre fotogramas.
- Clic: marcar o reemplazar el centro de la burbuja.
- `Z`: deshacer el último punto.
- `R`: reiniciar la selección.
- `S`: guardar los ocho puntos.

Opcionalmente se puede indicar la escala y la carpeta de salida:

```bash
.venv/bin/python "bueno /water analysis.py" "/ruta/al/video.mp4" \
  --cm-per-pixel 0.056 \
  --output-dir "bueno "
```

Genera:

- `burbuja_8_fotogramas.csv`: posiciones en píxeles y centímetros.
- `burbuja_8_fotogramas.json`: video, FPS, escala y puntos seleccionados.

### 3. Analizar una burbuja en aceite

[bueno /oil analysis.py](/Users/usuario/Documents/GitHub/transport-phenomena/bueno%20/oil%20analysis.py)
detecta posibles trayectorias de burbujas, permite elegir una candidata y
calcula su posición, velocidad, radio y ajuste de movimiento.

```bash
.venv/bin/python "bueno /oil analysis.py"
```

Por defecto utiliza `glycerol .mp4`. Para abrir otro video, modifica la variable
`VIDEO_PATH` al principio del archivo o usa el selector de archivo que aparece
al ejecutar el programa.

Los resultados se guardan en `oil_analysis_output/`:

- `datos_posicion.csv`: tiempo, coordenadas, desplazamiento y coincidencia.
- `datos_velocidad.csv`: velocidades por intervalo e incertidumbres.
- `cinco_medidas_radio.csv`: cinco medidas del radio.
- `grafica_posicion_vs_tiempo.png`: posición frente al tiempo.
- `grafica_velocidad_vs_tiempo.png`: velocidad frente al tiempo.
- `resultados.json`: parámetros, ajustes e incertidumbres calculadas.

### 4. Analizar la burbuja de glicerina

[Burbuja gly.py](/Users/usuario/Documents/GitHub/transport-phenomena/Burbuja%20gly.py)
rastrea una burbuja entre 1.5 y 2.1 s y genera gráficas de posición y velocidad.

```bash
.venv/bin/python "Burbuja gly.py"
```

También puede indicarse otro video:

```bash
.venv/bin/python "Burbuja gly.py" "/ruta/al/video.mp4"
```

Los resultados se crean en la raíz del proyecto:

- `burbuja_seleccionada.png`: fotograma seleccionado y detalle ampliado.
- `grafica_posicion_burbuja.png`: posición vertical frente al tiempo.
- `grafica_velocidad_burbuja.png`: velocidad vertical frente al tiempo.
- `burbuja_posicion.csv`: tiempo y desplazamiento vertical.
- `burbuja_velocidad.csv`: tiempo medio y velocidad por intervalos.

Antes de usar este script con otro video, revisa y ajusta si es necesario la
escala `ESCALA_CM_POR_PIXEL`, el centro de referencia
`CENTRO_BURBUJA_PX` y el intervalo de tiempo utilizados al principio del archivo.
