import sys
from queue import Empty
import pygame as p
from engine import GameState, Move
from chessAi import (
    STOCKFISH_PATH,
    gameStateToChessBoard,
    moveFromUci,
    stockfishWorker,
)
from multiprocessing import Process, Queue

p.mixer.init()

move_sound = p.mixer.Sound("sounds/move-sound.mp3")
capture_sound = p.mixer.Sound("sounds/capture.mp3")
promote_sound = p.mixer.Sound("sounds/promote.mp3")

BOARD_WIDTH = BOARD_HEIGHT = 512
MOVE_LOG_PANEL_WIDTH = 250
MOVE_LOG_PANEL_HEIGHT = BOARD_HEIGHT
DIMENSION = 8
SQ_SIZE = BOARD_HEIGHT // DIMENSION
MAX_FPS = 120
IMAGES = {}
ORIGINAL_IMAGES = {}
BOARD_LEFT = 36
BOARD_TOP = 24
PANEL_LEFT = BOARD_LEFT + BOARD_WIDTH + 40
boardFlipped = False
RESIGN_RECT = None
CONFIRM_RESIGN_RECT = None
CANCEL_RESIGN_RECT = None

LIGHT_SQUARE_COLOR = (240, 217, 181)
DARK_SQUARE_COLOR = (181, 136, 99)
MOVE_HIGHLIGHT_COLOR = (84, 115, 161)
POSSIBLE_MOVE_COLOR = (255, 255, 51)

def loadImages():
    pieces = ['bR', 'bN', 'bB', 'bQ', 'bK',
              'bp', 'wR', 'wN', 'wB', 'wQ', 'wK', 'wp']
    for piece in pieces:
        image_path = "images/" + piece + ".png"
        ORIGINAL_IMAGES[piece] = p.image.load(image_path)
    resizeImages()

def resizeImages():
    IMAGES.clear()
    for piece, image in ORIGINAL_IMAGES.items():
        IMAGES[piece] = p.transform.smoothscale(image, (SQ_SIZE, SQ_SIZE))

