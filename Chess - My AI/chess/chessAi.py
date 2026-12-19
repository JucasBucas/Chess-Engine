import random
pieceScore = {"K": 100, "Q": 9, "R": 5, "B": 3, "N": 3, "p": 1}  

knightScores = [[1, 1, 1, 1, 1, 1, 1, 1],
                [1, 2, 2, 2, 2, 2, 2, 1],
                [1, 2, 3, 3, 3, 3, 2, 1],
                [1, 2, 3, 4, 4, 3, 2, 1],
                [1, 2, 3, 4, 4, 3, 2, 1],
                [1, 2, 3, 3, 3, 3, 2, 1],
                [1, 2, 2, 2, 2, 2, 2, 1],
                [1, 1, 1, 1, 1, 1, 1, 1]]

bishopScores = [[4, 3, 2, 1, 1, 2, 3, 4],
                [3, 4, 3, 2, 2, 3, 4, 3],
                [2, 3, 4, 3, 3, 4, 3, 2],
                [1, 2, 3, 4, 4, 3, 2, 1],
                [1, 2, 3, 4, 4, 3, 2, 1],
                [2, 3, 4, 3, 3, 4, 3, 2],
                [3, 4, 3, 2, 2, 3, 4, 3],
                [4, 3, 2, 1, 1, 2, 3, 4]]

queenScores = [[1, 1, 1, 3, 1, 1, 1, 1],
               [1, 2, 3, 3, 3, 1, 1, 1],
               [1, 4, 3, 3, 3, 4, 2, 1],
               [1, 2, 3, 3, 3, 2, 2, 1],
               [1, 2, 3, 3, 3, 2, 2, 1],
               [1, 4, 3, 3, 3, 4, 2, 1],
               [1, 1, 2, 3, 3, 1, 1, 1],
               [1, 1, 1, 3, 1, 1, 1, 1]]

rookScores = [[4, 3, 4, 4, 4, 4, 3, 4],
              [4, 4, 4, 4, 4, 4, 4, 4],
              [1, 1, 2, 3, 3, 2, 1, 1],
              [1, 2, 3, 4, 4, 3, 2, 1],
              [1, 2, 3, 4, 4, 3, 2, 1],
              [1, 1, 2, 2, 2, 2, 1, 1],
              [4, 4, 4, 4, 4, 4, 4, 4],
              [4, 3, 2, 1, 1, 2, 3, 4]]

whitePawnScores = [[8, 8, 8, 8, 8, 8, 8, 8],
                   [8, 8, 8, 8, 8, 8, 8, 8],
                   [5, 6, 6, 7, 7, 6, 6, 5],
                   [2, 3, 3, 5, 5, 3, 3, 2],
                   [1, 2, 3, 4, 4, 3, 2, 1],
                   [1, 1, 2, 3, 3, 2, 1, 1],
                   [1, 1, 1, 0, 0, 1, 1, 1],
                   [0, 0, 0, 0, 0, 0, 0, 0]]

blackPawnScores = [[0, 0, 0, 0, 0, 0, 0, 0],
                   [1, 1, 1, 0, 0, 1, 1, 1],
                   [1, 1, 2, 3, 3, 2, 1, 1],
                   [1, 2, 3, 4, 4, 3, 2, 1],
                   [2, 3, 3, 5, 5, 3, 3, 2],
                   [5, 6, 6, 7, 7, 6, 6, 5],
                   [8, 8, 8, 8, 8, 8, 8, 8],
                   [8, 8, 8, 8, 8, 8, 8, 8]]

piecePositionScores = {"N": knightScores, "B": bishopScores, "Q": queenScores,
                       "R": rookScores, "wp": whitePawnScores, "bp": blackPawnScores}

CHECKMATE = 1000
STALEMATE = 0
DEPTH = 4
def findRandomMoves(validMoves):
    return validMoves[random.randint(0, len(validMoves) - 1)]

def findBestMove(gs, validMoves, returnQueue):
    returnQueue.put(chooseBestMove(gs, validMoves))

def chooseBestMove(gs, validMoves):
    global nextMove
    nextMove = None
    random.shuffle(validMoves)
    turnMultiplier = 1 if gs.whiteToMove else -1

    findMoveNegaMaxAlphaBeta(gs, validMoves, DEPTH, -
                             CHECKMATE, CHECKMATE, turnMultiplier)
    return nextMove

