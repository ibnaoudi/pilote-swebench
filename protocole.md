# Protocole du pilote : règle de sélection
- Agents : soumissions mini-SWE-agent 2.0.0 sur SWE-bench Verified ;
  la meilleure, la médiane (la plus basse des deux si nombre pair) et la moins bonne au score officiel.
- Tâches : 20, tirage aléatoire (graine 20261230) parmi les tâches communes avec patch et rapport.
- Aucune exclusion après tirage ; patchs vides ou inapplicables comptés et signalés.

## Modification : modèle de la preuve B
- Gemini 4 Hydrogen remplacé par Gemini Helium : les générations Hydrogen dépassaient le délai.
- Les 3 patchs jugés par Hydrogen sont écartés ; les 60 sont jugés par Helium, mêmes prompts.

## Preuve C : choix des tests
- Pour chaque module modifié : tests/test_<module>.py voisin ; sinon tous les test_*.py de ce dossier tests/.
- Les modifications de tests du patch sont retirées. Tests lancés deux fois avant patch.
- Régression : test réussi deux fois avant et non réussi après.

## Preuve C : correction de la règle (avant tout passage sur l'échantillon)
- matplotlib, scikit-learn, sympy : tests voisins du module modifié.
- django, sphinx, pytest, requests : suite complète.

## Preuve C : précision (avant tout passage sur l'échantillon)
- Tests voisins : dossier tests/ le plus proche en remontant depuis le module ;
  test_<module sans "_" initial>.py s'il existe, sinon tous les test_*.py de ce dossier.
