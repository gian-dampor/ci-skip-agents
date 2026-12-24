"""
RQ4 follow-up: does the repo's history make the SmartBuildSkip model better?

Same data, split and settings as rq4_classifier_human_data_trained.py
(random forest, 100 trees, 20:1 weight, random_state=42, trained on human commits,
tested on human and agent commits). Only the features change.

Repo history features use only builds BEFORE each commit in the same repo
(humans and agents together, like a real CI tool would see), so nothing from the future leaks in.

Run after scripts/clean_data.py:
    python scripts/rq4_repo_history_experiment.py
"""
import os
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score, average_precision_score

OUT = "results/rq4_results"
os.makedirs(OUT, exist_ok=True)

BASE = ["SC", "cat_source", "cat_test"]                        # Joe's SmartBuildSkip features
HIST = ["repo_fail_rate", "fail_last10", "builds_since_fail"]  # new: repo history
TYPE = ["doc_only", "source_changed", "cat_config", "cat_ci", "n_files"]  # RQ3 change type
MODELS = {
    "A. SmartBuildSkip (Joe's)": BASE,
    "B. Repo history only": HIST,
    "C. SmartBuildSkip + repo history": BASE + HIST,
    "D. + change type (RQ3)": BASE + HIST + TYPE,
}


def load(path):
    df = pd.read_csv(path, low_memory=False)
    df["author_date"] = pd.to_datetime(df["author_date"], utc=True)
    df = df.sort_values(["repo", "author_date", "sha"]).reset_index(drop=True)
    df["failed"] = (df["any_failure"] == 1).astype(int)
    df["SC"] = df["additions"] + df["deletions"]
    prev = df.groupby("repo")["failed"].shift(1).fillna(0).astype(int)
    df["prev_failed"] = prev
    df["subsequent_failure"] = ((df["failed"] == 1) & (prev == 1)).astype(int)
    return df


# ---------------------------------------------------------------- repo history (past builds only)
cols = ["repo", "sha", "author_date", "any_failure"]
allb = pd.concat([pd.read_csv("data/rq4/cleaned_human_data.csv", usecols=cols),
                  pd.read_csv("data/rq4/cleaned_agent_data.csv", usecols=cols)])
allb["author_date"] = pd.to_datetime(allb["author_date"], utc=True)
allb = allb.drop_duplicates("sha").sort_values(["repo", "author_date", "sha"]).reset_index(drop=True)
f = allb["any_failure"].astype(float)
past = allb.assign(f=f).groupby("repo")["f"].shift(1)           # previous build in the repo
g = past.groupby(allb["repo"])
allb["repo_fail_rate"] = g.transform(lambda s: s.expanding().mean()).fillna(-1)
allb["fail_last10"] = g.transform(lambda s: s.rolling(10, min_periods=1).mean()).fillna(-1)
# builds since the last failure (only builds before this one)
n = allb.groupby("repo").cumcount()
last_fail_pos = n.where(f == 1).groupby(allb["repo"]).transform(lambda s: s.shift(1).ffill())
allb["builds_since_fail"] = (n - last_fail_pos).fillna(999).clip(upper=999)
hist = allb.set_index("sha")[HIST]

train = load("data/rq4/human_train.csv").join(hist, on="sha")
tests = {"human": load("data/rq4/human_test.csv").join(hist, on="sha"),
         "agent": load("data/rq4/agent_test.csv").join(hist, on="sha")}
tr = train[train["subsequent_failure"] == 0]


def saved_at_recall(y, p, target=0.886):
    """Share of builds skipped while still catching `target` of the failures."""
    order = np.argsort(-p)                       # most likely to fail first
    caught = np.cumsum(y[order]) / y.sum()
    k = np.searchsorted(caught, target) + 1      # builds we must run
    return 1 - k / len(y)


rows = []
for name, feats in MODELS.items():
    print("training", name, "...")
    clf = RandomForestClassifier(n_estimators=100, class_weight={0: 1, 1: 20},
                                 random_state=42, n_jobs=-1)
    clf.fit(tr[feats].to_numpy(float), tr["failed"].to_numpy(int))
    for t_name, t in tests.items():
        first = t[t["subsequent_failure"] == 0]           # first failures, like Joe
        y = first["failed"].to_numpy(int)
        p = clf.predict_proba(first[feats].to_numpy(float))[:, 1]
        rows.append({"model": name, "test_set": t_name,
                     "AUC": roc_auc_score(y, p),
                     "PR_AUC": average_precision_score(y, p),
                     "fail_rate": y.mean(),
                     "saved_at_88.6%_caught": saved_at_recall(y, p)})

res = pd.DataFrame(rows)
print("\nFirst failures (model alone). Random: AUC 0.5, PR-AUC = fail rate, saved = 11.4%")
print(res.round(3).to_string(index=False))
res.to_csv(f"{OUT}/repo_history_experiment.csv", index=False)
print(f"\nSaved -> {OUT}/repo_history_experiment.csv")
