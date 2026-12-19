"""RQ1 analysis of cleaned AIDev v5 files. Run from repository root."""
import argparse
from pathlib import Path
import re
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

EXACT = r'\[(?:skip ci|ci skip|no ci|skip actions|actions skip)\]|skip-checks:[ \t]*true\b'
POSSIBLE = r'\b(?:skip(?:ping)?\s+(?:ci|tests?|builds?|workflows?)|disable(?:d|s|ing)?\s+(?:ci|workflows?|tests?)|ci\s+skip(?:ped|ping)?|no\s+ci)\b'

def summarize(df, group, metrics):
    g=df.groupby(group, dropna=False)
    out=g.size().rename('total').to_frame()
    for m in metrics:
        out[m+'_count']=g[m].sum().astype(int)
        out[m+'_per_10000']=out[m+'_count']/out.total*10000
    return out.reset_index()

def matched(df):
    n=df.groupby('repo').who.nunique()
    return df[df.repo.isin(n[n.eq(2)].index)].copy()

def chart(df, group, metric, path, title, ylabel='PRs per 10,000'):
    ax=df.plot.bar(x=group,y=metric,legend=False,rot=20,figsize=(8,4.5))
    ax.set(title=title,xlabel='',ylabel=ylabel)
    ax.figure.tight_layout(); ax.figure.savefig(path,dpi=180); plt.close(ax.figure)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--data',type=Path,default=Path('data/raw/ciskip')); ap.add_argument('--out',type=Path,default=Path('results/rq1')); ap.add_argument('--prs',default='prs.csv.gz'); ap.add_argument('--commits',default='commits.csv.gz'); a=ap.parse_args()
    o=a.out; o.mkdir(parents=True,exist_ok=True)
    p=pd.read_csv(a.data/a.prs,usecols=['repo','number','who','pr_label','title','n_commits'])
    p=matched(p[p.who.isin(['human','agent'])]); assert not p.duplicated(['repo','number']).any()
    p['title_keyword']=p.title.fillna('').str.contains(EXACT,case=False,regex=True)
    p['possible_only']=~p.title_keyword & p.title.fillna('').str.contains(POSSIBLE,case=False,regex=True)
    t=['title_keyword','possible_only']; print('Title cohort:',len(p),p.repo.nunique(),flush=True)
    overall=summarize(p,'who',t); overall.to_csv(o/'01_title_overall.csv',index=False)
    summarize(p,'pr_label',t).to_csv(o/'02_title_by_agent.csv',index=False)
    p.loc[p.title_keyword|p.possible_only,['repo','number','who','pr_label','title','title_keyword','possible_only']].to_csv(o/'local_title_candidates.csv',index=False)
    kw=[]
    for label,pattern in [(s,re.escape(s)) for s in ['[skip ci]','[ci skip]','[no ci]','[skip actions]','[actions skip]']]+[('skip-checks: true',r'skip-checks:[ \t]*true\b')]:
        for who,g in p.groupby('who'):
            kw.append({'keyword':label,'who':who,'matches':int(g.title.fillna('').str.contains(pattern,case=False,regex=True).sum())})
    pd.DataFrame(kw).to_csv(o/'03_keyword_counts.csv',index=False)
    # Only PR-associated commits; use PR author for all comparisons.
    cols=['repo','pr_number','source','sha','n_runs','n_skipped','change_type']; parts=[]
    for c in pd.read_csv(a.data/a.commits,usecols=cols,chunksize=250000):
        c=c[c.source.eq('pr') & c.pr_number.notna()].copy(); c['number']=c.pr_number.astype('int64')
        c=c.merge(p[['repo','number','who']],on=['repo','number'],how='inner',validate='many_to_one')
        parts.append(c[['repo','number','sha','who','n_runs','n_skipped','change_type']])
    c=pd.concat(parts,ignore_index=True).drop_duplicates(['repo','number','sha'])
    c['recorded_skip']=c.n_skipped.gt(0); c['no_recorded_ci']=c.n_runs.eq(0); c['any_ci']=c.n_runs.gt(0)
    by=c.groupby(['repo','number']).agg(observed_commits=('sha','size'),recorded_skip=('recorded_skip','any'),any_ci=('any_ci','any')).reset_index()
    p=p.merge(by,on=['repo','number'],how='left',validate='one_to_one')
    p['observed_commits']=p.observed_commits.fillna(0).astype(int)
    # Require observed unique commits equal reported PR commit count; coverage proxy only.
    p['complete_coverage']=p.observed_commits.eq(p.n_commits)&p.observed_commits.gt(0)
    p.groupby('who').complete_coverage.agg(total='size',eligible='sum').to_csv(o/'04_coverage.csv')
    q=matched(p[p.complete_coverage]); q['recorded_skip']=q.recorded_skip.astype(bool); q['no_recorded_ci']=~q.any_ci.astype(bool)
    m=['recorded_skip','no_recorded_ci']; ci=summarize(q,'who',m); ci.to_csv(o/'05_ci_outcomes.csv',index=False)
    summarize(q,'pr_label',m).to_csv(o/'06_ci_by_agent.csv',index=False)
    c=c.merge(q[['repo','number']],on=['repo','number'],how='inner',validate='many_to_one')
    types=summarize(c,['who','change_type'],m); types.to_csv(o/'07_change_types_commit_level.csv',index=False)
    comparisons=[]
    for subset,metrics in [(p,t),(q,m)]:
        for metric in metrics:
            r=subset.groupby(['repo','who'])[metric].mean().unstack().dropna()*10000; delta=r.agent-r.human
            comparisons.append({'metric':metric,'matched_repos':len(r),'mean_human_per_10000':r.human.mean(),'mean_agent_per_10000':r.agent.mean(),'mean_difference_agent_minus_human':delta.mean(),'agent_higher':int(delta.gt(0).sum()),'human_higher':int(delta.lt(0).sum()),'equal':int(delta.eq(0).sum())})
            r.assign(difference=delta).to_csv(o/f'repo_{metric}.csv')
    pd.DataFrame(comparisons).to_csv(o/'08_repository_matched.csv',index=False)
    chart(overall,'who','title_keyword_per_10000',o/'figure1_title_keywords.png','Directive-like text in PR titles')
    chart(ci,'who','recorded_skip_per_10000',o/'figure2_recorded_skip.png','PRs with a recorded skipped workflow')
    chart(ci,'who','no_recorded_ci_per_10000',o/'figure3_no_ci.png','PRs with no recorded CI runs')
    ax=types.pivot(index='change_type',columns='who',values='recorded_skip_per_10000').plot.bar(rot=15,figsize=(9,5)); ax.set(title='Recorded skips by commit change type (PR author)',xlabel='',ylabel='Commit records per 10,000'); ax.figure.tight_layout(); ax.figure.savefig(o/'figure4_change_type.png',dpi=180); plt.close(ax.figure)
    print(overall.to_string(index=False)); print(ci.to_string(index=False)); print('Outputs:',o.resolve())

if __name__=='__main__': main()
