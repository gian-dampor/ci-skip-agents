"""
Classifier 2: four classifier variants, scored per repo for a Scott-Knott ESD ranking.
Trained on human_train.csv, tested on human_test.csv and agent_test.csv.

THE FOUR CLASSIFIERS
  C1_paper  - Classifier 1 features, paper settings (fully grown trees, 20:1 weight)
  C1_tuned  - Classifier 1 features, leaf size and weight tuned on validation
  C2_paper  - Classifier 2 features, paper settings
  C2_tuned  - Classifier 2 features, tuned on validation (flags dropped if they don't help)

KEPT FROM THE PAPER (SmartBuildSkip)
  - Random forest, trained to catch FIRST failures (subsequent failures removed from training).
  - Two-phase strategy: phase 1 = the classifier decides; phase 2 = after a failed build,
    every following build is predicted to fail until one passes.

SET-UP
  1. Validation split: the newest 10 % of human_train.csv (by author_date) is held out.
     Every model is trained on the older 90 % ("sub-train"). All tuning and threshold choices
     are made on validation; the test sets are only used at the end.
  2. Tuning: min_samples_leaf and class weight are tuned on a grid, picked by first-failure
     PR-AUC on validation. The paper setting (leaf 1, 20:1) is kept as a baseline.
     For Classifier 2, the flags (doc_only, source_changed) are dropped if validation PR-AUC
     does not fall by more than FLAG_TOLERANCE without them.
  3. Threshold: for each classifier, the threshold that reaches RECALL_TARGET (0.68) on
     validation first failures. A build is predicted to fail if P(fail) >= threshold.
  4. Scoring per repo, two targets, same threshold and same measures:
       first failures - phase 1 only; builds right after a failure are left out
       all failures   - phase 1 + phase 2; every build
     Precision, recall and F1 of the failing class are computed per repo.
  5. Repo filter: a repo is used only if it has at least MIN_BUILDS builds, MIN_FAILURES
     failures and MIN_PASSES passes in BOTH the human and the agent test set (per target).
     The filter depends only on the data, so all four classifiers use the same repos.
  6. The per-repo F1 scores are saved for scott_knott.R, which ranks the four classifiers.

CHANGES MADE ON TOP OF THE CLEANED, SPLIT FILES (nothing is written back to them)
  - author_date parsed as a date; rows re-sorted by repo, author_date, sha.
  - New columns: churn (= additions + deletions), is_pr (source == "pr"),
    commit_index with push commits set to -1, prev_failed, subsequent_failure.
  - The label is any_failure as it is in the file (1 = CI failed).

OUTPUT
  tuning_v2b.csv                       validation PR-AUC of every grid setting
  chosen_settings_v2b.csv              chosen leaf size, weight, features and threshold
  c2_test_predictions_per_build.csv    every test build, every classifier, with predictions
  c2_per_repo_scores_all_repos.csv     precision / recall / F1 for every repo
  c2_per_repo_f1_for_scott_knott.csv   filtered repos only; input for scott_knott.R
  c2_per_repo_medians.csv              median per-repo scores per classifier

Needs: pandas, numpy, scikit-learn.
"""

import numpy as np
import os
import pandas as pd
os.makedirs("results/rq4_results", exist_ok=True)
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (precision_score, recall_score, f1_score,
                             average_precision_score, precision_recall_curve)


# =============================================================================
# 1. SETTINGS
# =============================================================================
SEED           = 42
N_TREES        = 100                          # same as Classifier 1
LEAF_GRID      = [1, 20, 50, 100, 200, 500]   # 1 = fully grown trees (paper setting)
WEIGHT_GRID    = [5, 20, 50]                  # failing : passing; 20 = paper (§3)
PAPER_SETTING  = (1, 20)                      # (min_samples_leaf, weight)
FLAG_TOLERANCE = 0.001                        # max validation PR-AUC loss accepted to drop flags
RECALL_TARGET  = 0.68                         # first-failure recall the threshold aims for

MIN_BUILDS   = 10                             # repo filter, per test set and target
MIN_FAILURES = 3
MIN_PASSES   = 1

C1_FEATURES = ["churn", "cat_source", "cat_test"]          # paper's SC, FC, TC
FLAGS = ["doc_only", "source_changed"]
C2_FEATURES = [
    # size of the change
    "additions", "deletions", "churn", "n_files",
    # files changed per category
    "cat_source", "cat_test", "cat_doc", "cat_config", "cat_ci", "cat_other",
    # kind of change
    "doc_only", "source_changed",
    # context
    "is_pr", "commit_index",
]


