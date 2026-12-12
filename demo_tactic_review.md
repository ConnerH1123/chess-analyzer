# Tactic candidate review: Leonek67 vs takebacktheknight

- **Input:** `demo.pgn`
- **Result:** 0-1
- **Date:** 2026.11.01
- **Positions with model tactic candidates:** 7 / 8
- **Model:** `C:\Users\conne\OneDrive\Desktop\cs180\Semester Project\artifacts\autofill_position_supervision\autofill_position_detector.joblib`; minimum score 0.12, relative threshold 0.75, up to 3 labels
- **Review side:** both
- **Stockfish:** `C:\Users\conne\OneDrive\Desktop\cs180\Semester Project\stockfish\stockfish-windows-x86-64-universal.exe` at depth 12, MultiPV 3

> This is an exploratory aid, not a validated tactic detector. Model scores are uncalibrated. A tactic label is not linked to a verified move, and engine lines do not prove that a tactic exists or that a played move was objectively best.

## Ply 1 — White to move (1.)

- **Played:** `e4` (`e2e4`)
- **Position (FEN):** `rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1`

```text
  -----------------
8 |♜|♞|♝|♛|♚|♝|♞|♜|
  -----------------
7 |♟|♟|♟|♟|♟|♟|♟|♟|
  -----------------
6 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
5 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
4 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
3 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
2 |♙|♙|♙|♙|♙|♙|♙|♙|
  -----------------
1 |♖|♘|♗|♕|♔|♗|♘|♖|
  -----------------
   a b c d e f g h
```
- **Candidate tactic labels:** `fork` (score 0.125)
- **Stockfish candidate lines:**
  - `e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Bc5 Nxc6 bxc6` (evaluation +0.30 pawns from side-to-move perspective)
  - `Nf3 Nf6 c4 e6 d4 d5 Nc3 Bb4 Bd2 O-O e3 c5 cxd5 exd5` (evaluation +0.17 pawns from side-to-move perspective)
  - `d4 d5 Nf3 Nf6 c4 e6 Nc3 Nbd7 e3 Be7 a3 O-O` (evaluation +0.15 pawns from side-to-move perspective)
- **Engine comparison for played move:** +0.30 pawns; top-line score +0.30; difference 0.00 pawns at this search depth. This is search-dependent, not a tactic verdict.

## Ply 2 — Black to move (1....)

- **Played:** `e5` (`e7e5`)
- **Position (FEN):** `rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1`

```text
  -----------------
8 |♜|♞|♝|♛|♚|♝|♞|♜|
  -----------------
7 |♟|♟|♟|♟|♟|♟|♟|♟|
  -----------------
6 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
5 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
4 |⭘|⭘|⭘|⭘|♙|⭘|⭘|⭘|
  -----------------
3 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
2 |♙|♙|♙|♙|⭘|♙|♙|♙|
  -----------------
1 |♖|♘|♗|♕|♔|♗|♘|♖|
  -----------------
   a b c d e f g h
```
- **Candidate tactic labels:** `fork` (score 0.125)
- **Stockfish candidate lines:**
  - `c5 Nf3 d6 Nc3 Nf6 d4 cxd4 Qxd4` (evaluation -0.32 pawns from side-to-move perspective)
  - `e5 Nf3 d6 Bc4 Be7 d4 exd4 Nxd4 Nf6 Nc3 O-O` (evaluation -0.41 pawns from side-to-move perspective)
  - `d6 d4 Nf6 Bd3 g6 h3` (evaluation -0.46 pawns from side-to-move perspective)
- **Engine comparison for played move:** -0.41 pawns; top-line score -0.32; difference 0.09 pawns at this search depth. This is search-dependent, not a tactic verdict.

## Ply 3 — White to move (2.)

- **Played:** `Qh5` (`d1h5`)
- **Position (FEN):** `rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2`

```text
  -----------------
8 |♜|♞|♝|♛|♚|♝|♞|♜|
  -----------------
7 |♟|♟|♟|♟|⭘|♟|♟|♟|
  -----------------
6 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
5 |⭘|⭘|⭘|⭘|♟|⭘|⭘|⭘|
  -----------------
4 |⭘|⭘|⭘|⭘|♙|⭘|⭘|⭘|
  -----------------
3 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
2 |♙|♙|♙|♙|⭘|♙|♙|♙|
  -----------------
1 |♖|♘|♗|♕|♔|♗|♘|♖|
  -----------------
   a b c d e f g h
```
- **Candidate tactic labels:** `fork` (score 0.125)
- **Stockfish candidate lines:**
  - `Nf3 Nc6 Bb5 a6 Ba4 d6 d4 b5 Bb3 exd4 Nxd4 Nxd4 Qxd4` (evaluation +0.27 pawns from side-to-move perspective)
  - `Nc3 Nc6 Nf3 Nf6 Bb5 Bd6 d4 exd4 Nxd4 O-O Be2` (evaluation +0.17 pawns from side-to-move perspective)
  - `d4 exd4 Nf3 Bc5 Nxd4 Nf6 Nc3 O-O` (evaluation +0.03 pawns from side-to-move perspective)
