"""
Classifier 1 (SmartBuildSkip recipe) - per-repo scores and paired human vs agent test.

WHAT THIS SCRIPT IS
  A companion to smartbuildskip.py (which stays unchanged and still produces the pooled
  Test 1 and Test 2 results). This script trains the SAME Classifier 1 in the same way,
  then scores it per repo instead of pooling all builds, and tests whether human and agent
  commits differ, repo by repo (paired).

INPUT
  The cleaned and split files written by the cleaning script:
    human_train.csv  - used to train the classifier (as in the original)
    human_test.csv   - human test commits
    agent_test.csv   - agent test commits
  agent_train.csv is not used. NO cleaning or splitting is redone here.

CHANGES MADE ON TOP OF THE CLEANED, SPLIT FILES (nothing is written back to them)
  1. author_date is parsed again as a date (CSV files store it as text).
  2. Rows are re-sorted by repo, author_date and sha. The cleaning script sorts by repo and
     date; sha is added as a tie-breaker so commits with the same timestamp keep a fixed order
     (same as the original classifier).
  3. New columns:
       SC                 = additions + deletions (the paper's SC feature)
       prev_failed        = 1 if the previous build in the same repo (in the same file) failed
       subsequent_failure = 1 if this build failed right after a failed build
     The label is any_failure as it is in the file (1 = CI failed = not safe to skip).
  4. Repos are filtered for the paired test (at least MIN_BUILDS builds and MIN_FAILURES
     failures in BOTH the human and the agent test set). This only selects repos for the
     test; no rows are removed from the data.

OUTPUT (all prefixed c1_ = Classifier 1)
  c1_test_predictions_per_build.csv          every test build with its prediction
  c1_per_repo_scores_all_repos.csv           precision / recall / F1 for every repo
  c1_per_repo_scores_paired_first_failures.csv   repos used in the first-failures test
  c1_per_repo_scores_paired_all_failures.csv     repos used in the all-failures test
  c1_per_repo_wilcoxon_results.csv           medians, Wilcoxon p-value, Cliff's delta

Needs: pandas, numpy, scikit-learn, scipy.
"""

import os
import numpy as np
import pandas as pd
os.makedirs("results/rq4_results", exist_ok=True)
from scipy.stats import wilcoxon
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import precision_score, recall_score, f1_score


# =============================================================================
# 1. SETTINGS
#    Model settings are identical to smartbuildskip.py so the classifier is the same.
#    The repo filter decides which repos are used in the paired test.
# =============================================================================
TRAIN_FILE = "data/rq4/human_train.csv"
TEST_FILES = {"human": "data/rq4/human_test.csv", "agent": "data/rq4/agent_test.csv"}

FEATURES     = ["SC", "cat_source", "cat_test"]   # paper's SC, FC, TC
CLASS_WEIGHT = {0: 1, 1: 20}                      # paper §3: 20:1 in favour of failing builds
N_TREES      = 100                                # not given in the paper; same as original
RANDOM_STATE = 42                                 # same as original, so results match

MIN_BUILDS   = 10    # a repo needs at least this many test builds (per target) ...
MIN_FAILURES = 3     # ... and at least this many failures, in BOTH human and agent


# =============================================================================
# 2. LOAD THE CLEANED FILES AND ADD THE HELPER COLUMNS
#    (see "CHANGES MADE ON TOP OF THE CLEANED, SPLIT FILES" at the top)
# =============================================================================
def load(path):
    df = pd.read_csv(path, low_memory=False)

    # Change 1 and 2: parse dates and fix the order within each repo
    df["author_date"] = pd.to_datetime(df["author_date"], utc=True)
    df = df.sort_values(["repo", "author_date", "sha"]).reset_index(drop=True)

    # Change 3: the SC feature (total lines changed)
    df["SC"] = df["additions"] + df["deletions"]

    # Change 3: helper columns for first vs subsequent failures (not features).
    # prev_failed looks at the previous build of the same repo in this file.
    prev = df.groupby("repo")["any_failure"].shift(1).fillna(0).astype(int)
    df["prev_failed"] = prev
    df["subsequent_failure"] = ((df["any_failure"] == 1) & (prev == 1)).astype(int)
    return df


