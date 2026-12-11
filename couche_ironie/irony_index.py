#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
couche_ironie / irony_index.py
==============================

Couche d'AGREGATION "ironie" par-dessus l'analyseur-grize (v17.x).

Statut : PROTOTYPE. Les poids et le seuil sont provisoires, calés a la main
sur une veille de presse factuelle. A retoucher des qu'un corpus d'opinion
etiquete sera disponible.

Ce que fait ce script
---------------------
Il relit une sortie batch de l'analyseur (JSON : un objet ou une liste
d'objets) et calcule, par piece, un INDICE D'IRONIE motive. Il NE MODIFIE
PAS l'analyseur : c'est une couche en aval, qui ne fait que sommer des
champs deja produits. Elle corrige le fait que le drapeau global
`ironie_detectee` ne se leve quasiment jamais (0 sur 447 pieces d'une veille),
alors que les indices locaux de l'ironie sont, eux, bien calcules.

Principe (pourquoi ca marche)
-----------------------------
L'ironie n'est pas une propriete de la phrase, c'est un DEDOUBLEMENT
ENONCIATIF : le locuteur met en scene une voix dont il ne prend pas en
charge le point de vue, pour s'en distancier (Ducrot, polyphonie ;
Sperber & Wilson, mention echoique). Sa signature n'est donc pas la
non-adhesion, mais la combinaison : voix MISE EN SCENE et DESAVOUEE,
+ refutation, + inflation (demesure). Ces ingredients sont deja dans la
sortie de l'analyseur (champ `pec`, `determinations`, `operations`), il
suffit de les agreger sur un empan.