def customAIWorker(requestQueue, resultQueue):
    resultQueue.put((None, None))
    while True:
        request = requestQueue.get()
        if request is None:
            return
        request_id, game_state, valid_moves = request
        selected_move = chooseBestMove(game_state, valid_moves)
        if selected_move is None:
            raise RuntimeError("The custom search returned no move for a non-terminal position.")
        resultQueue.put((request_id, selected_move))

def findMoveNegaMaxAlphaBeta(gs, validMoves, depth, alpha, beta, turnMultiplier):
    global nextMove
    if not validMoves:
        return -CHECKMATE if gs.checkmate else STALEMATE
    if depth == 0:
        return quiescenceSearch(gs, validMoves, alpha, beta, turnMultiplier)

    maxScore = -CHECKMATE
    orderedMoves = sorted(validMoves, key=moveOrderScore, reverse=True)
    for move in orderedMoves:
        gs.makeMove(move)
        nextMoves = gs.getValidMoves()  
        
        score = - \
            findMoveNegaMaxAlphaBeta(
                gs, nextMoves, depth-1, -beta, -alpha, -turnMultiplier)
        if score > maxScore:
            maxScore = score
            if depth == DEPTH:
                nextMove = move
        gs.undoMove()
        if maxScore > alpha:
            alpha = maxScore  
        if alpha >= beta:  
            break
    return maxScore

def moveOrderScore(move):
    score = 0
    if move.pieceCaptured != '--':
        score += 10 * pieceScore[move.pieceCaptured[1]] - pieceScore[move.pieceMoved[1]]
    if move.isPawnPromotion:
        score += 800
    return score

def quiescenceSearch(gs, validMoves, alpha, beta, turnMultiplier, remaining=3):
    if not validMoves:
        return -CHECKMATE if gs.checkmate else STALEMATE

    in_check = gs.inCheck
    stand_pat = turnMultiplier * scoreBoard(gs)
    if remaining == 0:
        return stand_pat
    if not in_check:
        if stand_pat >= beta:
            return beta
        alpha = max(alpha, stand_pat)
        best_score = stand_pat
        candidate_moves = [move for move in validMoves
                           if move.pieceCaptured != '--' or move.isPawnPromotion]
    else:
        best_score = -CHECKMATE
        candidate_moves = validMoves

    candidate_moves.sort(key=moveOrderScore, reverse=True)
    for move in candidate_moves:
        gs.makeMove(move)
        next_moves = gs.getValidMoves()
        score = -quiescenceSearch(
            gs, next_moves, -beta, -alpha, -turnMultiplier, remaining - 1)
        gs.undoMove()
        best_score = max(best_score, score)
        alpha = max(alpha, score)
        if alpha >= beta:
            break
    return best_score

def scoreBoard(gs):
    if gs.checkmate:
        if gs.whiteToMove:
            return -CHECKMATE  
        else:
            return CHECKMATE  
    elif gs.stalemate:
        return STALEMATE

    score = 0
    white_king_pos = None
    black_king_pos = None
    for row in range(len(gs.board)):
        for col in range(len(gs.board[row])):
            square = gs.board[row][col]
            if square != "--":
                piecePositionScore = 0
                
                if square[1] != "K":
                    if square[1] == "p":
                        piecePositionScore = piecePositionScores[square][row][col]
                    else:
                        piecePositionScore = piecePositionScores[square[1]][row][col]
                if square[0] == 'w':
                    score += pieceScore[square[1]] + piecePositionScore * .1
                elif square[0] == 'b':
                    score -= pieceScore[square[1]] + piecePositionScore * .1
                
                if square == 'wK':
                    white_king_pos = (row, col)
                elif square == 'bK':
                    black_king_pos = (row, col)

    def king_safety(board, king_pos, color):
        if king_pos is None:
            return 0
        penalty = 0
        directions = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
        for dr, dc in directions:
            r, c = king_pos[0] + dr, king_pos[1] + dc
            if 0 <= r < 8 and 0 <= c < 8:
                neighbor = board[r][c]
                if neighbor == '--' or (neighbor[0] != color and neighbor != '--'):
                    penalty += 2  
        return penalty

    score -= king_safety(gs.board, white_king_pos, 'w')
    score += king_safety(gs.board, black_king_pos, 'b')

    return score
