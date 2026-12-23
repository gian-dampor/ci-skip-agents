"""
One SmartBuildSkip classifier (Jin & Servant, ICSE 2020):
trained on human_train.csv, tested on human_test.csv and agent_test.csv.

Recipe from the paper:
  - Random forest, class weight 20:1 in favour of failing builds (§3).
  - Build features (Table 1, §6): SC = additions + deletions, FC = cat_source,
    TC = cat_test (used directly); no features about the previous build.
  - Trained to catch FIRST failures: subsequent failures removed from training (§3, §6).
  - Two-phase strategy (§3): if the last executed build failed, run the next build;
    otherwise ask the classifier.
  - Evaluation: precision / recall / F1 (§7) and build savings at thresholds 0-50 % (§8).
"""

import numpy as np
import os
import pandas as pd
os.makedirs("results/rq4_results", exist_ok=True)
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import precision_score, recall_score, f1_score

FEATURES   = ["SC", "cat_source", "cat_test"]   # paper's SC, FC, TC
THRESHOLDS = list(range(0, 51))        # paper §8


def load(path):
    df = pd.read_csv(path, low_memory=False)
    df["author_date"] = pd.to_datetime(df["author_date"], utc=True)
    df = df.sort_values(["repo", "author_date", "sha"]).reset_index(drop=True)

    df["failed"] = (df["any_failure"] == 1).astype(int)          # label
    df["SC"] = df["additions"] + df["deletions"]                  # changed lines

    prev = df.groupby("repo")["failed"].shift(1).fillna(0).astype(int)
    df["prev_failed"] = prev
    df["subsequent_failure"] = ((df["failed"] == 1) & (prev == 1)).astype(int)
    return df


# ----------------------------------------------------------------------------- data
train      = load("data/rq4/human_train.csv")
test_sets  = {"human": load("data/rq4/human_test.csv"), "agent": load("data/rq4/agent_test.csv")}

# ----------------------------------------------------------------------------- the classifier
tr = train[train["subsequent_failure"] == 0]                      # first failures + passes
clf = RandomForestClassifier(
    n_estimators=100,                 # not given in the paper: sklearn default
    class_weight={0: 1, 1: 20},       # paper §3
    random_state=42,                  # fixed so results can be reproduced
    n_jobs=-1,
)
clf.fit(tr[FEATURES].to_numpy(float), tr["failed"].to_numpy(int))
FAIL = list(clf.classes_).index(1)


# ----------------------------------------------------------------------------- evaluation 1 (paper §7)
def scores(y, p):
    return {"precision": precision_score(y, p, zero_division=0),
            "recall":    recall_score(y, p, zero_division=0),
            "f1":        f1_score(y, p, zero_division=0)}

results1 = []
for name, t in test_sets.items():
    pred = clf.predict(t[FEATURES].to_numpy(float))
    first = t["subsequent_failure"] == 0
    results1.append({"test_set": name, "target": "first failures",
                     **scores(t.loc[first, "failed"], pred[first])})
    two_phase = np.where(t["prev_failed"] == 1, 1, pred)
    results1.append({"test_set": name, "target": "all failures",
                     **scores(t["failed"], two_phase)})
results1 = pd.DataFrame(results1)
print(results1.round(3).to_string(index=False))
results1.to_csv("results/rq4_results/results_prediction.csv", index=False)


# ----------------------------------------------------------------------------- evaluation 2 (paper §8)
def simulate(t, threshold_pct):
    """Walk each repo's builds in order. Skip when P(fail) <= threshold; a skipped build's
    changes are added to the next build. After an executed failure, run until a pass.
    All repos advance together (one build per repo per step), so the model is asked
    about many builds in one call instead of one at a time. Same rules, same results."""
    thr = threshold_pct / 100.0
    rid  = pd.factorize(t["repo"])[0]
    pos  = t.groupby(rid).cumcount().to_numpy()          # build number within its repo
    lens = np.bincount(rid)
    X = t[FEATURES].to_numpy(float)
    F = t["failed"].to_numpy(bool)

    order  = np.argsort(pos, kind="stable")
    bounds = np.searchsorted(pos[order], np.arange(pos.max() + 2))

    R = len(lens)
    acc = np.zeros((R, len(FEATURES)))                   # changes since last executed build
    last_failed = np.zeros(R, bool)
    pending = [[] for _ in range(R)]                     # skipped failing builds not yet seen
    executed = np.zeros(len(t), bool)
    delays = []

    for s in range(len(bounds) - 1):
        rows = order[bounds[s]:bounds[s + 1]]
        r = rid[rows]
        acc[r] += X[rows]
        run = last_failed[r].copy()                      # phase 2: run after a failure
        need = ~run
        if need.any():                                   # phase 1: ask the classifier
            run[need] = clf.predict_proba(acc[r[need]])[:, FAIL] > thr
        executed[rows] = run
        for rr in r[run]:                                # a run reveals skipped failures
            delays += [s - p for p in pending[rr]]
            pending[rr] = []
        for row in rows[~run & F[rows]]:
            pending[rid[row]].append(pos[row])
        acc[r[run]] = 0
        last_failed[r[run]] = F[rows[run]]

    for rr in range(R):                                  # never revealed before data ends
        delays += [lens[rr] - p for p in pending[rr]]

    n_fails = F.sum()
    sv = (~executed).mean()
    rc = (executed & F).sum() / n_fails if n_fails else np.nan
    return {"saved_builds": sv, "recall": rc,
            "saving_efficiency": 2 * sv * rc / (sv + rc) if (sv + rc) else np.nan,
            "median_delay": np.median(delays) if delays else 0,
            "share_fails_delayed": len(delays) / n_fails if n_fails else np.nan}

results2 = []
for thr in THRESHOLDS:
    print(f"threshold {thr}% ...", flush=True)
    for name, t in test_sets.items():
        results2.append({"test_set": name, "threshold_pct": thr, **simulate(t, thr)})
results2 = pd.DataFrame(results2)
print(results2.round(3).to_string(index=False))
results2.to_csv("results/rq4_results/results_savings.csv", index=False)
