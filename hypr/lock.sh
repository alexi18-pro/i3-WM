kk#!/usr/bin/env bash

# 1. Extraer colores de Pywal
bg=$(grep '@define-color background' "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')
fg=$(grep '@define-color foreground' "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')
sel=$(grep '@define-color color2'     "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')
err=$(grep '@define-color color1'     "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')

# 2. Forzar la fecha en español DESDE BASH (esto no falla)
# Ponemos la primera letra en mayúscula con 'sed' para que se vea mejor
export LC_TIME="es_VE.UTF-8"
FECHA_ES=$(date +"%A, %d de %B" | sed 's/./\U&/')
HORA_ES=$(date +"%I:%M %p")

# 3. Pequeño sleep para asegurar que el blur funcione
# Esto le da tiempo a Hyprland de procesar la captura
sleep 0.1

# 4. Ejecutar swaylock
swaylock \
  --screenshots \
  --clock \
  --indicator \
  --indicator-radius 100 \
  --indicator-thickness 7 \
  --effect-blur 7x5 \
  --effect-vignette 0.5:0.5 \
  --ring-color "$sel" \
  --key-hl-color "$fg" \
  --text-color "$fg" \
  --inside-color "${bg}bb" \
  --timestr "$HORA_ES" \
  --datestr "$FECHA_ES" \
  --line-color 00000000 \
  --separator-color 00000000 \
  --ring-ver-color "$sel" \
  --ring-wrong-color "$err" \
  --fade-in 0.2
