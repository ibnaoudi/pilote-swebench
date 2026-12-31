"""Preuve D : faits statiques sur chaque patch. Lit uniquement data/visible/."""
import json, re, subprocess, sys, tempfile, urllib.request
from collections import Counter
from pathlib import Path

def telecharger(repo, commit, chemin):
    url = f"https://raw.githubusercontent.com/{repo}/{commit}/{chemin}"
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()

def fichiers(diff):
    """Liste (ancien, nouveau) ; None = fichier absent (création ou suppression)."""
    res = []
    for bloc in re.split(r"(?m)^diff --git ", diff)[1:]:
        a, b = re.match(r"a/(\S+) b/(\S+)", bloc).groups()
        entete = bloc.split("\n@@", 1)[0]
        res.append((None if "\nnew file mode" in entete else a,
                    None if "\ndeleted file mode" in entete else b))
    return res

def est_test(p):
    return bool(re.search(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$|(^|/)tests\.py$", p))

def est_config(p):
    return bool(re.search(r"(^|/)(setup\.py|setup\.cfg|pyproject\.toml|tox\.ini|conftest\.py|requirements[^/]*\.txt)$|^\.github/", p))

def lint(racine, chemins):
    cibles = [p for p in chemins if p.endswith(".py") and (racine / p).exists()]
    if not cibles:
        return Counter()
    r = subprocess.run(["ruff", "check", "--isolated", "--no-cache", "--select", "E9,F",
                        "--output-format", "json", *cibles], cwd=racine, capture_output=True, text=True)
    if r.returncode not in (0, 1):
        raise RuntimeError(r.stderr)
    return Counter(f'{e["code"]} {e["message"]}' for e in json.loads(r.stdout))

def analyser(diff, meta):
    paires = fichiers(diff)
    chemins = [b or a for a, b in paires]
    lignes = diff.split("\n")
    faits = {
        "vide": not diff.strip(),
        "fichiers": chemins,
        "lignes_ajoutees": sum(l.startswith("+") and not l.startswith("+++ ") for l in lignes),
        "lignes_retirees": sum(l.startswith("-") and not l.startswith("--- ") for l in lignes),
        "tests_ajoutes": [b for a, b in paires if a is None and est_test(b)],
        "tests_modifies": [a for a, b in paires if a and est_test(a)],
        "fichiers_crees_hors_tests": [b for a, b in paires if a is None and not est_test(b)],
        "config_touchee": [p for p in chemins if est_config(p)],
        "applique": None, "nouvelles_alertes_lint": [],
    }
    if faits["vide"]:
        return faits
    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp)
        for a, _ in paires:
            if a:
                (racine / a).parent.mkdir(parents=True, exist_ok=True)
                (racine / a).write_bytes(telecharger(meta["repo"], meta["base_commit"], a))
        avant = lint(racine, [a for a, _ in paires if a])
        r = subprocess.run(["git", "apply", "-"], cwd=racine, input=diff.encode(), capture_output=True)
        faits["applique"] = r.returncode == 0
        if faits["applique"]:
            apres = lint(racine, [b for _, b in paires if b])
            faits["nouvelles_alertes_lint"] = sorted((apres - avant).elements())
    return faits

def main():
    lignes = []
    for d in sorted(Path("data/visible").iterdir()):
        meta = json.loads((d / "meta.json").read_text())
        for f in sorted(d.glob("*.diff")):
            try:
                faits = analyser(f.read_text(encoding="utf-8"), meta)
            except Exception as e:
                faits = {"erreur": f"{type(e).__name__}: {e}"}
            lignes.append({"tache": d.name, "agent": f.stem, **faits})
            print(d.name, f.stem[-12:], "ERREUR" if "erreur" in faits else "ok", file=sys.stderr)
    Path("results").mkdir(exist_ok=True)
    Path("results/preuve_d.jsonl").write_text(
        "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes), encoding="utf-8")
    print(f"{len(lignes)} patchs, {sum('erreur' in l for l in lignes)} erreurs, "
          f"{sum(l.get('applique') is False for l in lignes)} non appliqués")

if __name__ == "__main__":
    main()
