# Architecture

```text
main.py
  |
  v
squash_master.launcher
  |
  +----------------+----------------+
  |                |                |
Solo            VS AI          Local 2P
  |                |                |
  |          TacticalAIMixin        |
  |                |                |
  +---------- Shared Core ----------+
             |    |    |
          Runtime Rules MatchBase
             |
      Ball / Player / Camera
             |
           Assets
```

## Responsibility split

- `core/config.py` — court dimensions, physics, player and referee constants.
- `core/runtime.py` — Pygame runtime, camera, assets, sounds, shared `Player` and `Ball`.
- `core/rules.py` — pure rules helpers that can be tested without Pygame.
- `core/match_base.py` — shared match scoring, serve, shot, collision and LET/STROKE logic.
- `ai/tactical.py` — rule-based opponent positioning and shot selection.
- `ui/shared.py` — localization, fonts, settings and pause menu.
- `squash_master/modes/` — only mode-specific state, controls and HUD behavior.