train     = load(TRAIN_FILE)
test_sets = {name: load(path) for name, path in TEST_FILES.items()}


# =============================================================================
# 3. TRAIN CLASSIFIER 1 (identical to smartbuildskip.py)
#    Subsequent failures are removed from training so the model learns to catch
#    FIRST failures (paper §3, §6).
# =============================================================================
tr = train[train["subsequent_failure"] == 0]
clf = RandomForestClassifier(
    n_estimators=N_TREES,
    class_weight=CLASS_WEIGHT,
    random_state=RANDOM_STATE,
    n_jobs=-1,
)
clf.fit(tr[FEATURES].to_numpy(float), tr["any_failure"].to_numpy(int))
FAIL = list(clf.classes_).index(1)     # column of P(fail) in predict_proba
print(f"Trained on {len(tr):,} human builds (subsequent failures removed)")


# =============================================================================
# 4. PREDICT ON BOTH TEST SETS AND SAVE EVERY PREDICTION
#    model_pred      = the classifier alone, default 50 % threshold (as in Test 1)
#    two_phase_pred  = with the two-phase rule: if the previous build failed, predict fail
# =============================================================================
pred_parts = []
for name, t in test_sets.items():
    X = t[FEATURES].to_numpy(float)
    out = t[["repo", "sha", "author_date", "any_failure",
             "prev_failed", "subsequent_failure"]].copy()
    out.insert(0, "test_set", name)
    out["prob_fail"]      = clf.predict_proba(X)[:, FAIL]
    out["model_pred"]     = clf.predict(X)
    out["two_phase_pred"] = np.where(out["prev_failed"] == 1, 1, out["model_pred"])
    pred_parts.append(out)

preds = pd.concat(pred_parts, ignore_index=True)
preds.to_csv("results/rq4_results/c1_test_predictions_per_build.csv", index=False)
print(f"Saved {len(preds):,} test predictions -> c1_test_predictions_per_build.csv")


# =============================================================================
# 5. CHECK: POOLED RESULTS SHOULD MATCH THE ORIGINAL results_prediction.csv
#    Same data, same model, same seed -> the numbers should be identical.
# =============================================================================
# Each target uses its own rows and its own prediction column:
#   first failures -> subsequent failures left out, classifier alone
#   all failures   -> every build, classifier + two-phase rule
TARGETS = {
    "first failures": ("model_pred",     lambda d: d[d["subsequent_failure"] == 0]),
    "all failures":   ("two_phase_pred", lambda d: d),
}


def scores(y, p):
    return (precision_score(y, p, zero_division=0),
            recall_score(y, p, zero_division=0),
            f1_score(y, p, zero_division=0))


pooled = []
for name in TEST_FILES:
    d_all = preds[preds["test_set"] == name]
    for target, (pcol, rows) in TARGETS.items():
        d = rows(d_all)
        P, R, F = scores(d["any_failure"], d[pcol])
        pooled.append({"test_set": name, "target": target,
                       "precision": P, "recall": R, "f1": F})
pooled = pd.DataFrame(pooled)
print("\nPooled results (should match results_prediction.csv):")
print(pooled.round(3).to_string(index=False))

if os.path.exists("results/rq4_results/results_prediction.csv"):
    orig = pd.read_csv("results/rq4_results/results_prediction.csv")
    m = pooled.merge(orig, on=["test_set", "target"], suffixes=("", "_orig"))
    same = all(np.isclose(m[c], m[c + "_orig"]).all() for c in ["precision", "recall", "f1"])
    print("Matches results_prediction.csv:", same)


# =============================================================================
# 6. PER-REPO SCORES
#    For every repo, test set and target: number of builds, failures, builds predicted
#    to fail, and precision / recall / F1 of the failing class.
#    precision is left empty (NaN) when the model never predicted "fail" in that repo,
#    so that repo is dropped for precision only. recall is empty when the repo has no
#    failures. F1 is 0 when there were failures but none were predicted.
# =============================================================================
rows_out = []
for name in TEST_FILES:
    d_all = preds[preds["test_set"] == name]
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
            rows_out.append({"test_set": name, "target": target, "repo": repo,
                             "n_builds": len(g), "n_failures": n_fail,
                             "n_predicted_fail": n_pred,
                             "precision": precision, "recall": recall, "f1": f1})

