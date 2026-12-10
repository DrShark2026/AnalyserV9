#!/usr/bin/env python3
"""Veille RSS pour l'analyseur Grize–Charconnet.

Récupère les fils listés dans feeds.json, garde les articles qui parlent
des thèmes de mots_cles.json, et écrit un corpus du jour au format de
l'analyseur (id, source, categorie, langue, date, lien, themes, texte).
Chaque article porte aussi un score (passages repérés, ceux du titre
comptent double), dans_titre (un mot-clé figure dans le titre) et
mnemoniques_collecte (les mots de la liste « mnemoniques » trouvés, sans effet sur la
sélection). Les articles d'un fil à « texte_complet »: false portent
statut_texte « resume » : complet.py ne cherche pas leur texte. Un fil qui
porte une liste « themes » n'est cherché que pour ces thèmes ; « pays » est
recopié dans chaque article. « exclure_pres_de » écarte un mot repère du fil
quand un des mots donnés en est séparé par PROCHE mots ou moins (« lycéen »
près de « Parcoursup », « manifestation » près de « Bolsonaro » chez Europe 1) ;
« _exclure_pres_de » de mots_cles.json fait de même pour tous les fils
(« expulsé » près de « militants » ou « meeting »). Un article
dont le titre ou le début du chapô contient « Sponsored », « Partner content »,
« Contenu sponsorisé » ou « [Sponso] » porte categorie « sponsorise » : il
n'entre dans aucun lot. « exclure_rubriques » marque hors_lots les articles du
fil classés dans une de ces rubriques du fil (<category>) : ils restent dans le
corpus mais n'entrent dans aucun lot. Les « _sous_themes » de mots_cles.json
(confinement, bulle pour l'IA) ne font pas retenir un article : leurs mots ne
sont cherchés que dans un article qui a déjà le thème par un de ses mots (pas
par theme_defaut), comptent alors dans mots_reperes et le score, et le nom de
la famille va dans sous_theme. Les « _pas_seuls » (« Claude » pour l'IA) ne
comptent que si l'article a déjà le thème par un autre mot, ou si le fil a ce
thème pour theme_defaut : Claude Monet ne fait pas un article sur l'IA.
Les « _suivis » ({thème: sous_theme}, chine_ia -> geopolitique_puces) sont des
thèmes de suivi : ils font retenir un article et lui donnent ce sous_theme, sont
cherchés dans tous les fils, mais ne comptent ni dans le score ni dans dans_titre,
n'empêchent pas theme_defaut et n'entrent dans aucun lot ; le bilan donne leur
nombre de nouveaux articles.
Une collecte lancée avant HEURE_COLLECTE (19 h, l'heure de veille.timer) alors que
la veille n'a pas de corpus est un rattrapage : elle écrit veille_<veille>.json, et
complet.py puis lots.py, qui prennent le dernier fichier, travaillent sur celui-là.
Un fil dont le certificat est refusé (réseau qui intercepte le HTTPS : portail
Wi-Fi, filtre, antivirus) est retenté une fois, ATTENTE_CERTIFICAT (5 min) après la
fin des autres fils ; pas en --test. La vérification du certificat n'est jamais levée.
Deux requêtes au même site sont espacées d'ESPACEMENT_MEME_SITE (20 s) : les fils
Google News se suivent dans feeds.json et Google répondait « 429 Too Many Requests ».
Un fil qui reçoit quand même un 429 est retenté une fois avec les certificats refusés.
Un article déjà dans registre.json n'est pas repris : la clé est le sha1 du lien
normalisé (comme dans dossier.py), un ancien registre est réindexé à la lecture.

Usage :
    python3 collect_rss.py                 # collecte normale
    python3 collect_rss.py --jours 3       # seulement les articles des 3 derniers jours
    python3 collect_rss.py --tous          # sans filtre de mots-clés
    python3 collect_rss.py --test          # vérifie que chaque fil répond, sans rien écrire

Aucune dépendance : uniquement la bibliothèque standard de Python.
"""
import argparse
import datetime as dt
import email.utils
import gzip
import hashlib
import html
import json
import re
import ssl
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ICI = Path(__file__).resolve().parent
SORTIE = ICI / "corpus"
REGISTRE = ICI / "registre.json"
UA = "Mozilla/5.0 (veille-analyseur-grize; usage de recherche)"
SUIVI = re.compile(r"^(utm_|at_|xtor$|oc$|fbclid$|gclid$)")   # paramètres de suivi, retirés des liens
PROCHE = 8   # « près de » pour exclure_pres_de : nombre de mots au plus entre les deux
HEURE_COLLECTE = 19   # heure de veille.timer : avant elle, une collecte peut rattraper celle de la veille
ATTENTE_CERTIFICAT = 300   # secondes avant de retenter un fil dont le certificat a été refusé (ou en 429)
ESPACEMENT_MEME_SITE = 20  # secondes au moins entre deux requêtes au même site (Google News : 429)


