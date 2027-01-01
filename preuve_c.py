"""Preuve C : tests existants du dépôt, avant et après patch. Aucun modèle, aucune API."""
import argparse, json, posixpath, re, subprocess, sys, tempfile, time
import xml.etree.ElementTree as ET
from pathlib import Path
from swebench.harness.utils import load_swebench_dataset, make_test_spec
from preuve_d import est_test, fichiers

ACTIVER = "source /opt/miniconda3/etc/profile.d/conda.sh && conda activate testbed && "

def docker(image, commande, montage=None):
    args = ["docker", "run", "--rm", "--network", "none", "-w", "/testbed"]
    if montage:
        args += ["-v", f"{montage}:/essai:ro"]
    return subprocess.run(args + [image, "timeout", "2700", "bash", "-c", commande],
                          capture_output=True, text=True, errors="replace")

def sans_tests(diff):
    """Retire du patch les modifications de fichiers de tests."""
    blocs = re.split(r"(?m)^(?=diff --git )", diff)
    return "".join(b for b in blocs if b.startswith("diff --git ")
                   and not any(p and est_test(p) for p in fichiers(b)[0]))

def choisir(diff, existants):
    """Règle : test_<module>.py à côté du module ; sinon tous les tests du dossier tests/ voisin."""
    choisis = set()
    for a, b in fichiers(diff):
        p = a or b
        if not p.endswith(".py"):
            continue
        dossier, nom = posixpath.split(p)
        while True:  # dossier tests/ le plus proche, en remontant
            prefixe = posixpath.join(dossier, "tests", "test_")
            voisins = {f for f in existants if f.startswith(prefixe) and f.count("/") == prefixe.count("/")}
            if voisins:
                direct = prefixe + nom.lstrip("_")
                choisis |= {direct} if direct in voisins else voisins
                break
            if not dossier:
                break
            dossier = posixpath.dirname(dossier)
    return sorted(choisis)

def tester(image, tests, patch=None, outil="pytest"):
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp).chmod(0o755)
        cmd = ACTIVER
        if patch:
            Path(tmp, "p.diff").write_text(patch, encoding="utf-8")
            cmd += "{ git apply /essai/p.diff || exit 3; } && "
        if outil == "sympy":
            liste = " ".join(f"'{t}'" for t in tests)
            cmd += f"PYTHONWARNINGS=ignore::UserWarning,ignore::SyntaxWarning bin/test -C --verbose {liste} 2>&1; true"
            return lire_sympy(docker(image, cmd, tmp))
        if outil == "django":  # suite complète ; sortie texte, un test par ligne
            cmd += "export LANG=C.UTF-8; python tests/runtests.py --settings=test_sqlite --parallel 1 -v 2 2>&1; true"
            return lire_django(docker(image, cmd, tmp))
        liste = " ".join(f"'{t}'" for t in tests)
        option = "--continue-on-collection-errors" if outil.startswith("suite:") else "-p no:cacheprovider"
        cmd += f"{{ python -m pytest -q {option} --junitxml=/tmp/r.xml {liste} >&2; cat /tmp/r.xml; }}"
        r = docker(image, cmd, tmp)
    if r.returncode != 0 or not r.stdout.strip():
        return None, f"code {r.returncode} : {r.stderr[-2000:]}"
    cas = ET.fromstring(r.stdout[r.stdout.index("<"):]).iter("testcase")
    reussis = {f'{c.get("classname")}::{c.get("name")}' for c in cas
               if not any(e.tag in ("failure", "error", "skipped") for e in c)}
    return reussis, r.stderr[-2000:]

def lire_django(r):
    if r.returncode != 0 or not re.search(r"(?m)^Ran \d+ tests? in ", r.stdout):
        return None, f"code {r.returncode} : {r.stdout[-3000:]}"
    reussis, courant = set(), None
    for ligne in r.stdout.splitlines():
        m = re.match(r"(\S+ \([\w.]+\))", ligne)
        if m:
            courant = m.group(1)
        if courant and " ... " in ligne:
            if ligne.rstrip().endswith(" ... ok"):
                reussis.add(courant)
            courant = None
    return reussis, r.stdout[-2000:]