def updateLayout(screen):
    global BOARD_WIDTH, BOARD_HEIGHT, MOVE_LOG_PANEL_WIDTH
    global MOVE_LOG_PANEL_HEIGHT, SQ_SIZE, PANEL_LEFT

    screen_width, screen_height = screen.get_size()
    MOVE_LOG_PANEL_WIDTH = min(320, max(200, screen_width // 4))
    available_width = screen_width - MOVE_LOG_PANEL_WIDTH - BOARD_LEFT - 64
    available_height = screen_height - BOARD_TOP - 40
    board_size = max(160, min(available_width, available_height))
    board_size = board_size // DIMENSION * DIMENSION
    BOARD_WIDTH = BOARD_HEIGHT = board_size
    SQ_SIZE = board_size // DIMENSION
    PANEL_LEFT = BOARD_LEFT + board_size + 40
    MOVE_LOG_PANEL_WIDTH = max(120, screen_width - PANEL_LEFT - 24)
    MOVE_LOG_PANEL_HEIGHT = screen_height
    if ORIGINAL_IMAGES:
        resizeImages()

def screenToBoardSquare(position, flipped):
    x, y = position
    if not p.Rect(BOARD_LEFT, BOARD_TOP, BOARD_WIDTH, BOARD_HEIGHT).collidepoint(position):
        return None
    row = (y - BOARD_TOP) // SQ_SIZE
    col = (x - BOARD_LEFT) // SQ_SIZE
    if flipped:
        row, col = DIMENSION - 1 - row, DIMENSION - 1 - col
    return row, col

def boardToScreenSquare(row, col, flipped):
    if flipped:
        return DIMENSION - 1 - row, DIMENSION - 1 - col
    return row, col

def startMenu(screen):
    title_font = p.font.SysFont("Arial", 48, bold=True)
    button_font = p.font.SysFont("Arial", 25, bold=True)
    while True:
        width, height = screen.get_size()
        button_width, button_height = min(280, width - 48), 64
        left = (width - button_width) // 2
        white_button = p.Rect(left, height // 2 - 20, button_width, button_height)
        black_button = p.Rect(left, height // 2 + 64, button_width, button_height)

        for event in p.event.get():
            if event.type == p.QUIT:
                return None, screen
            if event.type == p.MOUSEBUTTONDOWN and event.button == 1:
                if white_button.collidepoint(event.pos):
                    return "w", screen
                if black_button.collidepoint(event.pos):
                    return "b", screen
            if event.type == p.VIDEORESIZE:
                screen = p.display.set_mode(event.size, p.RESIZABLE)
                updateLayout(screen)

        screen.fill((35, 42, 52))
        title = title_font.render("Chess", True, (245, 245, 240))
        screen.blit(title, title.get_rect(center=(width // 2, height // 2 - 140)))
        subtitle = p.font.SysFont("Arial", 20).render(
            "Choose your color", True, (205, 211, 220))
        screen.blit(subtitle, subtitle.get_rect(center=(width // 2, height // 2 - 72)))
        for button, label in ((white_button, "Play as White"), (black_button, "Play as Black")):
            p.draw.rect(screen, (220, 220, 215), button, border_radius=8)
            p.draw.rect(screen, (90, 100, 115), button, 2, border_radius=8)
            text = button_font.render(label, True, (32, 38, 48))
            screen.blit(text, text.get_rect(center=button.center))
        p.display.flip()

def stopStockfishWorker(process, request_queue, result_queue):
    if process is not None and process.is_alive():
        request_queue.put(None)
        process.join(timeout=3)
        if process.is_alive():
            process.terminate()
            process.join()
    if request_queue is not None:
        request_queue.close()
    if result_queue is not None:
        result_queue.close()

def pawnPromotionPopup(screen, gs):
    font = p.font.SysFont("Arial", max(20, SQ_SIZE // 2), bold=True)
    text = font.render("Choose promotion:", True, p.Color("black"))
    button_size = min(96, max(48, SQ_SIZE + 16))
    button_gap = 8
    total_width = button_size * 4 + button_gap * 3
    left = BOARD_LEFT + (BOARD_WIDTH - total_width) // 2
    top = BOARD_TOP + (BOARD_HEIGHT - button_size) // 2
    buttons = [p.Rect(left + i * (button_size + button_gap), top,
                      button_size, button_size) for i in range(4)]
    if gs.whiteToMove:
        piece_names = ("bQ", "bR", "bB", "bN")
    else:
        piece_names = ("wQ", "wR", "wB", "wN")
    button_images = [
        p.transform.smoothscale(ORIGINAL_IMAGES[piece], (button_size, button_size))
        for piece in piece_names
    ]

    while True:
        for e in p.event.get():
            if e.type == p.QUIT:
                p.quit()
                sys.exit()
            elif e.type == p.MOUSEBUTTONDOWN:
                mouse_pos = e.pos
                for i, button in enumerate(buttons):
                    if button.collidepoint(mouse_pos):
                        if i == 0:
                            return "Q"  
                        elif i == 1:
                            return "R"
                        elif i == 2:
                            return "B"
                        else:
                            return "N"

        screen.fill((35, 42, 52))
        screen.blit(text, text.get_rect(
            center=(BOARD_LEFT + BOARD_WIDTH // 2, top - 28)))

        for i, button in enumerate(buttons):
            p.draw.rect(screen, p.Color("white"), button)
            screen.blit(button_images[i], button.topleft)

        p.display.flip()

def main():
    p.init()
    windowed_size = (1024, 700)
    screen = p.display.set_mode(windowed_size, p.RESIZABLE)
    p.display.set_caption("Chess")
    updateLayout(screen)
    clock = p.time.Clock()
    loadImages()
    stockfishRequestQueue = Queue()
    stockfishResultQueue = Queue()
    stockfishProcess = Process(
        target=stockfishWorker,
        args=(stockfishRequestQueue, stockfishResultQueue, STOCKFISH_PATH))
    stockfishProcess.start()
    stockfishReady = False
    nextRequestId = 0
    pendingRequestId = None
    playerColor, screen = startMenu(screen)
    if playerColor is None:
        stopStockfishWorker(
            stockfishProcess, stockfishRequestQueue, stockfishResultQueue)
        p.quit()
        return

    global boardFlipped
    boardFlipped = playerColor == "b"
    gs = GameState()
    validMoves = gs.getValidMoves()
    running = True
    squareSelected = ()
    playerClicks = []
    gameOver = False
    AIThinking = False
    moveUndone = False
    pieceCaptured = False
    positionHistory = ""
    previousPos = ""
    countMovesForDraw = 0
    COUNT_DRAW = 0
    playAgainRect = None
    gameOverText = ""
    fullscreen = False
    moveMade = False
    animate = False
    confirmResign = False
    while running:
        humanTurn = gs.whiteToMove == (playerColor == "w")
        restartGame = False
        pickColorAgain = False
        for e in p.event.get():
            if e.type == p.QUIT:
                running = False
            elif e.type == p.VIDEORESIZE:
                if not fullscreen:
                    windowed_size = e.size
                    screen = p.display.set_mode(e.size, p.RESIZABLE)
                    updateLayout(screen)
            elif e.type == p.MOUSEBUTTONDOWN:
                if e.button == 1 and confirmResign:
                    if CONFIRM_RESIGN_RECT is not None and CONFIRM_RESIGN_RECT.collidepoint(e.pos):
                        if AIThinking:
                            AIThinking = False
                            pendingRequestId = None
                        restartGame = True
                        pickColorAgain = True
                        confirmResign = False
                    elif CANCEL_RESIGN_RECT is not None and CANCEL_RESIGN_RECT.collidepoint(e.pos):
                        confirmResign = False
                elif e.button == 1 and gameOver and playAgainRect is not None:
                    restartGame = playAgainRect.collidepoint(e.pos)
                elif e.button == 1 and not gameOver and RESIGN_RECT is not None and RESIGN_RECT.collidepoint(e.pos):
                    confirmResign = True
                    squareSelected = ()
                    playerClicks = []
                elif e.button == 1 and not gameOver and humanTurn:
                    clickedSquare = screenToBoardSquare(e.pos, boardFlipped)
                    if clickedSquare is None:
                        squareSelected = ()
                        playerClicks = []
                        continue
                    if squareSelected == clickedSquare:
                        squareSelected = ()
                        playerClicks = []
                    else:
                        squareSelected = clickedSquare
                        playerClicks.append(clickedSquare)
                    if len(playerClicks) == 2:
                        move = Move(playerClicks[0], playerClicks[1], gs.board)
                        chosenMove = next(
                            (candidate for candidate in validMoves if candidate == move), None)
                        if chosenMove is not None:
                            pieceCaptured = chosenMove.pieceCaptured != '--'
                            gs.makeMove(chosenMove)
                            if chosenMove.isPawnPromotion:
                                promotion_choice = pawnPromotionPopup(screen, gs)
                                gs.board[chosenMove.endRow][chosenMove.endCol] = (
                                    chosenMove.pieceMoved[0] + promotion_choice)
                                promote_sound.play()
                                pieceCaptured = False
                            if pieceCaptured or chosenMove.isEnpassantMove:
                                capture_sound.play()
                            elif not chosenMove.isPawnPromotion:
                                move_sound.play()
                            moveMade = True
                            animate = True
                            squareSelected = ()
                            playerClicks = []
                        else:
                            playerClicks = [clickedSquare]

            elif e.type == p.KEYDOWN:
                if e.key == p.K_ESCAPE and confirmResign:
                    confirmResign = False
                elif e.key == p.K_F11:
                    if fullscreen:
                        screen = p.display.set_mode(windowed_size, p.RESIZABLE)
                        fullscreen = False
                    else:
                        windowed_size = screen.get_size()
                        screen = p.display.set_mode((0, 0), p.FULLSCREEN)
                        fullscreen = True
                    updateLayout(screen)
                elif e.key == p.K_z and gs.moveLog:
                    gs.undoMove()
                    moveMade = True
                    animate = False
                    gameOver = False
                    if AIThinking:
                        AIThinking = False
                        pendingRequestId = None
                    moveUndone = True
                elif e.key == p.K_r:
                    restartGame = True

        if restartGame:
            if AIThinking:
                AIThinking = False
                pendingRequestId = None
            gs = GameState()
            validMoves = gs.getValidMoves()
            squareSelected = ()
            playerClicks = []
            moveMade = False
            animate = False
            moveUndone = False
            gameOver = False
            gameOverText = ""
            confirmResign = False
            positionHistory = ""
            previousPos = ""
            countMovesForDraw = 0
            COUNT_DRAW = 0
            pieceCaptured = False
            playAgainRect = None
            if pickColorAgain:
                playerColor, screen = startMenu(screen)
                if playerColor is None:
                    running = False
                else:
                    boardFlipped = playerColor == "b"

        humanTurn = gs.whiteToMove == (playerColor == "w")
        if (running and playerColor is not None and not gameOver and not moveMade
                and not humanTurn and not moveUndone and validMoves):
            if not AIThinking:
                nextRequestId += 1
                pendingRequestId = nextRequestId
                stockfishRequestQueue.put((
                    pendingRequestId, gameStateToChessBoard(gs).fen()))
                AIThinking = True

        if stockfishResultQueue is not None and not confirmResign:
            while True:
                try:
                    responseId, bestMoveUci = stockfishResultQueue.get_nowait()
                except Empty:
                    break
                if responseId is None:
                    stockfishReady = True
                    continue
                if responseId != pendingRequestId:
                    continue

                AIMove = moveFromUci(bestMoveUci, validMoves)
                pendingRequestId = None
                AIThinking = False
                pieceCaptured = AIMove.pieceCaptured != '--'
                gs.makeMove(AIMove)
                if AIMove.isPawnPromotion:
                    promote_sound.play()
                    pieceCaptured = False
                if pieceCaptured or AIMove.isEnpassantMove:
                    capture_sound.play()
                elif not AIMove.isPawnPromotion:
                    move_sound.play()
                pieceCaptured = False
                moveMade = True
                animate = True
                squareSelected = ()
                playerClicks = []

        if (stockfishProcess is not None and not stockfishProcess.is_alive()
                and AIThinking):
            raise RuntimeError(
                "Stockfish worker exited with code {}".format(stockfishProcess.exitcode))

        if moveMade:
            if countMovesForDraw == 0 or countMovesForDraw == 1 or countMovesForDraw == 2 or countMovesForDraw == 3:
                countMovesForDraw += 1
            if countMovesForDraw == 4:
                positionHistory += gs.getBoardString()
                if previousPos == positionHistory:
                    COUNT_DRAW += 1
                    positionHistory = ""
                    countMovesForDraw = 0
                else:
                    previousPos = positionHistory
                    positionHistory = ""
                    countMovesForDraw = 0
                    COUNT_DRAW = 0
            if animate:
                animateMove(gs.moveLog[-1], screen, gs.board, clock)
            validMoves = gs.getValidMoves()
            moveMade = False
            animate = False
            moveUndone = False
            if gs.checkmate:
                gameOver = True
                gameOverText = 'Black wins by checkmate' if gs.whiteToMove else 'White wins by checkmate'
            elif gs.stalemate:
                gameOver = True
                gameOverText = 'Stalemate'

        if COUNT_DRAW == 1:
            gameOver = True
            gameOverText = 'Draw due to repetition'

        humanTurn = gs.whiteToMove == (playerColor == "w")
        hoveredSquare = screenToBoardSquare(p.mouse.get_pos(), boardFlipped)
        status = ("Starting bot..." if AIThinking and not stockfishReady else
                  "Bot thinking..." if AIThinking else (
            "Your turn" if humanTurn else "Bot to move")
                  )
        drawGameState(screen, gs, validMoves, squareSelected, status, hoveredSquare)
        if gameOver:
            playAgainRect = drawEndGameText(screen, gameOverText)
        else:
            playAgainRect = None
        if confirmResign:
            drawResignConfirmation(screen)

        clock.tick(MAX_FPS)
        p.display.flip()

    stopStockfishWorker(
        stockfishProcess, stockfishRequestQueue, stockfishResultQueue)

def drawGameState(screen, gs, validMoves, squareSelected, status, hoveredSquare):
    screen.fill((35, 42, 52))
    drawSquare(screen)
    drawLastMove(screen, gs)
    drawCheckedKing(screen, gs)
    highlightSquares(screen, gs, validMoves, squareSelected)
    drawPieces(screen, gs.board)
    drawCoordinates(screen)
    drawMoveLog(screen, gs, status, hoveredSquare)

def drawSquare(screen):
    global colors
    colors = [p.Color(LIGHT_SQUARE_COLOR), p.Color(DARK_SQUARE_COLOR)]
    for screen_row in range(DIMENSION):
        for screen_col in range(DIMENSION):
            color = colors[((screen_row + screen_col) % 2)]
            p.draw.rect(screen, color, p.Rect(
                BOARD_LEFT + screen_col * SQ_SIZE,
                BOARD_TOP + screen_row * SQ_SIZE, SQ_SIZE, SQ_SIZE))

def drawLastMove(screen, gs):
    if not gs.moveLog:
        return
    highlight = p.Surface((SQ_SIZE, SQ_SIZE), p.SRCALPHA)
    highlight.fill((70, 125, 180, 95))
    move = gs.moveLog[-1]
    for row, col in ((move.startRow, move.startCol), (move.endRow, move.endCol)):
        screen_row, screen_col = boardToScreenSquare(row, col, boardFlipped)
        screen.blit(highlight, (BOARD_LEFT + screen_col * SQ_SIZE,
                                BOARD_TOP + screen_row * SQ_SIZE))

def drawCheckedKing(screen, gs):
    if not gs.inCheck:
        return
    row, col = gs.whiteKinglocation if gs.whiteToMove else gs.blackKinglocation
    screen_row, screen_col = boardToScreenSquare(row, col, boardFlipped)
    highlight = p.Surface((SQ_SIZE, SQ_SIZE), p.SRCALPHA)
    highlight.fill((220, 55, 55, 145))
    screen.blit(highlight, (BOARD_LEFT + screen_col * SQ_SIZE,
                            BOARD_TOP + screen_row * SQ_SIZE))

def drawCoordinates(screen):
    font = p.font.SysFont("Arial", max(12, min(20, SQ_SIZE // 3)), bold=True)
    files = "hgfedcba" if boardFlipped else "abcdefgh"
    ranks = "12345678" if boardFlipped else "87654321"
    for screen_col, file_name in enumerate(files):
        label = font.render(file_name, True, p.Color(DARK_SQUARE_COLOR))
        x = BOARD_LEFT + screen_col * SQ_SIZE + (SQ_SIZE - label.get_width()) // 2
        screen.blit(label, (x, BOARD_TOP + BOARD_HEIGHT + 3))
    for screen_row, rank_name in enumerate(ranks):
        label = font.render(rank_name, True, p.Color(DARK_SQUARE_COLOR))
        y = BOARD_TOP + screen_row * SQ_SIZE + (SQ_SIZE - label.get_height()) // 2
        screen.blit(label, (BOARD_LEFT - label.get_width() - 7, y))

def highlightSquares(screen, gs, validMoves, squareSelected):
    if squareSelected != ():
        row, col = squareSelected
        if gs.board[row][col][0] == ('w' if gs.whiteToMove else 'b'):
            s = p.Surface((SQ_SIZE, SQ_SIZE))
            s.set_alpha(100)
            s.fill(p.Color(MOVE_HIGHLIGHT_COLOR))
            screen_row, screen_col = boardToScreenSquare(row, col, boardFlipped)
            screen.blit(s, (BOARD_LEFT + screen_col * SQ_SIZE,
                            BOARD_TOP + screen_row * SQ_SIZE))
            destination = p.Surface((SQ_SIZE, SQ_SIZE), p.SRCALPHA)
            center = (SQ_SIZE // 2, SQ_SIZE // 2)
            for move in validMoves:
                if move.startRow == row and move.startCol == col:
                    screen_row, screen_col = boardToScreenSquare(
                        move.endRow, move.endCol, boardFlipped)
                    destination.fill((0, 0, 0, 0))
                    target = p.Rect(BOARD_LEFT + screen_col * SQ_SIZE,
                                    BOARD_TOP + screen_row * SQ_SIZE,
                                    SQ_SIZE, SQ_SIZE)
                    if gs.board[move.endRow][move.endCol] == "--":
                        p.draw.circle(destination, (40, 50, 45, 105),
                                      center, max(5, SQ_SIZE // 8))
                    else:
                        p.draw.circle(destination, (165, 55, 50, 190),
                                      center, max(8, SQ_SIZE // 2 - 5),
                                      max(2, SQ_SIZE // 18))
                    screen.blit(destination, target.topleft)

def drawPieces(screen, board):
    for row in range(DIMENSION):
        for col in range(DIMENSION):
            piece = board[row][col]
            if piece != "--":
                screen_row, screen_col = boardToScreenSquare(
                    row, col, boardFlipped)
                screen.blit(IMAGES[piece], p.Rect(
                    BOARD_LEFT + screen_col * SQ_SIZE,
                    BOARD_TOP + screen_row * SQ_SIZE, SQ_SIZE, SQ_SIZE))

def drawMoveLog(screen, gs, status, hoveredSquare):
    global RESIGN_RECT
    panel = p.Rect(PANEL_LEFT, 0, MOVE_LOG_PANEL_WIDTH, MOVE_LOG_PANEL_HEIGHT)
    p.draw.rect(screen, (246, 244, 238), panel, border_radius=14)
    p.draw.line(screen, (195, 190, 180), panel.topleft, panel.bottomleft, 2)
    padding = min(18, max(10, MOVE_LOG_PANEL_WIDTH // 16))
    heading_font = p.font.SysFont(
        "Arial", max(16, min(23, MOVE_LOG_PANEL_WIDTH // 10)), bold=True)
    font = p.font.SysFont("Arial", max(12, min(17, SQ_SIZE // 4)))
    small_font = p.font.SysFont("Arial", 14)
    title = heading_font.render("BOT", True, (40, 45, 54))
    screen.blit(title, (PANEL_LEFT + padding, 18))
    color_name = "Black" if boardFlipped else "White"
    screen.blit(small_font.render("YOU", True, (115, 119, 124)),
                (PANEL_LEFT + padding, 57))
    screen.blit(font.render(color_name, True, (40, 45, 54)),
                (PANEL_LEFT + padding, 76))
    status_color = (45, 125, 78) if status == "Your turn" else (87, 94, 103)
    status_label = small_font.render(status.upper(), True, status_color)
    screen.blit(status_label, (PANEL_LEFT + padding, 106))
    if hoveredSquare is not None:
        notation = (Move.colsToFiles[hoveredSquare[1]] +
                    Move.rowsToRanks[hoveredSquare[0]])
        screen.blit(small_font.render("Square " + notation, True, (70, 76, 86)),
                    (PANEL_LEFT + padding, 130))

    p.draw.line(screen, (218, 215, 207), (PANEL_LEFT + padding, 160),
                (PANEL_LEFT + MOVE_LOG_PANEL_WIDTH - padding, 160), 1)
    screen.blit(small_font.render("MOVE HISTORY", True, (115, 119, 124)),
                (PANEL_LEFT + padding, 174))
    y = 200
    line_height = max(18, font.get_height() + 5)
    bottom_controls_height = 78
    visible_rows = max(
        0, (MOVE_LOG_PANEL_HEIGHT - y - bottom_controls_height) // line_height)
    first_move = max(0, len(gs.moveLog) - visible_rows * 2)
    first_move -= first_move % 2
    for index in range(first_move, len(gs.moveLog), 2):
        move_text = "{}. {}".format(index // 2 + 1, gs.moveLog[index])
        if index + 1 < len(gs.moveLog):
            move_text += "  {}".format(gs.moveLog[index + 1])
        text = font.render(move_text, True, (40, 45, 54))
        screen.blit(text, (PANEL_LEFT + padding, y))
        y += line_height
    button_width = max(88, MOVE_LOG_PANEL_WIDTH - padding * 2)
    RESIGN_RECT = p.Rect(PANEL_LEFT + padding, MOVE_LOG_PANEL_HEIGHT - 62,
                         button_width, 42)
    p.draw.rect(screen, (151, 62, 58), RESIGN_RECT, border_radius=8)
    button_font = p.font.SysFont("Arial", max(13, min(17, button_width // 8)), bold=True)
    resign_text = button_font.render("RESIGN", True, (255, 250, 246))
    screen.blit(resign_text, resign_text.get_rect(center=RESIGN_RECT.center))

def drawResignConfirmation(screen):
    global CONFIRM_RESIGN_RECT, CANCEL_RESIGN_RECT
    width, height = screen.get_size()
    overlay = p.Surface((width, height), p.SRCALPHA)
    overlay.fill((15, 20, 27, 145))
    screen.blit(overlay, (0, 0))
    dialog_width = min(440, width - 32)
    dialog = p.Rect(0, 0, dialog_width, 210)
    dialog.center = (width // 2, height // 2)
    p.draw.rect(screen, (246, 244, 238), dialog, border_radius=14)
    title = p.font.SysFont("Arial", 25, bold=True).render(
        "Resign this game?", True, (40, 45, 54))
    screen.blit(title, title.get_rect(center=(dialog.centerx, dialog.top + 52)))
    details = p.font.SysFont("Arial", 16).render(
        "The computer will win the game.", True, (85, 88, 94))
    screen.blit(details, details.get_rect(center=(dialog.centerx, dialog.top + 91)))
    button_width = (dialog.width - 54) // 2
    CONFIRM_RESIGN_RECT = p.Rect(dialog.left + 18, dialog.bottom - 68,
                                 button_width, 44)
    CANCEL_RESIGN_RECT = p.Rect(dialog.left + 36 + button_width,
                                dialog.bottom - 68, button_width, 44)
    p.draw.rect(screen, (151, 62, 58), CONFIRM_RESIGN_RECT, border_radius=7)
    p.draw.rect(screen, (220, 220, 215), CANCEL_RESIGN_RECT, border_radius=7)
    font = p.font.SysFont("Arial", 16, bold=True)
    confirm_text = font.render("Resign", True, (255, 250, 246))
    cancel_text = font.render("Keep playing", True, (40, 45, 54))
    screen.blit(confirm_text, confirm_text.get_rect(center=CONFIRM_RESIGN_RECT.center))
    screen.blit(cancel_text, cancel_text.get_rect(center=CANCEL_RESIGN_RECT.center))

def animateMove(move, screen, board, clock):
    global colors
    start_row, start_col = boardToScreenSquare(
        move.startRow, move.startCol, boardFlipped)
    end_row, end_col = boardToScreenSquare(
        move.endRow, move.endCol, boardFlipped)
    deltaRow = end_row - start_row
    deltaCol = end_col - start_col
    framesPerSquare = 5
    frameCount = (abs(deltaRow) + abs(deltaCol)) * framesPerSquare
    for frame in range(frameCount + 1):
        row = start_row + deltaRow * frame / frameCount
        col = start_col + deltaCol * frame / frameCount
        drawSquare(screen)
        drawPieces(screen, board)
        color = colors[(end_row + end_col) % 2]
        endSquare = p.Rect(BOARD_LEFT + end_col * SQ_SIZE,
                           BOARD_TOP + end_row * SQ_SIZE, SQ_SIZE, SQ_SIZE)
        p.draw.rect(screen, color, endSquare)
        if move.pieceCaptured != '--':
            if move.isEnpassantMove:
                captured_row = move.endRow + \
                    1 if move.pieceCaptured[0] == 'b' else move.endRow - 1
                captured_row, captured_col = boardToScreenSquare(
                    captured_row, move.endCol, boardFlipped)
                capture_rect = p.Rect(
                    BOARD_LEFT + captured_col * SQ_SIZE,
                    BOARD_TOP + captured_row * SQ_SIZE, SQ_SIZE, SQ_SIZE)
                screen.blit(IMAGES[move.pieceCaptured], capture_rect)
            else:
                screen.blit(IMAGES[move.pieceCaptured], endSquare)
        screen.blit(IMAGES[move.pieceMoved], p.Rect(
            BOARD_LEFT + col * SQ_SIZE, BOARD_TOP + row * SQ_SIZE, SQ_SIZE, SQ_SIZE))

        p.display.flip()
        clock.tick(240)

def drawEndGameText(screen, text):
    
    font = p.font.SysFont("Times New Roman", 30, False, False)
    
    textObject = font.render(text, True, p.Color('black'))

    text_width = textObject.get_width()
    text_height = textObject.get_height()

    textLocation = p.Rect(0, 0, BOARD_WIDTH, BOARD_HEIGHT).move(
        BOARD_WIDTH/2 - text_width/2, BOARD_HEIGHT/2 - text_height/2)

    screen.blit(textObject, textLocation)

    textObject = font.render(text, 0, p.Color('Black'))
    screen.blit(textObject, textLocation.move(1, 1))
    shade = p.Surface((BOARD_WIDTH, BOARD_HEIGHT), p.SRCALPHA)
    shade.fill((20, 25, 32, 175))
    screen.blit(shade, (BOARD_LEFT, BOARD_TOP))
    label = p.font.SysFont("Arial", max(18, min(30, SQ_SIZE // 2)), bold=True)
    lines = text.split(" - ")
    line_height = label.get_linesize()
    text_top = BOARD_TOP + BOARD_HEIGHT // 2 - line_height * len(lines) // 2 - 20
    for index, line in enumerate(lines):
        end_text = label.render(line, True, (250, 250, 245))
        screen.blit(end_text, end_text.get_rect(
            center=(BOARD_LEFT + BOARD_WIDTH // 2, text_top + index * line_height)))
    button_width = min(240, BOARD_WIDTH - 40)
    button = p.Rect(0, 0, button_width, 52)
    button.center = (BOARD_LEFT + BOARD_WIDTH // 2, BOARD_TOP + BOARD_HEIGHT // 2 + 35)
    p.draw.rect(screen, (232, 222, 189), button, border_radius=8)
    p.draw.rect(screen, (75, 82, 91), button, 2, border_radius=8)
    button_text = p.font.SysFont("Arial", 20, bold=True).render(
        "Play Again", True, (35, 40, 48))
    screen.blit(button_text, button_text.get_rect(center=button.center))
    return button

if __name__ == "__main__":
    main()
