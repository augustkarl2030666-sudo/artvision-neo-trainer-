"""Stresstest: alle Spielmodi beenden sich mit Sieger (mehrere Seeds)."""
from trainer.board import BoardModel
from trainer.scoring import GAME_MODES
from trainer.simulation import PlayerProfile, simulate_match


def test_all_modes_finish_with_winner_multiple_seeds():
    board = BoardModel()
    for mode in GAME_MODES:
        for seed in (7, 21):
            result = simulate_match(mode, [PlayerProfile("A"), PlayerProfile("B")],
                                    board, seed=seed)
            assert result.winner in ("A", "B"), (mode, seed, result.winner)
            assert 0 < result.turns < 4000, (mode, seed, result.turns)


def test_three_players_all_modes():
    board = BoardModel()
    for mode in GAME_MODES:
        result = simulate_match(mode, [PlayerProfile("A"), PlayerProfile("B"),
                                       PlayerProfile("C")], board, seed=3)
        assert result.winner in ("A", "B", "C"), (mode, result.winner)
