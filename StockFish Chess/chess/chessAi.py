import os

import chess
import chess.engine


STOCKFISH_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "stockfish", "stockfish.exe"
)
STOCKFISH_MOVE_TIME = 1.0
STOCKFISH_HASH_MB = 64


def gameStateToChessBoard(game_state):
    return game_state.toPythonChessBoard()


def stockfishWorker(request_queue, result_queue, engine_path=STOCKFISH_PATH):
    with chess.engine.SimpleEngine.popen_uci([engine_path], timeout=30) as engine:
        engine.configure({"Threads": 1, "Hash": STOCKFISH_HASH_MB})
        result_queue.put((None, None))
        while True:
            request = request_queue.get()
            if request is None:
                return

            request_id, fen = request
            board = chess.Board(fen)
            result = engine.play(
                board, chess.engine.Limit(time=STOCKFISH_MOVE_TIME)
            )
            if result.move is None:
                raise RuntimeError(
                    "Stockfish returned no move for a non-terminal position."
                )
            result_queue.put((request_id, result.move.uci()))


def moveFromUci(move_uci, valid_moves):
    if len(move_uci) not in (4, 5):
        raise ValueError("Stockfish returned an invalid UCI move: " + move_uci)

    start = (8 - int(move_uci[1]), ord(move_uci[0]) - ord("a"))
    end = (8 - int(move_uci[3]), ord(move_uci[2]) - ord("a"))
    promotion = move_uci[4].upper() if len(move_uci) == 5 else None
    selected_move = next(
        (
            move
            for move in valid_moves
            if (move.startRow, move.startCol) == start
            and (move.endRow, move.endCol) == end
            and (
                (move.isPawnPromotion and move.promotionChoice == promotion)
                or (not move.isPawnPromotion and promotion is None)
            )
        ),
        None,
    )
    if selected_move is None:
        raise RuntimeError(
            "Stockfish selected a move not present in the game's legal moves: "
            + move_uci
        )
    if promotion is not None and promotion not in ("Q", "R", "B", "N"):
        raise RuntimeError("Stockfish returned an invalid promotion move: " + move_uci)
    return selected_move
