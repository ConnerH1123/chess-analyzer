# Weak position-label supervision comparison

## Decision result

On 1,558 held-out auto-labeled solver positions, the hybrid position-supervised model achieved 271/1,558 exact tag-set matches (17.4%), compared with 281/1,558 (18.0%) for the existing sequence model. The change was -0.6 percentage points.

Top-1 label-in-set accuracy was 21.1% for the hybrid model and 23.4% for the sequence model. Micro-F1 was 0.236 versus 0.240; supported-label macro-F1 was 0.022 versus 0.021.

The position-label prevalence baseline exact-set accuracy was 19.5%. The paired leakage-group bootstrap 95% interval for the exact-set accuracy change was [-1.9, +0.5] percentage points, which includes zero; this run does not establish an improvement.

## Interpretation and limits

The reference labels are deterministic weak auto-fills derived from puzzle-level tags and sequence structure. This comparison tests whether the model learns those assignments on held-out puzzle groups; it does not measure independently verified local tactic accuracy, chess optimality, or transfer to ordinary games.

The hybrid model retains the original puzzle-level noisy-OR objective so all 41 tactics are seen in training, and adds class-balanced direct loss only for auto-labeled training positions. Unlabeled positions receive no direct position loss. The split is the existing leakage-group split, and the sequence baseline and hybrid model are evaluated on the same held-out auto-labeled positions.

## Metrics

| Model | Exact set | Top-1 in set | Micro-F1 | Supported-label macro-F1 |
|---|---:|---:|---:|---:|
| Sequence model | 18.0% | 23.4% | 0.240 | 0.021 |
| Hybrid position-supervised | 17.4% | 21.1% | 0.236 | 0.022 |
| Position-label prevalence baseline | 19.5% | 19.5% | 0.194 | 0.008 |

Per-label support and metrics are in the JSON report. The model and held-out position scores are adjacent artifacts.
