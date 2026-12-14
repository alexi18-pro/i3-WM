# Rusty Teams — Resumen técnico, instalación y métricas

- **Fecha:** 2026-12-14
- **Repositorio:** https://github.com/danieldaeschle/rusty-teams
- **Versión instalada:** `v0.9.0` (`windows-amd64`, licencia MIT)

## 1. Compatibilidad e instalación

| Componente | Sistema local | Requisito |
|---|---|---|
| OS | Windows 10 Enterprise LTSC 64-bit (Build 19044) | Windows x64 / ARM64 |
| WebView2 Runtime | `158.0.4370.61` | Requerido para login SSO |
| Toolchain Rust | No instalado | Solo necesario para compilar desde fuente |

- **Binario:** `C:\Users\ale\AppData\Local\Programs\rusty-teams\rusty-teams.exe` (`189635072` bytes)
- **Acceso directo:** `C:\Users\ale\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Rusty Teams.lnk`

## 2. Seguridad

- **Autenticación:** vía WebView2 aislado con perfil propio; no solicita ni almacena la contraseña.
- **Tokens Microsoft:** leídos de la caché MSAL de WebView2 vía CDP; *access tokens* solo en memoria (sin logs). Sesión persistida en perfil WebView2 (cookie 90 días).
- **Google Calendar:** *refresh tokens* en OS keyring (Administrador de credenciales de Windows); *access tokens* solo en memoria.
- **Datos locales:** mensajes cacheados en SQLite (índice FTS5) e imágenes en disco bajo el perfil de usuario.
- **MCP local:** desactivado por defecto (*Settings > MCP*).
- **Riesgos:** cliente no oficial (usa APIs web internas `ic3`, Trouter, Graph); solo la última versión recibe parches de seguridad (`SECURITY.md`).

## 3. Comportamiento de ventanas y bandeja

- **Llamadas:** abre ventana independiente (`CallWindowView`) y miniatura flotante (`MiniWindowView`) cuando la ventana de llamada pierde foco o se minimiza. En `v0.9.0` no hay toggle en Settings para deshabilitarlo.
- **Cierre a bandeja (Settings > General):** con `Mostrar el icono en la bandeja` y `Al cerrar, mantener la aplicación en ejecución` activos, el botón `X` oculta la ventana en el área de notificaciones sin cortar llamadas.

## 4. Consumo de RAM

| Estado | Microsoft Teams (WebView2, promedio) | Rusty Teams (medido en este equipo) |
|---|---|---|
| Inicio / Reposo | `300 MB – 600 MB` | `98.19 MB` Working Set / `152.96 MB` Privada (1 proceso, sin WebView2 activo) |
| Uso continuo / jornada | `1 GB – 2 GB+` | — |
| Videollamada activa | `1.5 GB – 3.5 GB+` | — |

