## 壁球大师 / Squash Master

A 2.5D squash game built with Python and Pygame, featuring ball physics, tactical AI, solo practice, and local multiplayer.

<p align="center">
  <img src="docs/gameplay.png" width="850" alt="Squash Master gameplay">
</p>

> **Status:** Early playable alpha

## Features

- 2.5D squash court and ball physics
- Solo practice
- VS AI mode
- Local two-player mode
- Straight, cross-court, boast, drop, lob, and volley
- Normal serve and lob serve
- PAR 11 scoring
- Simplified LET / STROKE system
- Chinese / English interface
- Pause and settings menu

## Game Modes

### VS AI

Play against a rule-based tactical opponent with three difficulty levels:

- Easy
- Club
- Advanced

The AI predicts short-term interception points, recovers toward the T, receives serves from the rear court, and selects shots according to court position.

### Solo Practice

Practice rallies, serves, and individual shot types.

### Local 2 Player

Two players can play locally on the same keyboard.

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

Solo additionally supports:

| Action | Key |
|---|---|
| Feed practice ball | `Enter` |
| Reset | `Backspace / Delete / F12` |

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

Clone the repository:

```bash
git clone https://github.com/zeweyer/squash-master.git
cd squash-master
```

Create a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run:

```bash
python main.py
```

## Project Structure

```text
squash-master/
├── main.py
├── assets/
├── docs/
├── tests/
└── squash_master/
    ├── core/
    ├── ai/
    ├── modes/
    └── ui/
```

The project separates shared physics and match logic from game modes and AI behaviour to keep the codebase modular and extensible.

## Testing

Run the rule tests with:

```bash
python -m unittest discover -s tests
```

## Current Development

Current areas of development include:

- improved tactical AI
- more realistic squash ball behaviour
- improved interference adjudication
- additional solo training modes
- UI and visual polish

## Built With

- Python
- Pygame

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