Lecon v1 -> v2 (gardee ici pour memoire)
----------------------------------------
- v1 (naif) : clef sur la simple "non-adhesion" (polarite positive non
  assumee). Resultat : 81 / 447 pieces flaggees, en majorite du REPORTAGE
  (un journaliste qui cite sans endosser n'est PAS ironique). Trop gourmand.
- v2 (ce fichier) : clef sur la signature enonciative ci-dessus.
  Resultat : 9 / 447. Le bruit tombe. La precision est tout entiere dans
  la ponderation, pas dans de nouveaux indices.

Limite connue (a traiter en amont)
----------------------------------
Ironie et POLEMIQUE partagent la meme structure (voix mise en scene et
desavouee). Le vrai discriminant est : A QUI la voix exhibee est-elle
attribuee ? A un adversaire NOMME -> polemique rapportee. A personne, a une
DOXA DIFFUSE (le "on" des plateaux) -> ironie. Le champ `source`
(locuteur / enonciateur_mis_en_scene / nommee) est le bon levier, mais il
gagnerait, DANS L'ANALYSEUR, un tag "voix de doxa diffuse" qui separerait
enfin l'ironie de la polemique. Tant que ce tag n'existe pas, cette couche
sur-detecte un peu sur les textes polemiques.

Genres
------
Sur une veille factuelle, un petit nombre de presomptions est presque la
bonne reponse : le factuel est pauvre en ironie. Le banc d'essai pertinent
est le genre OPINION (chroniques, tribunes, editos). Temoin positif
recommande : une chronique franchement ironique (ex. un "decryptage"
mediatique) qui sortait 0 avec l'analyseur seul.

Champs lus dans la sortie de l'analyseur
----------------------------------------
- pec[].source            (ex. "enonciateur_mis_en_scene", "locuteur", "nommee")
- pec[].adhesion          (ex. "refutee", "suspendue", "contestee", "totale")
- pec[].fonction          (ex. "refutation")
- pec[].modalite          (texte libre ; on y cherche "ironi", "antiphras", "derision")
- determinations[].classe_objet.pole   (ex. "inflation")
- determinations[].marquage, operations[].marquage  ("lambda_distance")
- operations[].hyperbole  (booleen)
- antiphrase              (liste ; si non vide, indice fort)
- ironie_detectee         (pour comparaison seulement)

Usage
-----
    python3 -I irony_index.py resultats_batch.json

(-I : execution isolee, recommandee pour lire un JSON non fiable.)

Sortie
------
Un comptage (analyseur vs couche) et le top des presomptions, chacune avec
les raisons qui l'ont declenchee. L'indice est un SOUPCON GRADUE qui montre
ses raisons, pas un verdict binaire : un drapeau pour le lecteur.

Reglages
--------
SEUIL et les poids ci-dessous sont faits pour etre modifies.
"""
import json
import sys
import re

# --- reglages (provisoires) ---
SEUIL = 3.5                      # indice minimal pour lever une presomption
DISTANCE = {"refutee", "suspendue", "contestee"}   # adhesions de mise a distance
IRONIE_MOTS = re.compile(r"ironi|antiphras|d[eé]rision", re.I)


def titre(item):
    t = (item.get("texte") or item.get("texte_analyse") or "").strip()
    return t.split("\n", 1)[0][:88]


def score_item(item):
    """Retourne (total, core, raisons).
    core = indices STRUCTURELS (enonciatifs) ; necessaires pour flaguer.
    boost = indices de surface (hyperbole, marques de distance) ; ne comptent
            que si un noyau structurel est deja present (sinon le reportage,
            plein de guillemets, declencherait a tort).
    """
    core = 0.0
    boost = 0.0
    raisons = []
    staged_mocked = 0

    for p in (item.get("pec") or []):
        src = p.get("source") or ""
        adh = p.get("adhesion") or ""
        fon = p.get("fonction") or ""
        mod = p.get("modalite") or ""
        if src == "enonciateur_mis_en_scene" and adh in DISTANCE:
            core += 3          # voix exhibee ET desavouee = signature d'antiphrase
            staged_mocked += 1
        elif src == "enonciateur_mis_en_scene":
            core += 1.0
        if fon == "refutation":
            core += 1.0
            raisons.append("refutation")
        if IRONIE_MOTS.search(mod):
            core += 1.5
            raisons.append("modalite: %s" % mod)
    if staged_mocked:
        raisons.append("%d voix mise(s) en scene et desavouee(s)" % staged_mocked)

    for d in (item.get("determinations") or []):
        co = d.get("classe_objet") or {}
        if co.get("pole") == "inflation":
            core += 1.5
            raisons.append("classe-objet en inflation")

    if item.get("antiphrase"):
        core += 3
        raisons.append("antiphrase signalee")

    # boosters de surface
    hyp = sum(1 for op in (item.get("operations") or []) if op.get("hyperbole"))
    dist = sum(1 for op in (item.get("operations") or []) if op.get("marquage") == "lambda_distance")
    dist += sum(1 for d in (item.get("determinations") or []) if d.get("marquage") == "lambda_distance")
    if hyp:
        boost += min(hyp, 4) * 0.3
    if dist:
        boost += min(dist, 4) * 0.3

    total = core + (boost if core > 0 else 0)   # pas de flag sur surface seule
    if hyp and core > 0:
        raisons.append("%d hyperbole(s)" % hyp)
    if dist and core > 0:
        raisons.append("%d marque(s) de distance" % dist)
    return round(total, 1), round(core, 1), raisons


def main(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        data = [data]

    rows = []
    for it in data:
        tot, core, rs = score_item(it)
        rows.append((tot, core, rs, it))

    n = len(rows)
    analyseur = sum(1 for _, _, _, it in rows if it.get("ironie_detectee") is True)
    flag = sum(1 for t, c, _, _ in rows if t >= SEUIL and c > 0)
    fort = sum(1 for t, c, _, _ in rows if t >= 6 and c > 0)

    print("Pieces analysees                         : %d" % n)
    print("ironie_detectee (analyseur actuel)       : %d" % analyseur)
    print("presomption d'ironie (couche, >= %s)     : %d" % (SEUIL, flag))
    print("  dont forte (>= 6)                      : %d" % fort)
    print()
    print("=== Top presomptions ===")
    for tot, core, rs, it in sorted(rows, key=lambda x: -x[0])[:16]:
        if tot < SEUIL:
            break
        seen = set()
        rr = [r for r in rs if not (r in seen or seen.add(r))]
        print("[%5s] %s" % (tot, titre(it)))
        print("        %s" % ", ".join(rr[:6]))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python3 -I irony_index.py resultats_batch.json", file=sys.stderr)
        sys.exit(2)
    main(sys.argv[1])