# =============================================================================
# 2. LOAD THE CLEANED FILES AND ADD THE HELPER COLUMNS
# =============================================================================
def load(path):
    df = pd.read_csv(path, low_memory=False)

    # parse dates and fix the order within each repo
    df["author_date"] = pd.to_datetime(df["author_date"], utc=True)
    df = df.sort_values(["repo", "author_date", "sha"]).reset_index(drop=True)

    # feature columns
    df["is_pr"] = (df["source"] == "pr").astype(int)               # 1 = PR, 0 = push
    df["commit_index"] = df["commit_index"].fillna(-1)             # push commits have no PR
    df["churn"] = df["additions"] + df["deletions"]                # Classifier 1's SC

    # helper columns for first vs subsequent failures (not features)
    prev = df.groupby("repo")["any_failure"].shift(1).fillna(0).astype(int)
    df["prev_failed"] = prev
    df["subsequent_failure"] = ((df["any_failure"] == 1) & (prev == 1)).astype(int)
    return df


train     = load("data/rq4/human_train.csv")
test_sets = {"human": load("data/rq4/human_test.csv"), "agent": load("data/rq4/agent_test.csv")}


# =============================================================================
# 3. VALIDATION SPLIT
#    Newest 10 % of human_train.csv = validation; older 90 % = sub-train.
#    Subsequent failures are removed so the models learn and are judged on first failures.
# =============================================================================
cut = train["author_date"].quantile(0.9)
sub = train[train["author_date"] <  cut]
val = train[train["author_date"] >= cut]
sub_fit   = sub[sub["subsequent_failure"] == 0]
val_first = val[val["subsequent_failure"] == 0]
yv = val_first["any_failure"].to_numpy(int)
print(f"validation cutoff {cut}: sub-train {len(sub):,} rows, validation {len(val):,} rows",
      flush=True)


def X(df, features):
    return df[features].to_numpy(float)


def fit(features, leaf, weight):
    m = RandomForestClassifier(
        n_estimators=N_TREES,
        min_samples_leaf=leaf,
        class_weight={0: 1, 1: weight},
        random_state=SEED,
        n_jobs=-1,
    )
    m.fit(X(sub_fit, features), sub_fit["any_failure"].to_numpy(int))
    return m


def p_fail(model, df, features):
    return model.predict_proba(X(df, features))[:, list(model.classes_).index(1)]


# =============================================================================
# 4. TUNING ON VALIDATION
#    Every (leaf, weight) on the grid is trained and scored by first-failure PR-AUC on
#    validation. The paper setting is kept as its own classifier; the best setting becomes
#    the tuned classifier.
# =============================================================================
tuning = []
models = {}                                              # name -> (model, features)


def tune(label, features):
    best = None
    for leaf in LEAF_GRID:
        for weight in WEIGHT_GRID:
            m = fit(features, leaf, weight)
            ap = average_precision_score(yv, p_fail(m, val_first, features))
            tuning.append({"model": label, "features": "+".join(features),
                           "min_samples_leaf": leaf, "weight": weight, "val_pr_auc": ap})
            print(f"  {label}: leaf {leaf:>3}, weight {weight:>2}:1 -> val PR-AUC {ap:.4f}",
                  flush=True)
            if (leaf, weight) == PAPER_SETTING:
                models[f"{label}_paper"] = (m, features)
            if best is None or ap > best[0]:
                best = (ap, leaf, weight, m)
    ap, leaf, weight, m = best
    print(f"  {label} best: leaf {leaf}, weight {weight}:1, val PR-AUC {ap:.4f}", flush=True)
    return ap, leaf, weight, m


print("\nTuning Classifier 1 features ...", flush=True)
_, c1_leaf, c1_weight, c1_model = tune("C1", C1_FEATURES)
models["C1_tuned"] = (c1_model, C1_FEATURES)

print("\nTuning Classifier 2 features ...", flush=True)
c2_ap, c2_leaf, c2_weight, c2_model = tune("C2", C2_FEATURES)