- **Engine comparison for played move:** -0.44 pawns; top-line score +0.27; difference 0.71 pawns at this search depth. This is search-dependent, not a tactic verdict.

## Ply 4 — Black to move (2....)

- **Played:** `Nf6` (`g8f6`)
- **Position (FEN):** `rnbqkbnr/pppp1ppp/8/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2`

```text
  -----------------
8 |♜|♞|♝|♛|♚|♝|♞|♜|
  -----------------
7 |♟|♟|♟|♟|⭘|♟|♟|♟|
  -----------------
6 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
5 |⭘|⭘|⭘|⭘|♟|⭘|⭘|♕|
  -----------------
4 |⭘|⭘|⭘|⭘|♙|⭘|⭘|⭘|
  -----------------
3 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
2 |♙|♙|♙|♙|⭘|♙|♙|♙|
  -----------------
1 |♖|♘|♗|⭘|♔|♗|♘|♖|
  -----------------
   a b c d e f g h
```
- **Candidate tactic labels:** `fork` (score 0.124)
- **Stockfish candidate lines:**
  - `Nc6 Bc4 g6 Qd1 Nf6 Nc3 Bg7 d3 Nd4 Nce2 O-O Nxd4` (evaluation +0.44 pawns from side-to-move perspective)
  - `d6 Bc4 g6 Qd1 Nf6 d3 Bg7 Ne2 c6 Bb3 a5 a4 O-O h3` (evaluation +0.37 pawns from side-to-move perspective)
  - `Qe7 Bc4 Nc6 Qd1 Nf6 Nc3 Nd4 Nf3 d6 h3 c6 O-O b5 Be2 Nxe2+ Qxe2` (evaluation +0.19 pawns from side-to-move perspective)
- **Engine comparison for played move:** +0.13 pawns; top-line score +0.44; difference 0.31 pawns at this search depth. This is search-dependent, not a tactic verdict.

## Ply 5 — White to move (3.)

- **Played:** `Bb5` (`f1b5`)
- **Position (FEN):** `rnbqkb1r/pppp1ppp/5n2/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR w KQkq - 2 3`

```text
  -----------------
8 |♜|♞|♝|♛|♚|♝|⭘|♜|
  -----------------
7 |♟|♟|♟|♟|⭘|♟|♟|♟|
  -----------------
6 |⭘|⭘|⭘|⭘|⭘|♞|⭘|⭘|
  -----------------
5 |⭘|⭘|⭘|⭘|♟|⭘|⭘|♕|
  -----------------
4 |⭘|⭘|⭘|⭘|♙|⭘|⭘|⭘|
  -----------------
3 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
2 |♙|♙|♙|♙|⭘|♙|♙|♙|
  -----------------
1 |♖|♘|♗|⭘|♔|♗|♘|♖|
  -----------------
   a b c d e f g h
```
- **Candidate tactic labels:** `fork` (score 0.124)
- **Stockfish candidate lines:**
  - `Qxe5+ Be7 Qf4 O-O Nc3 Nc6 Be2 d5 e5 Ne8 d4 f6 exf6 Bd6` (evaluation -0.14 pawns from side-to-move perspective)
  - `Qe2 Be7 d4 exd4 e5 Nd5 Qe4 Nb6 Bd3` (evaluation -1.07 pawns from side-to-move perspective)
  - `Qg5 Nc6 Nc3 Be7 d3` (evaluation -1.76 pawns from side-to-move perspective)
- **Engine comparison for played move:** -8.63 pawns; top-line score -0.14; difference 8.49 pawns at this search depth. This is search-dependent, not a tactic verdict.

## Ply 6 — Black to move (3....)

- **Played:** `Nxh5` (`f6h5`)
- **Position (FEN):** `rnbqkb1r/pppp1ppp/5n2/1B2p2Q/4P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3`

