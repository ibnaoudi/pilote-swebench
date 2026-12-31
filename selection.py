"""Applique la règle de protocole.md. À lancer à la racine du dépôt."""
import json, random, subprocess
from pathlib import Path
import yaml
from datasets import load_dataset

SEED, N = 20261230, 20

def git(d, *a):
    return subprocess.run(["git", "-C", str(d), *a], check=True, capture_output=True, text=True).stdout

def clone(url, d):
    d = Path("cache") / d
    if not d.exists():
        subprocess.run(["git", "clone", "-q", "--depth=1", "--filter=blob:none",
                        "--no-checkout", url, str(d)], check=True)
    return d

def write(path, data):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data, encoding="utf-8")

# 1. Classer les soumissions mini-SWE-agent 2.0.0
exp = clone("https://github.com/swe-bench/experiments.git", "experiments")
subs = []
for path in git(exp, "ls-tree", "--name-only", "HEAD", "evaluation/verified/").split():
    if "mini-v2.0.0_" in path:
        res = json.loads(git(exp, "show", f"HEAD:{path}/_stats/resolved.json"))
        meta = yaml.safe_load(git(exp, "show", f"HEAD:{path}/submission.yaml"))
        subs.append((sum(map(bool, res.values())), path.split("/")[-1], meta["outputs"]["repo"]))
subs.sort()
chosen = [subs[-1], subs[(len(subs) - 1) // 2], subs[0]]
print(f"{len(subs)} soumissions. Retenues :")
for score, name, _ in chosen:
    print(f"  {name} : {score}/500")

# 2. Tâches communes, puis tirage
repos, common = {}, None
for _, name, url in chosen:
    repos[name] = clone(url + ".git", name)
    files = set(git(repos[name], "ls-tree", "-r", "--name-only", "HEAD").split())
    ids = {f.split("/")[0] for f in files if f.endswith("/patch.diff")}
    ids = {i for i in ids if f"{i}/report.json" in files}
    common = ids if common is None else common & ids
tasks = sorted(random.Random(SEED).sample(sorted(common), N))

# 3. visible/ (lu par le filtre) et hidden/ (évaluation seulement)
ds = load_dataset("SWE-bench/SWE-bench_Verified", split="test")
assert len(ds) == 500
rows = {r["instance_id"]: r for r in ds}
for iid in tasks:
    r = rows[iid]
    write(f"data/visible/{iid}/issue.md", r["problem_statement"])
    write(f"data/visible/{iid}/meta.json", json.dumps({k: r[k] for k in ("repo", "base_commit")}))
    write(f"data/hidden/{iid}/gold.json", json.dumps(
        {k: r[k] for k in ("patch", "test_patch", "FAIL_TO_PASS", "PASS_TO_PASS")}))
    for name, repo in repos.items():
        write(f"data/visible/{iid}/{name}.diff", git(repo, "show", f"HEAD:{iid}/patch.diff"))
        write(f"data/hidden/{iid}/{name}.report.json", git(repo, "show", f"HEAD:{iid}/report.json"))

# 4. Trace pour rejouer
write("data/sources.json", json.dumps({
    "graine": SEED, "taches": tasks,
    "commits": {n: git(d, "rev-parse", "HEAD").strip() for n, d in {"experiments": exp, **repos}.items()},
}, indent=2))
print(f"Tâches communes : {len(common)}. Tirées : {len(tasks)}. Patchs : {len(tasks) * 3}.")
