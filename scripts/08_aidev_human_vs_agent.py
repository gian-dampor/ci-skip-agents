"""
Step 08 (prof's Deliverable 3 feedback): compare CI-skip habits of AI agents vs humans,
and look at which TYPES OF TASKS get CI skipped.

Data: AIDev v3 on Hugging Face (hao-li/AIDev, revision "v3"). It has:
  pull_request.parquet          PRs made by AI agents (Codex, Copilot, Devin, Cursor, Claude Code)
  human_pull_request.parquet    PRs made by humans (same kind of repos)
  pr_task_type.parquet          task type of each agent PR (feat, fix, docs, ...)
  human_pr_task_type.parquet    task type of each human PR

We search each PR's title + description for the official GitHub skip keywords
(same ones as script 07). Note: this is PR text, not commit messages.

Run:  python scripts/08_aidev_human_vs_agent.py
Needs: huggingface_hub, pandas, pyarrow (already in requirements.txt)
Output (data/processed/):
  aidev_skip_rates.csv       PRs, skips, skip % for humans and each agent
  aidev_skip_by_task.csv     skip % by task type, humans vs agents
  aidev_skip_prs.csv         every PR with a skip keyword
"""
import re
import sys
from pathlib import Path

import pandas as pd
from huggingface_hub import hf_hub_download

OUT = Path(__file__).resolve().parents[1] / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)

OFFICIAL_RE = re.compile(
    r"\[(?:skip ci|ci skip|no ci|skip actions|actions skip)\]|skip-checks:\s*true", re.IGNORECASE)


def load(name):
    """Download one AIDev v3 file (cached after the first time) and read it."""
    try:
        path = hf_hub_download("hao-li/AIDev", name, repo_type="dataset", revision="v3")
    except Exception as e:
        print(f"  could not get {name}: {e}")
        return None
    df = pd.read_parquet(path)
    print(f"  {name}: {len(df):,} rows, columns = {list(df.columns)}")
    return df


def pick(df, *names):
    """Return the first column name that exists (column names differ a bit between files)."""
    for n in names:
        if n in df.columns:
            return n
    return None


def add_skip(df, who):
    title = pick(df, "title")
    body = pick(df, "body", "description")
    text = df[title].fillna("").astype(str) if title else ""
    if body:
        text = text + "\n" + df[body].fillna("").astype(str)
    df = df.copy()
    df["text"] = text
    df["skip"] = df["text"].str.contains(OFFICIAL_RE)
    df["keyword"] = df["text"].str.extract(r"(\[(?:skip ci|ci skip|no ci|skip actions|actions skip)\]|skip-checks:\s*true)",
                                           flags=re.IGNORECASE)[0].str.lower()
    agent_col = pick(df, "agent")
    df["who"] = df[agent_col].astype(str) if (who == "agent" and agent_col) else ("Human" if who == "human" else "Agent")
    df["group"] = "Human" if who == "human" else "Agent"
    return df


def add_task(df, tasks):
    if tasks is None:
        df["task"] = "unknown"
        return df
    key = pick(df, "id", "pr_id")
    tkey = pick(tasks, "id", "pr_id")
    tcol = pick(tasks, "type", "task_type", "label")
    if not (key and tkey and tcol):
        print("  (could not match task types; columns:", list(tasks.columns), ")")
        df["task"] = "unknown"
        return df
    t = tasks[[tkey, tcol]].drop_duplicates(tkey).rename(columns={tkey: key, tcol: "task"})
    df = df.merge(t, on=key, how="left")
    df["task"] = df["task"].fillna("unknown").astype(str).str.lower()
    return df


def main():
    print("Downloading AIDev v3 (first time takes a minute or two)...")
    human = load("human_pull_request.parquet")
    agent = load("pull_request.parquet")
    if human is None or agent is None:
        sys.exit("Stopped: could not download the PR files. Are you logged in?  hf auth login")
    human_t = load("human_pr_task_type.parquet")
    agent_t = load("pr_task_type.parquet")

    h = add_task(add_skip(human, "human"), human_t)
    a = add_task(add_skip(agent, "agent"), agent_t)
    both = pd.concat([h, a], ignore_index=True)

    # 1) skip rate: humans vs each agent
    rates = (both.groupby(["group", "who"]).agg(prs=("skip", "size"), skips=("skip", "sum")).reset_index())
    tot = both.groupby("group").agg(prs=("skip", "size"), skips=("skip", "sum")).reset_index()
    tot["who"] = "ALL " + tot["group"]
    rates = pd.concat([rates, tot], ignore_index=True)
    rates["skip_pct"] = (100 * rates["skips"] / rates["prs"]).round(3)
    rates.to_csv(OUT / "aidev_skip_rates.csv", index=False)

    # 2) skip rate by task type, humans vs agents
    by_task = (both.groupby(["task", "group"]).agg(prs=("skip", "size"), skips=("skip", "sum"))
               .reset_index())
    by_task["skip_pct"] = (100 * by_task["skips"] / by_task["prs"]).round(3)
    wide = by_task.pivot(index="task", columns="group", values=["prs", "skips", "skip_pct"])
    wide.columns = [f"{g}_{m}" for m, g in wide.columns]
    wide = wide.reset_index().sort_values("Agent_prs" if "Agent_prs" in wide.columns else wide.columns[1],
                                          ascending=False)
    wide.to_csv(OUT / "aidev_skip_by_task.csv", index=False)

    # 3) every skip PR (to look at by hand)
    keep = [c for c in ["group", "who", "task", "keyword", "id", "number", "title", "html_url",
                        "repo_url", "created_at"] if c in both.columns]
    both[both["skip"]][keep].to_csv(OUT / "aidev_skip_prs.csv", index=False)

    pd.set_option("display.width", 200)
    print("\n=== Skip rate: humans vs agents (PR title + description) ===")
    print(rates[["group", "who", "prs", "skips", "skip_pct"]].to_string(index=False))
    print("\n=== Skip rate by task type ===")
    print(wide.to_string(index=False))
    print("\n=== Keywords used ===")
    print(both[both["skip"]].groupby(["group", "keyword"]).size().to_string())
    print(f"\nSaved to {OUT}")


if __name__ == "__main__":
    main()