# Flags: refit the tuned Classifier 2 without doc_only / source_changed and keep the
# simpler model if validation PR-AUC does not drop by more than FLAG_TOLERANCE.
no_flags = [f for f in C2_FEATURES if f not in FLAGS]
m_nf = fit(no_flags, c2_leaf, c2_weight)
ap_nf = average_precision_score(yv, p_fail(m_nf, val_first, no_flags))
tuning.append({"model": "C2 without flags", "features": "+".join(no_flags),
               "min_samples_leaf": c2_leaf, "weight": c2_weight, "val_pr_auc": ap_nf})
drop_flags = ap_nf >= c2_ap - FLAG_TOLERANCE
print(f"\nWithout {FLAGS}: val PR-AUC {ap_nf:.4f} vs {c2_ap:.4f} with them -> "
      f"{'drop them' if drop_flags else 'keep them'}", flush=True)
c2_final = no_flags if drop_flags else C2_FEATURES
models["C2_tuned"] = (m_nf if drop_flags else c2_model, c2_final)

pd.DataFrame(tuning).to_csv("results/rq4_results/tuning_v2b.csv", index=False)


# =============================================================================
# 5. THRESHOLD PER CLASSIFIER (chosen on validation)
#    The highest threshold whose first-failure recall on validation is still >= RECALL_TARGET.
#    The same threshold is used for both targets (first failures and all failures).
# =============================================================================
def threshold_for_recall(y, p, target):
    prec, rec, thr = precision_recall_curve(y, p)        # recall falls as the threshold rises
    ok = np.where(rec[:-1] >= target)[0]
    return thr[ok[-1]]


thresholds = {name: threshold_for_recall(yv, p_fail(m, val_first, feats), RECALL_TARGET)
              for name, (m, feats) in models.items()}

settings = pd.DataFrame([
    {"model": "C1_paper", "min_samples_leaf": PAPER_SETTING[0], "weight": PAPER_SETTING[1],
     "features": "+".join(C1_FEATURES), "threshold": thresholds["C1_paper"]},
    {"model": "C1_tuned", "min_samples_leaf": c1_leaf, "weight": c1_weight,
     "features": "+".join(C1_FEATURES), "threshold": thresholds["C1_tuned"]},
    {"model": "C2_paper", "min_samples_leaf": PAPER_SETTING[0], "weight": PAPER_SETTING[1],
     "features": "+".join(C2_FEATURES), "threshold": thresholds["C2_paper"]},
    {"model": "C2_tuned", "min_samples_leaf": c2_leaf, "weight": c2_weight,
     "features": "+".join(c2_final), "threshold": thresholds["C2_tuned"]},
])
settings.to_csv("results/rq4_results/chosen_settings_v2b.csv", index=False)
print("\nChosen settings and thresholds:")
print(settings.drop(columns="features").to_string(index=False), flush=True)


# =============================================================================
# 6. PREDICT ON BOTH TEST SETS AND SAVE EVERY PREDICTION
#    pred_phase1        = classifier alone: fail if P(fail) >= the classifier's threshold
#    pred_phase1_phase2 = with phase 2: if the previous build failed, predict fail
# =============================================================================
parts = []
for name, (model, feats) in models.items():
    thr = thresholds[name]
    for tname, t in test_sets.items():
        p = p_fail(model, t, feats)
        out = t[["repo", "sha", "author_date", "any_failure",
                 "prev_failed", "subsequent_failure"]].copy()
        out.insert(0, "test_set", tname)
        out.insert(0, "classifier", name)
        out["prob_fail"] = p
        out["pred_phase1"] = (p >= thr).astype(int)
        out["pred_phase1_phase2"] = np.where(out["prev_failed"] == 1, 1, out["pred_phase1"])
        parts.append(out)

preds = pd.concat(parts, ignore_index=True)
preds.to_csv("results/rq4_results/c2_test_predictions_per_build.csv", index=False)
print(f"\nSaved {len(preds):,} rows -> c2_test_predictions_per_build.csv", flush=True)

# Each target uses its own rows and its own prediction column.
TARGETS = {
    "first failures": ("pred_phase1",        lambda d: d[d["subsequent_failure"] == 0]),
    "all failures":   ("pred_phase1_phase2", lambda d: d),
}


