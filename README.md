# NAI Character Generator WebUI

A standalone WebUI for generating anime characters and scenes using the NovelAI API.

## Features
- **Tachie Generation**: Generate character sprites with expressions and background removal.
- **CG Generation**: Generate complex scenes with multiple characters (NovelAI V4).
- **Random Character**: Generate completely random character designs.
- **Personality Engine**: Automatically generate consistent expressions based on character personality.

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Run the WebUI:
   ```bash
   python webui.py
   ```

3. Enter your NovelAI API Token in the UI input field.

## Configuration
- Character definitions are in `config/characters.json`.
- Outfit definitions are in `config/outfits.json`.
- Scene definitions are in `config/scenes.json`.
