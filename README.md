# 壁球大师 / Squash Master

**Squash Master** is a 2.5D squash game built with Python and Pygame.

The project aims to reproduce the basic rules, movement, shot selection, scoring, and tactical feel of squash in a lightweight playable game.

> **Status:** Work in Progress

## Game Modes

### VS AI
Play against a rule-based squash opponent with three difficulty levels:

- Easy
- Club
- Advanced

The AI can recover toward the T, receive serves, select different shots, and react to court position.

### Solo Practice
Practice rallies, serves, and different types of shots without an opponent.

### Local 2 Player
Two players can play on the same keyboard with squash scoring and basic interference rules.

## Features

- 2.5D squash court
- Continuous ball physics
- Black squash ball
- Forehand and backhand hitting
- Straight drive
- Cross-court
- Boast
- Drop
- Lob
- Volley
- Normal serve and lob serve
- PAR 11 scoring
- Simplified LET / STROKE system
- Three AI difficulty levels
- Chinese / English interface
- Pause and settings menu
- Local multiplayer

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

Solo mode also supports:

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

Python 3 is required.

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

Run the game:

```bash
python main.py
```

## Language

The interface supports:

- 中文
- English

The language can be changed from the main menu or the in-game pause menu.

## Current Development

Squash Master is still an early playable prototype.

Current areas for improvement include:

- AI positioning and tactical decision-making
- More realistic squash movement
- Ball behaviour and shot tuning
- LET / STROKE adjudication
- UI and visual polish
- Codebase refactoring and shared game systems

## Built With

- Python
- Pygame

## License

License information will be added in a future update.