# =============================================================================
# 7. POOLED CHECK (printed only, not saved)
#    A quick look that the models behave as expected before the per-repo scoring.
# =============================================================================
check = []
for (name, tname), d_all in preds.groupby(["classifier", "test_set"], sort=False):
    for target, (pcol, rows) in TARGETS.items():
        d = rows(d_all)
        check.append({"classifier": name, "test_set": tname, "target": target,
                      "precision": precision_score(d["any_failure"], d[pcol], zero_division=0),
                      "recall":    recall_score(d["any_failure"], d[pcol], zero_division=0),
                      "f1":        f1_score(d["any_failure"], d[pcol], zero_division=0)})
print("\nPooled check (all repos together):")
print(pd.DataFrame(check).round(3).to_string(index=False), flush=True)


# =============================================================================
# 8. PER-REPO SCORES
#    For every classifier, test set, target and repo: builds, failures, passes, builds
#    predicted to fail, and precision / recall / F1 of the failing class.
#    precision is empty (NaN) when nothing was predicted to fail; recall and F1 are empty
#    when the repo has no failures; F1 is 0 when there were failures but none were caught.
# =============================================================================
rows_out = []
for (name, tname), d_all in preds.groupby(["classifier", "test_set"], sort=False):
    for target, (pcol, rows) in TARGETS.items():
        d = rows(d_all)
        for repo, g in d.groupby("repo"):
            y, p = g["any_failure"].to_numpy(), g[pcol].to_numpy()
            n_fail, n_pred = int(y.sum()), int(p.sum())
            tp = int(((y == 1) & (p == 1)).sum())
            precision = tp / n_pred if n_pred > 0 else np.nan
            recall    = tp / n_fail if n_fail > 0 else np.nan
            if n_fail == 0:
                f1 = np.nan
            elif tp == 0:
                f1 = 0.0
            else:
                f1 = 2 * precision * recall / (precision + recall)
            rows_out.append({"classifier": name, "test_set": tname, "target": target,
                             "repo": repo, "n_builds": len(g), "n_failures": n_fail,
                             "n_passes": len(g) - n_fail, "n_predicted_fail": n_pred,
                             "precision": precision, "recall": recall, "f1": f1})

per_repo = pd.DataFrame(rows_out)
per_repo.to_csv("results/rq4_results/c2_per_repo_scores_all_repos.csv", index=False)
print(f"\nSaved per-repo scores -> c2_per_repo_scores_all_repos.csv", flush=True)


# =============================================================================
# 9. REPO FILTER AND THE INPUT FILE FOR SCOTT-KNOTT
#    Per target: keep repos with at least MIN_BUILDS builds, MIN_FAILURES failures and
#    MIN_PASSES passes in BOTH the human and the agent test set. The counts are the same
#    for every classifier, so they are read from one classifier's rows.
# =============================================================================
keep = []
one = per_repo[per_repo["classifier"] == "C1_paper"]
for target in TARGETS:
    s = one[one["target"] == target]
    ok = s[(s["n_builds"] >= MIN_BUILDS) & (s["n_failures"] >= MIN_FAILURES)
           & (s["n_passes"] >= MIN_PASSES)]
    both = (set(ok.loc[ok["test_set"] == "human", "repo"])
            & set(ok.loc[ok["test_set"] == "agent", "repo"]))
    print(f"{target}: {len(both)} repos pass the filter in both test sets")
    keep.append(pd.DataFrame({"target": target, "repo": sorted(both)}))
keep = pd.concat(keep, ignore_index=True)

sk_input = per_repo.merge(keep, on=["target", "repo"])
sk_input = sk_input[["repo", "test_set", "target", "classifier",
                     "precision", "recall", "f1"]]
sk_input.to_csv("results/rq4_results/c2_per_repo_f1_for_scott_knott.csv", index=False)
print("Saved -> c2_per_repo_f1_for_scott_knott.csv (input for scott_knott.R)", flush=True)


# =============================================================================
# 10. MEDIAN PER-REPO SCORES PER CLASSIFIER
#     Medians over the filtered repos, for the report next to the Scott-Knott ranks.
# =============================================================================
medians = (sk_input.groupby(["test_set", "target", "classifier"])
           [["precision", "recall", "f1"]].median().reset_index())
counts = sk_input.groupby(["test_set", "target", "classifier"])["repo"].nunique()
medians = medians.merge(counts.rename("n_repos").reset_index(),
                        on=["test_set", "target", "classifier"])
medians.to_csv("results/rq4_results/c2_per_repo_medians.csv", index=False)
print("\nMedian per-repo scores (filtered repos):")
print(medians.round(3).to_string(index=False))
print("Saved -> c2_per_repo_medians.csv")