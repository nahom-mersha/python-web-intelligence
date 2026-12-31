# Synthetic Human Feedback — Experiment Results

For dataset generation, approved features, and model methodology, see [dashboard and human feedback](dashboard-and-human-feedback.md).

## Objective

Evaluate whether machine-learning models can learn patterns from synthetic human assessments of news articles. The experiment is a proof of concept for the Python News Intelligence project; it does not replace the existing deterministic relevance-scoring system.

## Dataset

- **Records:** 1,000 synthetic article-feedback records.
- **Labels:** 483 Relevant, 478 Irrelevant, 39 Skip.
- **Classification/regression records:** 961 (Skip records are excluded).
- **Input features:** Eight application-derived features, including the automated relevance score, relevant-keyword count, and six category indicators.
- **Targets:** `human_label` for classification and `human_score` (0–100) for regression. Skip records have no numerical human score and are excluded from regression.

All labels and scores are simulated. Results therefore measure how well models learn the synthetic reviewer simulator, not how well they predict real reviewers.

The saved PyTorch notebook output contains the metrics below. The saved Random Forest notebook output ends at a local Windows Application Control import error; its Random Forest, baseline, and threshold numbers are retained from the separately recorded experiment results and are not reproduced in that notebook's saved output.

## Experiments and current results

### Random Forest — 80/20 split

| Task / metric | Random Forest | Dummy baseline |
|---|---:|---:|
| Classification accuracy | 53.9% | 50.3% |
| Classification precision | 55.3% | 50.3% |
| Classification recall | 43.3% | 100.0% |
| Classification F1 | 48.6% | 66.9% |
| Regression MAE | 15.03 | 17.97 |
| Regression RMSE | 18.13 | 21.64 |
| Regression R² | 0.287 | -0.017 |

**Initial interpretation:** The classifier improves accuracy and precision slightly over the majority-class baseline, but its F1 score is lower. The regressor improves on the mean-prediction baseline across the reported regression metrics.

#### PyTorch feed-forward neural networks — 80/20 split

Both neural networks use the same eight input features and the same 80/20 train/test partitions as the Random Forest experiments. Features are standardised using scalers fitted on the training partitions only.

| Task / metric | PyTorch |
|---|---:|
| Classification accuracy | 53.9% |
| Classification precision | 55.9% |
| Classification recall | 39.2% |
| Classification F1 | 46.1% |
| Regression MAE | 16.24 |
| Regression RMSE | 20.01 |
| Regression R² | 0.131 |

- Classification confusion matrix: `[[66, 30], [59, 38]]` (rows: actual Irrelevant, Relevant; columns: predicted Irrelevant, Relevant).
- Classification and regression each used 768 training and 193 test records.

**Comparison with Random Forest:** Accuracy is identical at 53.9%. PyTorch has slightly higher precision, while Random Forest has higher recall and F1. Random Forest also performs better on all three regression metrics (lower MAE and RMSE, higher R²). These results do not establish that one model family is generally superior; they describe this particular synthetic dataset, split, and set of demonstration configurations.

## Threshold-based classification — 60/20/20 split

A Random Forest regressor is trained on the training partition. A threshold is selected using validation F1, then evaluated on the final test partition.

- **Training / validation / test:** 576 / 192 / 193 records.
- **Selected threshold:** 60.
- **Validation F1 at selected threshold:** 0.693.
- **Final test accuracy:** 63.2% (122/193).
- **Final test precision (Relevant):** 0.61.
- **Final test recall (Relevant):** 0.71.
- **Final test F1 (Relevant):** 0.66.
- **Confusion matrix:** `[[54, 43], [28, 68]]` (rows: actual Irrelevant, Relevant; columns: predicted Irrelevant, Relevant).

The selected threshold gives a higher recall for Relevant than for Irrelevant, with some Irrelevant articles incorrectly classified as Relevant.

**Evaluation caveat:** An earlier exploratory threshold analysis used the original 80/20 test partition before the 60/20/20 experiment was introduced. The final partition was held out from threshold selection in the 60/20/20 experiment, but it should not be described as completely unseen throughout the overall analysis.

## Model configuration

- Random Forest classifier and regressor: 200 trees, maximum depth 5, random seed `20261231`, `n_jobs=1`.
- The classification split is stratified; the regression split is random.
- The threshold experiment uses a separate 60/20/20 split and selects the threshold on validation data.
- Dummy baselines provide simple reference points.

## Limitations and next steps

- Synthetic feedback cannot establish real-world reviewer agreement or production performance.
- Results depend on the synthetic reviewer simulator and the selected features.
- The threshold experiment has the evaluation-history caveat described above.
- The experiments cover Random Forest and PyTorch classification and regression, but the configurations were not tuned.
- Future validation should use real human assessments collected through the application's feedback workflow.

## Conclusion so far

The experiments show that machine-learning models can learn some patterns in the synthetic feedback data.

Random Forest outperformed the PyTorch networks on the regression task and achieved a higher F1 score for direct classification, although both classifiers had identical accuracy. Threshold-based classification provided another promising approach within the synthetic experiment.

These results demonstrate technical feasibility on simulated data, not real-world reviewer agreement or production readiness. Validation with actual human feedback is required before drawing conclusions about practical effectiveness.
