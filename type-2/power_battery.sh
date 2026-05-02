#!/usr/bin/env bash

# Directorio del tema de Adi1090x (usamos el mismo para mantener la estética)
dir="$HOME/.config/rofi/powermenu/type-2"
theme='style-2'

# --- EXTRAER COLORES DE PYWAL ---
bg=$(grep '@define-color background' "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')
fg=$(grep '@define-color foreground' "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')
sel=$(grep '@define-color color2'     "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')
urg=$(grep '@define-color color1'     "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')

# Fallbacks
[[ -z "$bg" ]] && bg="#120512"
[[ -z "$fg" ]] && fg="#c2e1c5"
[[ -z "$sel" ]] && sel="#64a5ac"
[[ -z "$urg" ]] && urg="#4a7c8b"

# Opciones usando Nerd Fonts
perf=''    # Rayo (Performance)
bal=''     # Balanza (Balanced)
save=''    # Hoja (Battery Save)
cancel='󰅙'   # X (Cerrar)

# Rofi CMD
rofi_cmd() {
    rofi -dmenu \
        -p "Power Mode" \
        -mesg "Seleccionar perfil de energía TLP" \
        -theme-str "window { close-on-click: true; } * { bg-custom: $bg; fg-custom: $fg; sel-custom: $sel; urg-custom: $urg; }" \
        -theme-str 'listview {columns: 4; lines: 1;}' \
        -theme "${dir}/${theme}.rasi"
}

# Lógica de ejecución
run_rofi() {
    echo -e "$perf\n$bal\n$save\n$cancel" | rofi_cmd
}

# Acción según la elección
chosen="$(run_rofi)"
case ${chosen} in
    $perf)
        sudo tlp ac
        notify-send "TLP" "Modo Rendimiento Activado" -i performance-level-high-symbolic
        ;;
    $bal)
        sudo tlp start
        notify-send "TLP" "Modo Balanceado Activado" -i power-profile-balanced-symbolic
        ;;
    $save)
        sudo tlp bat
        notify-send "TLP" "Modo Ahorro de Energía Activado" -i battery-low-symbolic
        ;;
    $cancel)
        exit 0
        ;;
esac