# ---------- utilitaires ----------

def sans_accents(t):
    t = unicodedata.normalize("NFD", t)
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower()


def nettoyer_html(t):
    t = re.sub(r"<[^>]+>", " ", t or "")
    t = html.unescape(t)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s+([.,)])", r"\1", t)       # pas d'espace avant point, virgule, parenthèse (laissé par les balises)
    t = re.sub(r"(['’(])\s+", r"\1", t)       # ni après une apostrophe
    return t.strip()


def date_iso(brut):
    """Convertit une date RSS (RFC 822) ou Atom (ISO 8601) en AAAA-MM-JJ."""
    if not brut:
        return None
    brut = brut.strip()
    try:
        return email.utils.parsedate_to_datetime(brut).date().isoformat()
    except Exception:
        pass
    try:
        return dt.datetime.fromisoformat(brut.replace("Z", "+00:00")).date().isoformat()
    except Exception:
        return None


def normaliser(url):
    """Lien comparable : https, hôte en minuscules sans « www. », sans fragment, sans / final ni paramètres
    de suivi (utm_…, xtor, fbclid…). Un identifiant qui n'est pas une adresse web (guid urn:…) reste tel quel."""
    p = urllib.parse.urlsplit(url.strip())
    if p.scheme.lower() not in ("http", "https") or not p.netloc:
        return url.strip()
    hote = p.netloc.lower().removeprefix("www.")
    requete = urllib.parse.urlencode([(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not SUIVI.match(k)])
    return urllib.parse.urlunsplit(("https", hote, p.path.rstrip("/"), requete, ""))


def cle_lien(lien):
    """Clé du registre : début du sha1 du lien normalisé."""
    return hashlib.sha1(normaliser(lien).encode()).hexdigest()[:16]


def lire_registre():
    """registre.json, réindexé par cle_lien : les entrées d'avant la normalisation (clé du lien brut)
    changent de clé ; deux liens qui ne diffèrent que par le suivi n'en font qu'un (le premier vu reste)."""
    if not REGISTRE.exists():
        return {}
    registre = {}
    for v in sorted(json.loads(REGISTRE.read_text("utf-8")).values(), key=lambda v: v.get("vu_le", "")):
        registre.setdefault(cle_lien(v["lien"]), v)
    return registre


def motif(mot, exact_max=3):
    """Mot court (exact_max lettres ou moins) : mot exact. Sinon : début de mot, suffixes permis (migrant -> migrants)."""
    m = re.escape(sans_accents(mot))
    if len(mot) <= exact_max:
        return re.compile(r"(?<!\w)" + m + r"(?!\w)")
    return re.compile(r"(?<!\w)" + m)


ACCORD = r"(?:e?s|e|x)?"   # pluriel et féminin : réfugié -> réfugiés, réfugiée ; pas réfugier


def mot_entier(mot, exact_max=3):
    """Mot repère : mot entier, avec pluriel ou féminin sur chaque mot de plus de exact_max lettres
    (titre de séjour -> titres de séjour). « réfugié » ne prend donc pas « se réfugier »."""
    parties = []
    for p in sans_accents(mot).split(" "):
        parties.append(re.escape(p) + ("" if len(p) <= exact_max else ACCORD))
    return re.compile(r"(?<!\w)" + " ".join(parties) + r"(?!\w)")


def hors_exclusions(spans, exclusions):
    """Garde les passages qui ne tombent pas dans une expression exclue (« catholique » dans « Université catholique »)."""
    return [(d, f) for d, f in spans if not any(ed <= d and f <= ef for ed, ef in exclusions)]


def loin_de(spans, t, regles):
    """Garde les passages qui ne sont pas près d'un mot écartant (« lycéens » près de « Parcoursup »)."""
    def pres(d, f, voisins):
        return any(len(re.findall(r"\w+", t[min(f, vf):max(d, vd)])) <= PROCHE   # mots entre les deux
                   for rx_v in voisins for vd, vf in (m.span() for m in rx_v.finditer(t)))
    return [(d, f) for d, f in spans
            if not any(rx.fullmatch(t[d:f]) and pres(d, f, voisins) for rx, voisins in regles)]


def occurrences(spans):
    """Nombre de passages repérés, en fusionnant les chevauchements (migrant / migrants, deport / deportation)."""
    n, fin = 0, -1
    for debut, f in sorted(spans):
        if debut >= fin:
            n += 1
        fin = max(fin, f)
    return n


# « partner content » et « contenu sponsorisé » ne servent qu'à étiqueter ; « sponsored » seulement en
# étiquette (en tête, suivi de « : », « | », « ] », « ) » ou précédé de « | », « [ », « ( »),
# pas dans « a bill sponsored by » ni « sponsored access » ; « [sponso] » entre crochets (Numerama)
SPONSOR = re.compile(r"(?<!\w)(?:partner content|contenu sponsorise)(?!\w)"
                     r"|^\W*sponsored(?!\w)|(?<!\w)sponsored\s*[:|\])]|[|\[(]\s*sponsored(?!\w)"
                     r"|\[\s*sponso\s*\]")
DEBUT_RESUME = 300   # « début du texte » : les premiers caractères du chapô


def sponsorise(titre_norm, resume_norm):
    """Vrai si le titre ou le début du chapô (déjà sans accents ni majuscules) annonce un contenu sponsorisé."""
    return bool(SPONSOR.search(titre_norm) or SPONSOR.search(resume_norm[:DEBUT_RESUME]))


# ---------- lecture des fils ----------

def lire_reponse(r):
    """Corps de la réponse ; certains serveurs (DeepMind) l'envoient en gzip sans qu'on le demande."""
    brut = r.read()
    if r.headers.get("Content-Encoding", "").lower() == "gzip":
        brut = gzip.decompress(brut)
    return brut


_derniere_requete = {}   # site -> time.monotonic() de la dernière requête


def espacer(url, espacement=ESPACEMENT_MEME_SITE):
    """Attend qu'espacement secondes soient passées depuis la dernière requête à ce site."""
    site = urllib.parse.urlsplit(url).hostname or ""
    if site in _derniere_requete:
        reste = espacement - (time.monotonic() - _derniere_requete[site])
        if reste > 0:
            time.sleep(reste)
    _derniere_requete[site] = time.monotonic()


def telecharger(url, timeout=20):
    espacer(url)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return lire_reponse(r)


def local(tag):
    return tag.split("}", 1)[-1] if "}" in tag else tag


def enfant(el, nom):
    for c in el:
        if local(c.tag) == nom:
            return c
    return None


def texte_de(el, *noms):
    for n in noms:
        c = enfant(el, n)
        if c is not None:
            if n == "link" and c.get("href"):
                return c.get("href")
            if (c.text or "").strip():
                return c.text.strip()
    return ""


def certificat_refuse(e):
    """Vrai si l'erreur vient d'un certificat refusé (urlopen l'enveloppe dans une URLError)."""
    if isinstance(e, urllib.error.URLError):
        e = e.reason
    return isinstance(e, ssl.SSLCertVerificationError)


def trop_de_requetes(e):
    """Vrai si le site a répondu 429 Too Many Requests."""
    return isinstance(e, urllib.error.HTTPError) and e.code == 429


def lire_fils(feeds, echecs, attente=ATTENTE_CERTIFICAT):
    """Donne (fil, articles) pour chaque fil lu ; les fils illisibles vont dans echecs.
    Un certificat refusé tient souvent au réseau du moment (portail Wi-Fi, filtre qui
    intercepte le HTTPS) : le fil est retenté une fois, attente secondes après les
    autres (attente=0 : pas de nouvel essai)."""
    a_retenter = []
    for f in feeds:
        try:
            articles = lire_fil(telecharger(f["url"]))
        except Exception as e:
            if attente and (certificat_refuse(e) or trop_de_requetes(e)):
                a_retenter.append(f)
            else:
                echecs.append((f["nom"], str(e)[:120]))
            continue
        yield f, articles
    if not a_retenter:
        return
    print(f"Certificat refusé ou 429 pour {len(a_retenter)} fil(s) ({', '.join(f['nom'] for f in a_retenter)}) : "
          f"nouvel essai dans {attente // 60} min", flush=True)
    time.sleep(attente)
    for f in a_retenter:
        try:
            articles = lire_fil(telecharger(f["url"]))
        except Exception as e:
            echecs.append((f["nom"], f"{str(e)[:100]} (encore au nouvel essai)"))
            continue
        yield f, articles


def lire_fil(octets):
    """Renvoie une liste de dicts {titre, lien, date, resume, auteur, rubriques} pour RSS 2.0 ou Atom."""
    racine = ET.fromstring(octets)
    items = [e for e in racine.iter() if local(e.tag) in ("item", "entry")]
    articles = []
    for it in items:
        articles.append({
            "titre": nettoyer_html(texte_de(it, "title")),
            "lien": texte_de(it, "link", "guid", "id"),
            "date": date_iso(texte_de(it, "pubDate", "published", "updated", "date")),
            "resume": nettoyer_html(texte_de(it, "description", "summary", "encoded", "content")),
            "auteur": texte_de(it, "creator", "author"),
            "rubriques": [nettoyer_html(c.text) for c in it if local(c.tag) == "category" and c.text],
        })
    return articles


# ---------- programme principal ----------

def jour_du_corpus(aujourdhui):
    """Date du corpus à écrire. Avant HEURE_COLLECTE, si la veille n'a pas de corpus, la collecte
    de la veille a été manquée (portable éteint) : celle-ci, lancée en rattrapage au démarrage par
    Persistent=true, est datée de la veille. Sinon, du jour."""
    hier = aujourdhui - dt.timedelta(days=1)
    if dt.datetime.now().hour < HEURE_COLLECTE and not (SORTIE / f"veille_{hier.isoformat()}.json").exists():
        return hier
    return aujourdhui


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jours", type=int, default=None, help="ne garder que les articles des N derniers jours")
    ap.add_argument("--tous", action="store_true", help="ne pas filtrer par mots-clés")
    ap.add_argument("--test", action="store_true", help="tester les fils sans rien écrire")
    args = ap.parse_args()

    feeds = [f for f in json.loads((ICI / "feeds.json").read_text("utf-8"))["feeds"] if f.get("actif", True)]
    mots_cles = json.loads((ICI / "mots_cles.json").read_text("utf-8"))
    mnemo = {lg: [(m, motif(m, exact_max=4)) for m in mots] for lg, mots in mots_cles.get("mnemoniques", {}).items()}
    themes = {k: v for k, v in mots_cles.items() if not k.startswith("_") and k != "mnemoniques"}
    motifs = {th: {lg: [(m, mot_entier(m)) for m in mots] for lg, mots in langs.items()} for th, langs in themes.items()}
    exclusions = {th: [mot_entier(e) for e in exprs] for th, exprs in mots_cles.get("_exclusions", {}).items()}
    pres_de_tous = [(mot_entier(m), [mot_entier(v) for v in voisins])
                    for m, voisins in mots_cles.get("_exclure_pres_de", {}).items()]
    pas_seuls = {th: set(mots) for th, mots in mots_cles.get("_pas_seuls", {}).items()}
    sous_motifs = {th: {nom: [(m, mot_entier(m)) for m in mots] for nom, mots in familles.items()}
                   for th, familles in mots_cles.get("_sous_themes", {}).items()}
    suivis = mots_cles.get("_suivis", {})     # thème de suivi -> sous_theme (chine_ia -> geopolitique_puces)

    registre = lire_registre()
    aujourdhui = dt.date.today()
    jour = jour_du_corpus(aujourdhui)
    limite = (aujourdhui - dt.timedelta(days=args.jours)).isoformat() if args.jours else None

    retenus, echecs, bilan = [], [], []
    for f, articles in lire_fils(feeds, echecs, 0 if args.test else ATTENTE_CERTIFICAT):
        gardes = 0
        pres_de = pres_de_tous + [(mot_entier(m), [mot_entier(v) for v in voisins])
                                  for m, voisins in f.get("exclure_pres_de", {}).items()]
        for a in articles:
            if not a["lien"] or not a["titre"]:
                continue
            if a["auteur"] in f.get("exclure_auteurs", []):
                continue
            if limite and a["date"] and a["date"] < limite:
                continue
            cle = cle_lien(a["lien"])
            if cle in registre:
                continue
            if sans_accents(a["resume"]) == sans_accents(a["titre"]):
                a["resume"] = ""     # fil sans chapô qui répète le titre (Anthropic) : il compterait deux fois
            titre_norm, resume_norm = sans_accents(a["titre"]), sans_accents(a["resume"])
            trouves, mots, sous, zones = [], [], [], {"titre": [], "resume": []}

            def repere(th, rx):
                """Vrai si le mot est dans le titre ou le chapô ; ses passages vont dans zones
                (sauf pour un thème de suivi, qui ne compte pas dans le score)."""
                trouve = False
                for zone, t in (("titre", titre_norm), ("resume", resume_norm)):
                    exclus = [e.span() for rx_e in exclusions.get(th, []) for e in rx_e.finditer(t)]
                    spans = loin_de(hors_exclusions([m.span() for m in rx.finditer(t)], exclus), t, pres_de)
                    if th not in suivis:
                        zones[zone] += spans
                    trouve = trouve or bool(spans)
                return trouve

            for th, langs in motifs.items():
                if "themes" in f and th not in f["themes"] and th not in suivis:
                    continue     # thème que ce fil ne cherche pas (fils hors de France : pas d'analogies historiques)
                seuls = pas_seuls.get(th, set())
                for mot, rx in langs.get(f["langue"], []):
                    if mot not in seuls and repere(th, rx):
                        trouves.append(th)
                        mots.append(mot)
                if th in trouves or f.get("theme_defaut") == th:     # « Claude » seul : peut-être Monet
                    for mot, rx in langs.get(f["langue"], []):
                        if mot in seuls and repere(th, rx):
                            trouves.append(th)
                            mots.append(mot)
            par_defaut = not set(trouves) - set(suivis) and bool(f.get("theme_defaut"))   # un suivi seul n'ôte pas theme_defaut
            if par_defaut:
                trouves.append(f["theme_defaut"])
            for th, familles in sous_motifs.items():
                if th not in trouves or par_defaut:
                    continue     # « bulle » ou « cage » seuls ne font pas un article sur l'IA, même sur un fil IA
                for nom, liste in familles.items():
                    for mot, rx in liste:
                        if repere(th, rx):
                            sous.append(nom)
                            mots.append(mot)
            sous += [nom for th, nom in suivis.items() if th in trouves]
            n_titre, n_resume = occurrences(zones["titre"]), occurrences(zones["resume"])
            if not trouves and not args.tous:
                continue
            mnemoniques = sorted(m for m, rx in mnemo.get(f["langue"], []) if rx.search(titre_norm) or rx.search(resume_norm))
            gardes += 1
            article = {
                "id": f"{jour.isoformat()}-{cle}",
                "source": f["nom"],
                "categorie": "sponsorise" if sponsorise(titre_norm, resume_norm) else f["categorie"],
                "pays": f.get("pays", ""),
                "orientation": f.get("orientation", ""),
                "degre": f.get("degre", ""),
                "posture_ia": f.get("posture_ia", ""),
                "langue": f["langue"],
                "date": a["date"],
                "lien": a["lien"],
                "themes": sorted(set(trouves)),
                "sous_theme": sorted(set(sous)),
                "mots_reperes": sorted(set(mots)),
                "score": 2 * n_titre + n_resume,
                "dans_titre": n_titre > 0,
                "theme_par_defaut": par_defaut,
                "mnemoniques_collecte": mnemoniques,
                "texte": a["titre"] + ("\n\n" + a["resume"] if a["resume"] else ""),
                "verite_terrain": None,
            }
            rubrique = next((r for r in a["rubriques"] if r in f.get("exclure_rubriques", [])), None)
            if rubrique:
                article["hors_lots"] = f"rubrique {rubrique}"
            if f.get("texte_complet") is False:
                article["statut_texte"] = "resume"     # le site refuse le texte complet : complet.py ne le cherche pas
            retenus.append(article)
            registre[cle] = {"lien": a["lien"], "vu_le": aujourdhui.isoformat()}
        bilan.append((f["nom"], len(articles), gardes))

    print("\nFils lus :")
    for nom, n, g in bilan:
        print(f"  {nom:<40} {n:>4} articles, {g:>3} retenus")
    if echecs:
        print("\nFils en échec (adresse à vérifier dans feeds.json) :")
        for nom, err in echecs:
            print(f"  {nom:<40} {err}")

    if args.test:
        print("\nMode test : rien n'a été écrit.")
        return 0
    if not retenus:
        print("\nAucun nouvel article retenu aujourd'hui.")
        for th, nom in suivis.items():
            print(f"Suivi {th} / {nom} : 0 nouvel article")
        return 0

    SORTIE.mkdir(exist_ok=True)
    fichier = SORTIE / f"veille_{jour.isoformat()}.json"
    if jour != aujourdhui:
        print(f"\nRattrapage : pas de corpus du {jour.isoformat()} (collecte de {HEURE_COLLECTE} h manquée), "
              f"articles écrits à cette date")
    anciens = json.loads(fichier.read_text("utf-8")) if fichier.exists() else []
    fichier.write_text(json.dumps(anciens + retenus, ensure_ascii=False, indent=2), "utf-8")
    REGISTRE.write_text(json.dumps(registre, ensure_ascii=False, indent=1), "utf-8")
    print(f"\n{len(retenus)} nouveaux articles écrits dans {fichier.relative_to(ICI)}")
    for th, nom in suivis.items():
        n = sum(1 for a in retenus if th in a["themes"])
        print(f"Suivi {th} / {nom} : {n} nouvel(s) article(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
