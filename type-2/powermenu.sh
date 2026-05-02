#!/usr/bin/env bash

## Author : Aditya Shakya (adi1090x)
## Github : @adi1090x

# Current Theme
dir="$HOME/.config/rofi/powermenu/type-2"
theme='style-2'

# CMDs
uptime="$(uptime -p | sed -e 's/up //g')"
host=$(uname -n)

# Options (Feather Icons)
shutdown=''
reboot=''
lock=''
suspend=''
cancel=''
logout=''
yes=''
no=''

# --- EXTRAER COLORES DE FORMA GLOBAL ---
# Los sacamos de las funciones para que 'confirm_cmd' también los vea
bg=$(grep '@define-color background' "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')
fg=$(grep '@define-color foreground' "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')
sel=$(grep '@define-color color2'     "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')
urg=$(grep '@define-color color1'     "$HOME/.cache/wal/colors-waybar.css" | head -n 1 | awk '{print $3}' | tr -d ';')

# Fallback por seguridad
[[ -z "$bg" ]] && bg="#120512"
[[ -z "$fg" ]] && fg="#c2e1c5"
[[ -z "$sel" ]] && sel="#64a5ac"
[[ -z "$urg" ]] && urg="#4a7c8b"

# Rofi CMD actualizado
rofi_cmd() {
    rofi -dmenu \
        -p "Uptime: $uptime" \
        -mesg "Uptime: $uptime" \
        -click-to-exit true \
        -normal-window \
        -theme-str "window { close-on-click: true; } * { bg-custom: $bg; fg-custom: $fg; sel-custom: $sel; urg-custom: $urg; }" \
        -theme "${dir}/${theme}.rasi"
}

# Confirmation CMD
confirm_cmd() {
    # Ahora esta función SÍ verá las variables $bg, $fg, etc.
    rofi -theme-str "* { bg-custom: $bg; fg-custom: $fg; sel-custom: $sel; urg-custom: $urg; }" \
        -theme-str 'window {location: center; anchor: center; fullscreen: false; width: 350px;}' \
        -theme-str 'mainbox {children: [ "message", "listview" ];}' \
        -theme-str 'listview {columns: 2; lines: 1;}' \
        -theme-str 'element-text {horizontal-align: 0.5;}' \
        -theme-str 'textbox {horizontal-align: 0.5;}' \
        -dmenu \
        -p 'Confirmation' \
        -mesg 'Are you Sure?' \
        -theme "${dir}/${theme}.rasi"
}

confirm_exit() {
    echo -e "$yes\n$no" | confirm_cmd
}


run_rofi() {
    # Añadimos $cancel al final de la lista
    echo -e "$lock\n$suspend\n$logout\n$reboot\n$shutdown\n$cancel" | rofi_cmd
}

run_cmd() {
    selected="$(confirm_exit)"
    if [[ "$selected" == "$yes" ]]; then
        if [[ $1 == '--shutdown' ]]; then
            systemctl poweroff
        elif [[ $1 == '--reboot' ]]; then
            systemctl reboot
        elif [[ $1 == '--suspend' ]]; then
            wpctl set-mute @DEFAULT_AUDIO_SINK@ 1
            systemctl suspend
        elif [[ $1 == '--logout' ]]; then
            # Comando específico para Hyprland
            hyprctl dispatch exit
        fi
    else
        exit 0
    fi
}

# --- SECCIÓN DE ACCIONES ---
chosen="$(run_rofi)"
case ${chosen} in
    $shutdown)
        run_cmd --shutdown ;;
    $reboot)
        run_cmd --reboot ;;
    $lock)
        bash ~/.config/hypr/lock.sh ;;
    $suspend)
        run_cmd --suspend ;;
    $logout)
        run_cmd --logout ;;
    $cancel)
        exit 0 ;; # Esta línea cierra el Rofi y el script
esac