per_repo = pd.DataFrame(rows_out)
per_repo.to_csv("results/rq4_results/c1_per_repo_scores_all_repos.csv", index=False)
print(f"\nSaved per-repo scores for {per_repo['repo'].nunique():,} repos "
      f"-> c1_per_repo_scores_all_repos.csv")


# =============================================================================
# 7. PAIRED FILTER
#    Keep a repo for a target only if it has at least MIN_BUILDS builds and MIN_FAILURES
#    failures in BOTH the human and the agent test set. Each kept repo then has one human
#    score and one agent score (a pair). Saved separately per target.
# =============================================================================
paired = {}
for target in TARGETS:
    s = per_repo[per_repo["target"] == target]
    ok = s[(s["n_builds"] >= MIN_BUILDS) & (s["n_failures"] >= MIN_FAILURES)]
    both = set(ok.loc[ok["test_set"] == "human", "repo"]) & set(ok.loc[ok["test_set"] == "agent", "repo"])

    # one row per repo: human_* and agent_* columns side by side
    wide = (s[s["repo"].isin(both)]
            .pivot(index="repo", columns="test_set",
                   values=["n_builds", "n_failures", "n_predicted_fail",
                           "precision", "recall", "f1"]))
    wide.columns = [f"{grp}_{col}" for col, grp in wide.columns]
    wide = wide.reset_index()
    paired[target] = wide

    fname = "results/rq4_results/c1_per_repo_scores_paired_" + target.replace(" ", "_") + ".csv"
    wide.to_csv(fname, index=False)
    print(f"{target}: {len(wide)} paired repos -> {fname}")


# =============================================================================
# 8. PAIRED TEST: WILCOXON SIGNED-RANK + CLIFF'S DELTA
#    Wilcoxon signed-rank (two-sided): is the human - agent difference within the same
#    repos statistically significant?
#    Cliff's delta: how large the difference between the two sets of scores is.
#    Positive = human scores higher, negative = agent scores higher.
#    Size labels (Romano et al. 2006): |d| < 0.147 negligible, < 0.33 small,
#    < 0.474 medium, otherwise large.
#    Pairs where either score is missing (e.g. precision with no predicted fails) are dropped.
# =============================================================================
def cliffs_delta(a, b):
    a, b = np.asarray(a), np.asarray(b)
    greater = (a[:, None] > b[None, :]).sum()
    less    = (a[:, None] < b[None, :]).sum()
    return (greater - less) / (len(a) * len(b))


def delta_size(d):
    d = abs(d)
    if d < 0.147:
        return "negligible"
    if d < 0.33:
        return "small"
    if d < 0.474:
        return "medium"
    return "large"


tests = []
for target, wide in paired.items():
    for metric in ["precision", "recall", "f1"]:
        pair = wide[["human_" + metric, "agent_" + metric]].dropna()
        h, a = pair["human_" + metric].to_numpy(), pair["agent_" + metric].to_numpy()
        n = len(pair)
        if n > 0 and np.any(h != a):
            p_value = wilcoxon(h, a, alternative="two-sided").pvalue
        else:
            p_value = np.nan            # no pairs, or no differences at all
        d = cliffs_delta(h, a) if n > 0 else np.nan
        tests.append({"target": target, "metric": metric, "n_pairs": n,
                      "median_human": np.median(h) if n else np.nan,
                      "median_agent": np.median(a) if n else np.nan,
                      "wilcoxon_p": p_value,
                      "cliffs_delta": d,
                      "effect_size": delta_size(d) if n else ""})


# =============================================================================
# 9. SAVE AND PRINT THE TEST RESULTS
# =============================================================================
tests = pd.DataFrame(tests)
tests.to_csv("results/rq4_results/c1_per_repo_wilcoxon_results.csv", index=False)
print("\nPaired human vs agent, per repo:")
print(tests.round(4).to_string(index=False))
print("Saved -> c1_per_repo_wilcoxon_results.csv")