```text
  -----------------
8 |♜|♞|♝|♛|♚|♝|⭘|♜|
  -----------------
7 |♟|♟|♟|♟|⭘|♟|♟|♟|
  -----------------
6 |⭘|⭘|⭘|⭘|⭘|♞|⭘|⭘|
  -----------------
5 |⭘|♗|⭘|⭘|♟|⭘|⭘|♕|
  -----------------
4 |⭘|⭘|⭘|⭘|♙|⭘|⭘|⭘|
  -----------------
3 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
2 |♙|♙|♙|♙|⭘|♙|♙|♙|
  -----------------
1 |♖|♘|♗|⭘|♔|⭘|♘|♖|
  -----------------
   a b c d e f g h
```
- **Candidate tactic labels:** `fork` (score 0.123)
- **Stockfish candidate lines:**
  - `Nxh5 d4 Bb4+ Kf1 Ng3+ hxg3 exd4 e5 Qe7 Rh5` (evaluation +9.26 pawns from side-to-move perspective)
  - `Nc6 Qd1 Nxe4 c3 d5 d3 Nf6 d4 e4` (evaluation +3.04 pawns from side-to-move perspective)
  - `Bd6 Qe2 c6 Bc4 Be7 d4 d5 exd5` (evaluation +0.99 pawns from side-to-move perspective)
- **Engine comparison for played move:** +9.26 pawns; top-line score +9.26; difference 0.00 pawns at this search depth. This is search-dependent, not a tactic verdict.

## Ply 7 — White to move (4.)

- **Played:** `Bxd7+` (`b5d7`)
- **Position (FEN):** `rnbqkb1r/pppp1ppp/8/1B2p2n/4P3/8/PPPP1PPP/RNB1K1NR w KQkq - 0 4`

```text
  -----------------
8 |♜|♞|♝|♛|♚|♝|⭘|♜|
  -----------------
7 |♟|♟|♟|♟|⭘|♟|♟|♟|
  -----------------
6 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
5 |⭘|♗|⭘|⭘|♟|⭘|⭘|♞|
  -----------------
4 |⭘|⭘|⭘|⭘|♙|⭘|⭘|⭘|
  -----------------
3 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
2 |♙|♙|♙|♙|⭘|♙|♙|♙|
  -----------------
1 |♖|♘|♗|⭘|♔|⭘|♘|♖|
  -----------------
   a b c d e f g h
```
- **Candidate tactic labels:** `fork` (score 0.122)
- **Stockfish candidate lines:**
  - `d4 Nf4 Kd1 Nxg2 dxe5 Qh4 Be2 Qxf2` (evaluation -8.20 pawns from side-to-move perspective)
  - `Bf1 Nf4 g3 d5 Bb5+ c6 Bf1 Bg4 exd5 Nd3+ Bxd3 cxd5` (evaluation -8.79 pawns from side-to-move perspective)
  - `Nc3 Nf4 d4 Nxg2+ Kd1 Nh4 dxe5 a6 Bf1 d5 Be2 dxe4+ Ke1` (evaluation -8.80 pawns from side-to-move perspective)
- **Engine comparison for played move:** -10.27 pawns; top-line score -8.20; difference 2.07 pawns at this search depth. This is search-dependent, not a tactic verdict.

## Ply 8 — Black to move (4....)

- **Played:** `Qxd7` (`d8d7`)
- **Position (FEN):** `rnbqkb1r/pppB1ppp/8/4p2n/4P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4`

```text
  -----------------
8 |♜|♞|♝|♛|♚|♝|⭘|♜|
  -----------------
7 |♟|♟|♟|♗|⭘|♟|♟|♟|
  -----------------
6 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
5 |⭘|⭘|⭘|⭘|♟|⭘|⭘|♞|
  -----------------
4 |⭘|⭘|⭘|⭘|♙|⭘|⭘|⭘|
  -----------------
3 |⭘|⭘|⭘|⭘|⭘|⭘|⭘|⭘|
  -----------------
2 |♙|♙|♙|♙|⭘|♙|♙|♙|
  -----------------
1 |♖|♘|♗|⭘|♔|⭘|♘|♖|
  -----------------
   a b c d e f g h
```
- **Candidate tactic labels:** no label passed the screening threshold (abstained)
- **Stockfish candidate lines:**
  - `Qxd7 Nf3 Bd6 Nc3 Nf6 Nxe5 Bxe5 Kd1 Bd6` (evaluation +10.71 pawns from side-to-move perspective)
  - `Bxd7 Nf3 Nf4 Nxe5 Nxg2+ Kf1 Nh4 Ke1 a6` (evaluation +10.37 pawns from side-to-move perspective)
  - `Kxd7 Nc3 Qe8 Nf3 Bd6 Na4 Nf4` (evaluation +10.35 pawns from side-to-move perspective)
- **Engine comparison for played move:** +10.71 pawns; top-line score +10.71; difference 0.00 pawns at this search depth. This is search-dependent, not a tactic verdict.

## How to read this report

The model only screens positions using patterns learned from puzzle-derived labels. A candidate label means ‘inspect this position,’ not ‘this tactic is definitely present.’ Stockfish lines show moves it searched at the stated depth and may help direct review; they are neither exhaustive nor proof of a tactic. Scores are from the side-to-move perspective. No rating or player-strength judgment is made.
