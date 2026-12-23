

import os
import pandas as pd
import numpy as np

# Reads the cleaned data from data/ (see README) and saves the RQ4 files to data/rq4/
OUT = "data/rq4"
os.makedirs(OUT, exist_ok=True)


df = pd.read_csv("data/commits.csv.gz")


df.columns = (
    df.columns.str.strip()
    .str.lower()
    .str.replace(" ", "_")
)

# Remove duplicates
df = df[df["additions"].notna()]
df = df.drop_duplicates(subset=["repo", "sha"])

# The order for temporal split
df["author_date"] = pd.to_datetime(df["author_date"], utc=True)
df = df.sort_values(["repo", "author_date"]).reset_index(drop=True)

df = df[(df["ci_ran"] == 1) & ((df["all_success"] == 1) | (df["any_failure"] == 1))]
df = df.drop(columns=['author_login'])


# 5. Separate the data
human_data = df[df["agent_label"] == "human"].copy()
ai_data    = df[df["agent_label"] != "human"].copy()



human_data.drop_duplicates(inplace=True)
ai_data.drop_duplicates(inplace=True)
human_data.to_csv(os.path.join(OUT, "cleaned_human_data.csv"), index=False)
ai_data.to_csv(os.path.join(OUT, "cleaned_agent_data.csv"), index=False)


#Training and testing using temporal split
cutoff = human_data["author_date"].quantile(0.90)

human_train = human_data[human_data["author_date"] <  cutoff]
human_test  = human_data[human_data["author_date"] >= cutoff]
ai_train    = ai_data[ai_data["author_date"] <  cutoff]
ai_test     = ai_data[ai_data["author_date"] >= cutoff]

print("cutoff:", cutoff)
for name, part in [("human_train", human_train), ("human_test", human_test),
                   ("ai_train", ai_train), ("ai_test", ai_test)]:
    print(name, len(part), round(part["any_failure"].mean(), 3))

human_train.to_csv(os.path.join(OUT, "human_train.csv"), index=False)
human_test.to_csv(os.path.join(OUT, "human_test.csv"), index=False)
ai_train.to_csv(os.path.join(OUT, "agent_train.csv"), index=False)
ai_test.to_csv(os.path.join(OUT, "agent_test.csv"), index=False)






print(df.info())