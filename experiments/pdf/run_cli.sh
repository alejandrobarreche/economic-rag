#!/usr/bin/env bash
# Marker y MinerU sobre las muestras, un proceso por archivo (incluye la carga de modelos).
# Uso: bash experiments/pdf/run_cli.sh marker|mineru
# Requiere los entornos de prueba exp-marker (marker-pdf 2.2.1) y exp-mineru (mineru[core] 2.7.6, solo local).
set -euo pipefail
tool="$1"
root="$(cd "$(dirname "$0")/../.." && pwd)"
base="$root/revision/pdf-experimento"
out="$base/$tool"; mkdir -p "$out"
# Calentamiento sin cronometrar: descarga y carga los modelos la primera vez
if [ "$tool" = marker ]; then
  conda run -n exp-marker marker_single "$base/calentamiento.pdf" --output_dir "$out/warmup" --output_format markdown >"$out/warmup.log" 2>&1
else
  conda run -n exp-mineru mineru -p "$base/calentamiento.pdf" -o "$out/warmup" -b pipeline >"$out/warmup.log" 2>&1
fi
echo "{" > "$out/tiempos.json"
for pdf in "$base"/muestras/*.pdf; do
  name="$(basename "$pdf" .pdf)"
  t0=$(python3 -c 'import time; print(time.time())')
  if [ "$tool" = marker ]; then
    conda run -n exp-marker marker_single "$pdf" --output_dir "$out/raw" --output_format markdown >"$out/$name.log" 2>&1
  else
    conda run -n exp-mineru mineru -p "$pdf" -o "$out/raw" -b pipeline >"$out/$name.log" 2>&1
  fi
  t=$(python3 -c "import time; print(round(time.time()-$t0,1))")
  echo "  \"$name\": $t," >> "$out/tiempos.json"
  echo "$name $t s"
done
echo "  \"_fin\": 0" >> "$out/tiempos.json"; echo "}" >> "$out/tiempos.json"
# Copia el Markdown principal de cada caso a $out/<caso>.md
for pdf in "$base"/muestras/*.pdf; do
  name="$(basename "$pdf" .pdf)"
  md=$(find "$out/raw" -path "*$name*" -name "*.md" | head -1)
  [ -n "$md" ] && cp "$md" "$out/$name.md"
done
