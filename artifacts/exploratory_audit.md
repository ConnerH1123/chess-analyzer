# Exploratory Data Audit

Generated: 2026-12-14T19:43:04.582234+00:00

## Sample and provenance summary

- Puzzles audited: 8,000
- Games audited: 1,000
- Game scan cap: 512 MiB; capped: True
- Matching games found in scanned prefix: 698,243
- PGN source hash scope: prefix (536,883,200 of 30,885,485,643 bytes hashed)

## Puzzle audit

- Rating min / median / max: 1200 / 1599.5 / 1999
- All puzzle ratings within requested range [1200, 1999]: True
- Distinct themes: 72; theme links: 35,509 (multi-label)
- DailyDate nonempty: 4/8,000; UTC date range: 2021-09-20 to 2026-09-19 (0 malformed)

### Focal theme counts

| Theme | Puzzle rows tagged (% of sample) |
|---|---:|
| quietMove | 262 (3.3%) |
| endgame | 3,759 (47.0%) |
| defensiveMove | 458 (5.7%) |

### Most frequent themes

| Theme | Puzzle rows tagged |
|---|---:|
| short | 4,280 |
| middlegame | 3,836 |
| endgame | 3,759 |
| crushing | 3,477 |
| advantage | 2,923 |
| long | 2,683 |
| mate | 1,494 |
| master | 1,079 |
| fork | 1,063 |
| mateIn2 | 779 |
| sacrifice | 720 |
| pin | 641 |
| veryLong | 602 |
| kingsideAttack | 582 |
| advancedPawn | 573 |
| deflection | 474 |
| discoveredAttack | 463 |
| attraction | 460 |
| defensiveMove | 458 |
| opening | 405 |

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
| OpeningTags | 6,368 |
| DailyDate | 7,996 |

## Game audit

- White Elo min / median / max: 1200 / 1596.0 / 1998
- Black Elo min / median / max: 1200 / 1608.0 / 1997
- All available player ratings within requested range [1200, 1999] with both present: True
- Valid dates: 1,000; unknown/invalid: 0; distinct days: 1
- Observed date range: 2026-11-01 to 2026-11-01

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
| 180+0 | 309 |
| 600+0 | 212 |
| 300+0 | 176 |
| 180+2 | 132 |
| 300+3 | 69 |
| 600+5 | 47 |
| 900+10 | 11 |
| 1800+0 | 7 |
| 1500+0 | 6 |
| 900+0 | 4 |

## Baseline interpretation and limitations

- Puzzle theme counts are descriptive multi-label counts; one puzzle may contribute to several themes.
- Puzzle rating and game player Elo describe different populations and are not paired skill measurements.
- The game sample is a seeded reservoir from the scanned compressed source prefix, not the complete monthly archive.
- The game-source SHA-256 is a prefix hash unless the manifest explicitly says hash_scope=full.
- This audit does not label game positions as quiet, defensive, or endgame decisions and does not estimate study effects.
