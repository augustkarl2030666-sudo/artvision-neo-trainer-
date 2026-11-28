import pytest

from trainer.scoring import Throw, create_game, GAME_MODES


def test_x01_scoring_and_turns():
    game = create_game("501", ["Alice", "Bob"])
    assert game.current_player().name == "Alice"
    for _ in range(3):
        game.throw(Throw("T", 60))
    assert game.players[0].score == 321
    assert game.current_player().name == "Bob"


def test_x01_double_out_win():
    game = create_game("301", ["Alice"])
    for _ in range(3):
        game.throw(Throw("T", 60))
    assert game.players[0].score == 121
    game.throw(Throw("T", 60))
    game.throw(Throw("T", 57))
    events = game.throw(Throw("D", 4))
    assert events.won and game.finished and game.players[0].score == 0


def test_x01_bust_on_one_remaining():
    game = create_game("301", ["Alice"])
    for _ in range(3):
        game.throw(Throw("T", 60))
    game.throw(Throw("T", 60))
    events = game.throw(Throw("T", 60))
    assert events.busted
    assert game.players[0].score == 121


def test_count_up_win():
    game = create_game("Count-Up", ["Alice"], {"target": 100})
    for _ in range(2):
        game.throw(Throw("T", 60))
    assert game.finished and game.players[0].score >= 100


def test_around_the_clock_progress():
    game = create_game("Around the Clock", ["Alice"])
    game.throw(Throw("1", 1))
    game.throw(Throw("1", 2))
    game.throw(Throw("1", 20))
    assert game.players[0].extra["target"] == 3


def test_cricket_marks_and_points():
    game = create_game("Cricket", ["Alice", "Bob"])
    game.throw(Throw("T", 60))
    assert game.players[0].extra["marks"][20] == 3
    assert game.players[0].score == 20


def test_undo_restores_score():
    game = create_game("501", ["Alice"])
    game.throw(Throw("T", 60))
    game.throw(Throw("T", 60))
    game.throw(Throw("T", 60))
    assert game.players[0].score == 321
    game.undo()
    assert game.players[0].score == 501 - 120


def test_unknown_mode_raises():
    with pytest.raises(ValueError):
        create_game("Unsinn", ["Alice"])


def test_player_bounds():
    with pytest.raises(ValueError):
        create_game("501", [])
    with pytest.raises(ValueError):
        create_game("501", [str(i) for i in range(9)])


def test_mode_registry_has_core_modes():
    for mode in ("501", "301", "701", "Count-Up", "Around the Clock", "Cricket"):
        assert mode in GAME_MODES


def test_atc_counts_double_and_triple():
    game = create_game("Around the Clock", ["Alice"])
    game.throw(Throw("T", 3))
    game.throw(Throw("D", 4))
    assert game.players[0].extra["target"] == 3
    game.throw(Throw("1", 3))
    assert game.players[0].extra["target"] == 4


def test_atc_miss_does_not_crash():
    game = create_game("Around the Clock", ["Alice"])
    events = game.throw(Throw("MISS", 0))
    assert not events.won and game.players[0].extra["target"] == 1
    game.throw(Throw("1", 1))
    assert game.players[0].extra["target"] == 2


def test_atc_bull_target_25():
    game = create_game("Around the Clock", ["Alice"])
    for target in range(1, 21):
        game.throw(Throw("1", target))
    game.throw(Throw("B", 25))
    assert game.finished and game.players[0].extra["target"] == 21


def test_shanghai_counts_triple_and_double():
    game = create_game("Shanghai", ["Alice"])
    game.throw(Throw("T", 3))
    game.throw(Throw("D", 2))
    game.throw(Throw("1", 1))
    assert game.finished
    assert game.players[0].score == 3
    assert game.players[0].extra["round_hits"] == ["T", "D", "1"]


def test_halve_it_triple_counts_for_number():
    game = create_game("Halve It", ["Alice"])
    game.throw(Throw("T", 60))
    assert game.players[0].score == 20
    assert not game.players[0].score == 0


def test_halve_it_double_counts():
    game = create_game("Halve It", ["Alice"])
    game.throw(Throw("D", 40))
    assert game.players[0].score == 20


def test_halve_it_25_target():
    game = create_game("Halve It", ["Alice"])
    for target in (20, 19, 18, 17, 16, 15):
        for _ in range(3):
            game.throw(Throw("T", target * 3))
    assert game.players[0].score == 3 * (20 + 19 + 18 + 17 + 16 + 15)
    for _ in range(3):
        game.throw(Throw("B", 50))
    assert game.players[0].score == 3 * (20 + 19 + 18 + 17 + 16 + 15) + 75
    game.throw(Throw("B", 25))
    assert game.players[0].score == 415
    game.throw(Throw("B", 50))
    assert game.players[0].score == 415 // 2
    game.throw(Throw("B", 25))
    assert game.players[0].score == 415 // 2 + 25


def test_game_mode_attribute_set():
    for mode in GAME_MODES:
        assert create_game(mode, ["Alice"]).mode == mode


def test_all_modes_simulate_to_winner():
    from trainer.board import BoardModel
    from trainer.simulation import PlayerProfile, simulate_match

    board = BoardModel()
    for mode in GAME_MODES:
        result = simulate_match(mode, [PlayerProfile("A"), PlayerProfile("B")],
                                board, seed=42)
        assert result.winner in ("A", "B"), mode
