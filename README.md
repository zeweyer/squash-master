# 壁球大师 / Squash Master

A 2.5D squash game prototype built with Python and Pygame.

## Modes / 模式
- VS AI / 人机对战
- Solo / 单人练习
- Local 2 Player / 本地双人

## v18 changes
- Unified court, player art, black squash ball, and HUD style across all modes.
- Player locomotion is pure position translation: no running bob, jumping, sway, or tilt.
- Forehand/backhand art changes only when a swing is triggered.
- Global Chinese / English interface setting.
- `Esc` or `P` opens an in-match pause menu.
- Pause menu: Resume / Settings / Main Menu.
- Language can also be changed from the main-menu Settings page.
- Project renamed to **壁球大师 / Squash Master**.

## Run
```bash
python main.py
```

Reuse the existing Pygame environment if desired:
```bash
/Users/app/Downloads/squash_hit_lab_v6_tuned/.venv/bin/python main.py
```


## Project name

- 中文：**壁球大师**
- English: **Squash Master**

The interface title follows the selected language.


## v18.2 — Unified controls

The human P1 control scheme is now identical in all three modes:

- WASD — Move
- F — Straight
- Shift+F — Cross-court
- G — Boast
- R — Drop
- T — Lob
- V — Volley
- Space — Normal serve
- Shift+Space — Lob serve

Solo-only:
- Enter — Feed a practice ball
- Backspace / Delete / F12 — Reset solo session


## v18.3 — Main-menu return fix

Fixed a macOS launcher issue where choosing **Main Menu / 返回主菜单**
from the pause menu could close the entire application.

The launcher window now remains alive in the background while a mode is
running. Exiting a mode closes only that mode and returns focus to the
existing Squash Master menu.
