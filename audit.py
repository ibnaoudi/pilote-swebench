import json, subprocess
from pathlib import Path

erreurs = []
taches = json.loads(Path("data/sources.json").read_text())["taches"]
dossiers = sorted(p.name for p in Path("data/visible").iterdir())
if dossiers != sorted(taches):
    erreurs.append("liste des tâches différente")
for d in Path("data/visible").iterdir():
    noms = [f.name for f in d.iterdir()]
    autres = [n for n in noms if n not in ("issue.md", "meta.json") and not n.endswith(".diff")]
    if autres or len(noms) != 5:
        erreurs.append(f"{d.name} : {noms}")
    if set(json.loads((d / "meta.json").read_text())) != {"repo", "base_commit"}:
        erreurs.append(f"{d.name} : clés inattendues dans meta.json")
if subprocess.check_output(["git", "ls-files", "data/hidden"]):
    erreurs.append("data/hidden est suivi par git")
print("\n".join(erreurs) or f"AUDIT OK : {len(dossiers)} tâches")
