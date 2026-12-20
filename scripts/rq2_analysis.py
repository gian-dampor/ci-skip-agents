"""
RQ2 (Reliability): in the same repo, do agent PRs fail CI more than human PRs?

Method:
  1. Keep only commits where CI actually ran (ci_ran == 1).
  2. A commit "fails" if any of its CI runs failed (any_failure).
  3. A PR "fails" if any of its commits failed.
  4. For every repo that has BOTH agent and human data, compare failure rates.
  5. Combine repos: pooled rates, average per-repo gap (with bootstrap CI),
     and a sign test (in how many repos are agents worse than humans?).

Run from the project folder:
  python scripts/rq2_analysis.py
"""
import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd


def to01(s):
    """Turn True/False/1/0 style columns into 1/0 numbers."""
    m = {"1": 1, "1.0": 1, "true": 1, "0": 0, "0.0": 0, "false": 0}
    return s.astype(str).str.strip().str.lower().map(m)


def sign_test(k_agent_higher, k_human_higher):
    """Two-sided sign test. Repos with equal rates are ignored."""
    n = k_agent_higher + k_human_higher
    if n == 0:
        return float("nan")
    k = max(k_agent_higher, k_human_higher)
    p = sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n
    return min(1.0, 2 * p)


def analyse(units, label, min_n, out_dir):
    """units: DataFrame with columns repo, who, failed (0/1)."""
    g = units.groupby(["repo", "who"])["failed"].agg(["count", "sum"]).unstack("who")
    g.columns = [f"{a}_{b}" for a, b in g.columns]
    g = g.dropna()
    g = g.rename(columns={
        "count_agent": "n_agent", "sum_agent": "fail_agent",
        "count_human": "n_human", "sum_human": "fail_human"})
    g = g[(g.n_agent >= min_n) & (g.n_human >= min_n)].copy()
    g["rate_agent"] = g.fail_agent / g.n_agent
    g["rate_human"] = g.fail_human / g.n_human
    g["diff"] = g.rate_agent - g.rate_human  # positive = agents fail MORE
    g.sort_values("diff", ascending=False).to_csv(out_dir / f"rq2_{label}_by_repo.csv")

    # pooled rates over the repos that qualify
    pooled_agent = g.fail_agent.sum() / g.n_agent.sum()
    pooled_human = g.fail_human.sum() / g.n_human.sum()

    # average per-repo gap with a bootstrap confidence interval
    rng = np.random.default_rng(42)
    d = g["diff"].to_numpy()
    boots = [rng.choice(d, size=len(d), replace=True).mean() for _ in range(5000)]
    lo, hi = np.percentile(boots, [2.5, 97.5])

    higher = int((g["diff"] > 0).sum())
    lower = int((g["diff"] < 0).sum())
    ties = int((g["diff"] == 0).sum())
    p = sign_test(higher, lower)

    print(f"\n=== {label.upper()}-level ===")
    print(f"Repos with both agent and human data (>= {min_n} each): {len(g)}")
    print(f"Pooled failure rate  agents: {pooled_agent:.1%}   humans: {pooled_human:.1%}")
    print(f"Average per-repo gap (agent - human): {d.mean():+.1%}  "
          f"(95% CI {lo:+.1%} to {hi:+.1%})")
    print(f"Repos where agents fail more: {higher}, fewer: {lower}, equal: {ties}")
    print(f"Sign test p-value: {p:.4f}")
    return g, dict(pooled_agent=pooled_agent, pooled_human=pooled_human,
                   mean_diff=d.mean(), lo=lo, hi=hi, higher=higher,
                   lower=lower, ties=ties, p=p, n_repos=len(g))


def make_chart(results, out_dir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed - skipping chart (pip install matplotlib)")
        return
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))

    # left: pooled failure rates, commit vs PR level
    labels = list(results.keys())
    x = np.arange(len(labels))
    ag = [results[k][1]["pooled_agent"] * 100 for k in labels]
    hu = [results[k][1]["pooled_human"] * 100 for k in labels]
    axes[0].bar(x - 0.2, ag, 0.4, label="Agents")
    axes[0].bar(x + 0.2, hu, 0.4, label="Humans")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([f"{k}-level" for k in labels])
    axes[0].set_ylabel("CI failure rate (%)")
    axes[0].set_title("CI failure rate (repos with both)")
    axes[0].legend()

    # right: per-repo gap (PR level if available)
    key = "pr" if "pr" in results else labels[0]
    diffs = results[key][0]["diff"] * 100
    axes[1].hist(diffs, bins=30)
    axes[1].axvline(0, linestyle="--")
    axes[1].set_xlabel("Agent failure rate - human failure rate (percentage points)")
    axes[1].set_ylabel("Number of repos")
    axes[1].set_title(f"Gap within each repo ({key}-level)\nright of 0 = agents fail more")
    fig.tight_layout()
    fig.savefig(out_dir / "rq2_failure_rates.png", dpi=150)
    print(f"\nChart saved to {out_dir / 'rq2_failure_rates.png'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/raw/ciskip/clean")
    ap.add_argument("--commits", default="commits.csv.gz")
    ap.add_argument("--min-n", type=int, default=5,
                    help="min units (commits or PRs) per group in a repo")
    ap.add_argument("--out", default="results/rq2")
    a = ap.parse_args()

    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    cols = ["repo", "source", "pr_number", "who", "ci_ran", "any_failure"]
    df = pd.read_csv(Path(a.data) / a.commits, usecols=cols)
    print(f"Loaded {len(df):,} commit rows")
    print("who:", df["who"].value_counts().to_dict())
    print("source:", df["source"].value_counts().to_dict())

    df = df[df["who"].isin(["agent", "human"])].copy()
    df["ci_ran"] = to01(df["ci_ran"])
    df["failed"] = to01(df["any_failure"])
    df = df[(df["ci_ran"] == 1) & df["failed"].notna()]
    print(f"Commits where CI ran: {len(df):,}")

    results = {}

    # commit level
    results["commit"] = analyse(df[["repo", "who", "failed"]], "commit", a.min_n, out_dir)

    # PR level: a PR fails if any of its commits failed
    prs = df.dropna(subset=["pr_number"])
    pr_units = (prs.groupby(["repo", "pr_number", "who"])["failed"].max()
                   .reset_index())
    results["pr"] = analyse(pr_units, "pr", a.min_n, out_dir)

    summary = pd.DataFrame({k: v[1] for k, v in results.items()}).T
    summary.to_csv(out_dir / "rq2_summary.csv")
    make_chart(results, out_dir)
    print(f"\nTables saved in {out_dir}/")


if __name__ == "__main__":
    main()