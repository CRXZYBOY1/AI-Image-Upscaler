"""Application constants and version info."""
from __future__ import annotations

from pathlib import Path

APP_NAME = "CZ-UPSCALER"
APP_VERSION = "2.0.0"
ORG_NAME = "CZPrint"
APP_ID = "phantom-upscale"  # settings folder name (kept stable on purpose)

ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"
APP_ICON = ASSETS_DIR / "app_icon.png"
APP_ICON_ICO = ASSETS_DIR / "app_icon.ico"
FONTS_DIR = ASSETS_DIR / "fonts"  # bundled LINE Seed Sans TH

# Auto-update manifest (see app/core/updates.py for the JSON format).
# Hosted on GitHub: raw link of update.json in the release repo.
# Repo: https://github.com/CRXZYBOY1/AI-Image-Upscaler (must stay PUBLIC).
UPDATE_MANIFEST_URL = "https://raw.githubusercontent.com/CRXZYBOY1/AI-Image-Upscaler/main/update.json"
# opened by the update handoff if the installer fails to start — the user
# always gets a way to finish the update by hand
RELEASES_PAGE = "https://github.com/CRXZYBOY1/AI-Image-Upscaler/releases/latest"

# Theme colors — "Night Studio" (luxury dark):
# deep blue-black surfaces that layer by elevation, a duotone action accent
# (blue -> violet), one champagne detail reserved for brand chrome.
COLORS = {
    "bg_main": "#0B0D11",  # app window (deepest layer)
    "bg_secondary": "#121419",  # chrome: top bar, sidebar, status bar
    "bg_card": "#191C22",  # raised panels
    "bg_input": "#0F1116",  # fields, canvas well
    "bg_hover": "#23262D",
    "border": "#262A32",
    "border_strong": "#333842",
    "border_hover": "#3E4552",
    "neon_green": "#4C8DFF",  # action accent (primary blue)
    "accent_hover": "#6AA2FF",
    "accent_press": "#2F6FE4",  # white text stays >=4.5:1
    "deep_purple": "#7C5CF5",  # duotone partner (violet)
    "light_purple": "#9CBFFF",  # light accent text
    "gold": "#D8B36A",  # champagne — brand chrome only
    "orange": "#F5A623",
    "text_primary": "#F2F4F7",
    "text_secondary": "#C6CDD8",
    "text_muted": "#8F97A5",
    "danger": "#E34850",
    "warning": "#F5A623",
    "success": "#4CC79B",
}

DPI_CHOICES = (72, 100, 150, 200, 300, 600)
