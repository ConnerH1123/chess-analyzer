# Exploratory Data Audit

Generated: 2026-12-11T18:43:41.916360+00:00

## Sample and provenance summary

- Puzzles audited: 5,000
- Games audited: 1,000
- Game scan cap: 5000 MiB; capped: True
- Matching games found in scanned prefix: 1,778,136
- PGN source hash scope: prefix (5,243,000,000 of 30,885,485,643 bytes hashed)

## Puzzle audit

- Rating min / median / max: 1800 / 1905.0 / 2000
- All puzzle ratings in 1800–2000: True
- Distinct themes: 68; theme links: 22,297 (multi-label)
- DailyDate nonempty: 11/5,000; UTC date range: 2021-05-18 to 2026-05-05 (0 malformed)

### Focal theme counts

| Theme | Puzzle rows tagged (% of sample) |
|---|---:|
| quietMove | 296 (5.9%) |
| endgame | 2,289 (45.8%) |
| defensiveMove | 477 (9.5%) |

### Most frequent themes

| Theme | Puzzle rows tagged |
|---|---:|
| middlegame | 2,498 |
| crushing | 2,448 |
| endgame | 2,289 |
| short | 2,269 |
| long | 2,060 |
| advantage | 2,007 |
| master | 746 |
| veryLong | 581 |
| fork | 564 |
| sacrifice | 529 |
| defensiveMove | 477 |
| mate | 472 |
| advancedPawn | 413 |
| pin | 410 |
| kingsideAttack | 337 |
| discoveredAttack | 314 |
| quietMove | 296 |
| deflection | 286 |
| attraction | 266 |
| exposedKing | 260 |

### Empty puzzle fields

| Field | Empty rows |
|---|---:|
| PuzzleId | 0 |
| FEN | 0 |
| Moves | 0 |
| Rating | 0 |
| RatingDeviation | 0 |
| Popularity | 0 |
| NbPlays | 0 |
| Themes | 0 |
| GameUrl | 0 |
| OpeningTags | 4,041 |
| DailyDate | 4,989 |

## Game audit

- White Elo min / median / max: 1100 / 1263.0 / 1400
- Black Elo min / median / max: 1100 / 1261.0 / 1400
- All available player ratings in 1100–1400 with both present: True
- Valid dates: 1,000; unknown/invalid: 0; distinct days: 6
- Observed date range: 2026-11-01 to 2026-11-06

### Missing game headers

| Header | Missing rows |
|---|---:|
| Date | 0 |
| WhiteElo | 0 |
| BlackElo | 0 |
| TimeControl | 0 |
| Result | 0 |
| Event | 0 |
| ECO | 0 |

### Most common time controls

| Time control | Games |
|---|---:|
| 600+0 | 233 |
| 300+0 | 220 |
| 180+0 | 203 |
| 180+2 | 136 |
| 300+3 | 109 |
| 600+5 | 57 |
| 900+10 | 15 |
| 1800+0 | 5 |
| 900+0 | 4 |
| 600+3 | 2 |

## Baseline interpretation and limitations

- Puzzle theme counts are descriptive multi-label counts; one puzzle may contribute to several themes.
- Puzzle rating and game player Elo describe different populations and are not paired skill measurements.
- The game sample is a seeded reservoir from the scanned compressed source prefix, not the complete monthly archive.
- The game-source SHA-256 is a prefix hash unless the manifest explicitly says hash_scope=full.
- This audit does not label game positions as quiet, defensive, or endgame decisions and does not estimate study effects.
