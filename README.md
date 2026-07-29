# 壁球大师 / Squash Master

**Squash Master** is a 2.5D squash game built with Python and Pygame.

It combines continuous ball physics, squash-specific shot selection, a tactical
rule-based opponent, solo practice, local multiplayer, scoring, and simplified
LET/STROKE adjudication.

> **Status:** Work in Progress · `v0.2.0-alpha`

## Game Modes

- **VS AI** — Easy / Club / Advanced rule-based opponents.
- **Solo Practice** — free rally, serve practice, and manual ball feeds.
- **Local 2 Player** — two players on one keyboard.

## Technical Highlights

### Shared ball physics

The ball is simulated in continuous 3D court coordinates. Vertical motion uses
projectile dynamics,

\[
z(t)=z_0+v_z t-rac{1}{2}gt^2,
\]

with explicit collisions against the front wall, side walls, back wall, and
floor.

### Tactical AI

The AI does more than chase the ball. It:

- recovers toward the T;
- holds a rear-court receiving position during the opponent's serve;
- predicts short-horizon ball position;
- positions for forehand/backhand contact;
- uses straight drives as its percentage shot;
- can choose cross-court, boast, drop, lob, and volley based on court state.

### Refactored architecture

Shared game systems are no longer copied into three separate scripts.

```text
squash_master/
├── core/
│   ├── config.py
│   ├── runtime.py
│   ├── rules.py
│   └── match_base.py
├── ai/
│   └── tactical.py
├── ui/
│   └── shared.py
├── launcher.py
└── modes/
    ├── solo.py
    ├── vs_ai.py
    └── local_2p.py
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for details.

## Controls

### Player 1 / Solo

| Action | Key |
|---|---|
| Move | `W A S D` |
| Straight | `F` |
| Cross-court | `Shift + F` |
| Boast | `G` |
| Drop | `R` |
| Lob | `T` |
| Volley | `V` |
| Serve | `Space` |
| Lob Serve | `Shift + Space` |

Solo-only:

| Action | Key |
|---|---|
| Feed practice ball | `Enter` |
| Reset session | `Backspace / Delete / F12` |

### Player 2

| Action | Key |
|---|---|
| Move | Arrow Keys |
| Straight | `Enter` |
| Cross-court | `Shift + Enter` |
| Boast | `J` |
| Drop | `K` |
| Lob | `L` |
| Volley | `;` |

## Installation

```bash
git clone https://github.com/zeweyer/squash-master.git
cd squash-master

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
python main.py
```

The UI supports **中文 / English**. Use the main-menu Settings page or the
in-match pause menu (`Esc` / `P`) to switch languages. A local `settings.json`
is created as needed and is intentionally ignored by Git.

## Tests

The rules module is intentionally independent from Pygame:

```bash
python -m unittest discover -s tests
```

## Current Limitations

- AI is rule-based rather than learned.
- LET/STROKE is an automated gameplay approximation, not a complete referee model.
- Player locomotion intentionally uses flat positional translation rather than full footwork animation.
- Ball and shot parameters still need additional real-world tuning.

## Built With

- Python
- Pygame

## License

See the repository `LICENSE` file if present.
