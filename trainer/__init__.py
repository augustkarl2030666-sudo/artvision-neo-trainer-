"""DartVision NEO Trainer — automatisches visuelles Trainings-Simulationstool."""
from .board import BoardModel, Calibration  # noqa: F401
from .scoring import create_game, GAME_MODES  # noqa: F401
from .simulation import simulate_match, PlayerProfile  # noqa: F401

__version__ = "0.1.2"