def lire_sympy(r):
    if r.returncode != 0 or "tests finished:" not in r.stdout:
        return None, f"code {r.returncode} : {r.stdout[-3000:]}"
    reussis, fichier = set(), ""
    for ligne in r.stdout.splitlines():
        m = re.match(r"(\S+\.py)\[\d+\]", ligne)
        if m:
            fichier = m.group(1)
        m = re.match(r"(test_\w+) ok\b", ligne)
        if m:
            reussis.add(f"{fichier}::{m.group(1)}")
    return reussis, r.stdout[-2000:]

def evaluer(image, existants, diff, outil, memoire):
    diff = sans_tests(diff)
    if not diff:
        return {"etat": "patch_vide"}
    if outil.startswith("suite:"):  # suite complète du dépôt, avec pytest
        tests = [outil.split(":")[1]]
    else:
        tests = ["suite complète"] if outil == "django" else choisir(diff, existants)
    if not tests:
        return {"etat": "aucun_test"}
    cle = tuple(tests)  # les exécutions "avant" servent aux trois patchs
    if cle not in memoire:
        memoire[cle] = (tester(image, tests, outil=outil), tester(image, tests, outil=outil))
    (un, journal1), (deux, journal2) = memoire[cle]
    if un is None or deux is None:
        return {"etat": "echec_avant", "tests": tests, "journal": journal1 if un is None else journal2}
    stables = un & deux  # réussis deux fois avant patch
    if not stables:  # rien à comparer : ce n'est pas "sans régression"
        return {"etat": "echec_avant", "tests": tests, "reussis_avant": 0, "journal": journal1}
    apres, journal = tester(image, tests, diff, outil)
    if apres is None:
        return {"etat": "echec_apres", "tests": tests, "reussis_avant": len(stables), "journal": journal}
    casses = sorted(stables - apres)
    return {"etat": "regression" if casses else "sans_regression", "tests": tests,
            "reussis_avant": len(stables), "instables": len(un ^ deux), "casses": casses}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tache")
    ap.add_argument("--gold", action="store_true", help="essai hors échantillon seulement")
    args = ap.parse_args()
    echantillon = json.loads(Path("data/sources.json").read_text())["taches"]
    if args.gold and args.tache in echantillon:
        sys.exit("Refus : pas de gold patch sur une tâche de l'échantillon.")
    d = load_swebench_dataset("SWE-bench/SWE-bench_Verified", "test", [args.tache])[0]
    outils = {"django/django": "django", "sympy/sympy": "sympy", "astropy/astropy": "pytest",
              "matplotlib/matplotlib": "pytest", "scikit-learn/scikit-learn": "pytest",
              "sphinx-doc/sphinx": "suite:tests", "pytest-dev/pytest": "suite:testing",
              "psf/requests": "suite:tests"}
    outil = outils.get(d["repo"])
    if not outil:
        sys.exit("Dépôt pas encore pris en charge.")
    patchs = {"gold": d["patch"]} if args.gold else {
        f.stem: f.read_text(encoding="utf-8") for f in sorted(Path("data/visible", args.tache).glob("*.diff"))}
    assert patchs, "aucun patch"
    image = make_test_spec(d).image
    subprocess.run(["docker", "pull", "-q", image], check=True)
    existants = set(docker(image, "git ls-files '*.py'").stdout.split())
    sortie = Path("results/preuve_c"); sortie.mkdir(parents=True, exist_ok=True)
    if outil == "suite:tests" and not any(f.startswith("tests/") for f in existants):
        assert "test_requests.py" in existants, "fichier de tests introuvable"
        outil = "suite:test_requests.py"  # anciennes versions de requests
    res, memoire = {}, {}
    for nom, diff in patchs.items():
        debut = time.time()
        res[nom] = evaluer(image, existants, diff, outil, memoire)
        res[nom]["duree_s"] = round(time.time() - debut)
        r = res[nom]
        print(nom, r["etat"], "| réussis avant :", r.get("reussis_avant"), "| cassés :", len(r.get("casses", [])), "| durée (s) :", r["duree_s"])
        if "journal" in r:
            print(r["journal"])
        (sortie / f"{args.tache}.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
