#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Traqueur de notions-marqueurs sur un corpus agrégé (politique, IA, etc.).
Usage:
  python3 traqueur_marqueurs.py corpus_agrege.json --termes "immigration,écolog,laïcité,assistanat" [--figure "Lisnard"] [--window 6] [--out suivi] [--log seismographe.csv] [--date 2026-11-23]
Chaque terme est traité comme un MOTIF (regex-stem) : "écolog" attrape écologie/écologiste/écologique.
Sort : <out>_rapport.txt, <out>_collocations.csv, et (si --log) une ligne datée par marqueur dans le CSV de log (série temporelle)."""
import json, re, argparse, collections, csv, os, datetime

STOP=set("""le la les un une des de du d l et en est sont a à au aux ce cette ces que qui ne pas plus on nous vous ils elle il se sa son ses leur leurs pour par dans sur avec comme tout tous toute mais ou où donc or ni car ont été être avoir fait the a an of to and in is are was were be been that this it its for on with as by at from or not no but we they our their i you he she his her them has have had more most than then so there here about into out over qu c s n y
mots reperes repères themes thèmes theme thème score titre categorie catégorie orientation sous_theme sous-theme posture_ia lien id date langue source canon analyse verite terrain next report
""".split())
# lexiques de TONALITÉ de l'entourage (proxy grossier, À AFFINER) :
POS=re.compile(r"\b(protè\w*|protection|maîtris\w*|intégrat\w*|accueil\w*|solidar\w*|progrès|réussit\w*|espoir|avenir|soutien|défen\w*|fort\w*|réduct\w*|succès|hope|protect\w*|strong|support|success|promise|win\w*)\b",re.I)
NEG=re.compile(r"\b(crise|menace\w*|danger\w*|submersion|invasion|remplacement|peur|échec|chaos|délinquan\w*|insécurit\w*|laxis\w*|puniti\w*|fardeau|catastroph\w*|immonde|déclin|threat\w*|crisis|fear|failure|collapse|burden|flood\w*)\b",re.I)
QUOTES=set('«»“”„‘’‚"\'`')
MARKPHR=re.compile(r"(so-called|soi-disant|prétendu\w*|ce qu'on appelle|le terme|le concept|dit\w* )",re.I)

def gettxt(e):
    for k in ("texte","texte_complet","texte_analyse","text"):
        if isinstance(e.get(k),str) and e[k].strip(): return e[k]
    return ""
def fld(e,*ks):
    for k in ks:
        v=e.get(k)
        if isinstance(v,str) and v: return v
        if isinstance(v,list) and v: return ", ".join(map(str,v))
    return "?"

ap=argparse.ArgumentParser()
ap.add_argument("corpus"); ap.add_argument("--termes",default="immigration,écolog,laïcité,assistanat,sécurité")
ap.add_argument("--termes-fichier",default=None); ap.add_argument("--figure",default=None)
ap.add_argument("--window",type=int,default=6); ap.add_argument("--out",default="suivi")
ap.add_argument("--log",default=None); ap.add_argument("--date",default=datetime.date.today().isoformat())
a=ap.parse_args()
corpus=json.load(open(a.corpus,encoding="utf-8"))
if isinstance(corpus,dict): corpus=next(v for v in corpus.values() if isinstance(v,list))
termes=[t.strip() for t in a.termes.split(",") if t.strip()]
if a.termes_fichier: termes+=[l.strip() for l in open(a.termes_fichier,encoding="utf-8") if l.strip()]
WORD=re.compile(r"[A-Za-zÀ-ÿ'][A-Za-zÀ-ÿ'-]*")

def profil(term):
    rx=re.compile(term,re.I)
    n_occ=n_ent=n_mark=0; pos=neg=0
    collo=collections.Counter(); collo_or=collections.defaultdict(collections.Counter)
    src=collections.Counter(); lang=collections.Counter()
    for e in corpus:
        t=gettxt(e); hits=list(rx.finditer(t))
        if not hits: continue
        n_ent+=1; orient=fld(e,"orientation"); s=fld(e,"source"); lg=fld(e,"langue","lang")
        toks=[(m.group(0),m.start()) for m in WORD.finditer(t)]
        for h in hits:
            n_occ+=1; src[s]+=1; lang[lg]+=1
            pre=t[max(0,h.start()-4):h.start()]; post=t[h.end():h.end()+4]
            ctx=t[max(0,h.start()-60):h.end()+60]
            if (any(q in pre for q in QUOTES) and any(q in post for q in QUOTES)) or MARKPHR.search(ctx): n_mark+=1
            if POS.search(ctx): pos+=1
            if NEG.search(ctx): neg+=1
            if toks:
                c=min(range(len(toks)),key=lambda i:abs(toks[i][1]-h.start()))
                for w,_ in toks[max(0,c-a.window):c+a.window+1]:
                    wl=w.lower()
                    if wl not in STOP and len(wl)>2 and not rx.match(wl):
                        collo[wl]+=1; collo_or[orient][wl]+=1
    return dict(term=term,n_occ=n_occ,n_ent=n_ent,n_mark=n_mark,pos=pos,neg=neg,
               collo=collo,collo_or=collo_or,src=src,lang=lang)

rep=["TRAQUEUR DE MARQUEURS  ·  corpus: %s  ·  %d entrées  ·  date: %s"%(a.corpus,len(corpus),a.date),""]
rows=[]
allcsv=[]
for term in termes:
    p=profil(term)
    val = (p["pos"]-p["neg"])
    mk = 100*p["n_mark"]/max(1,p["n_occ"])
    rep.append("="*70)
    rep.append("MARQUEUR « %s »  —  %d occurrences dans %d entrées"%(term,p["n_occ"],p["n_ent"]))
    rep.append("  marquage (mise à distance) : %d  (%.0f%%)"%(p["n_mark"],mk))
    rep.append("  tonalité entourage : +%d / −%d  → net %+d"%(p["pos"],p["neg"],val))
    rep.append("  langues : %s"%dict(p["lang"]))
    rep.append("  top sources : %s"%", ".join("%s(%d)"%(s,n) for s,n in p["src"].most_common(6)))
    rep.append("  TOP COLLOCATIONS : %s"%", ".join("%s(%d)"%(w,n) for w,n in p["collo"].most_common(15)))
    rep.append("  — EMPREINTE PAR ORIENTATION —")
    for o,cc in sorted(p["collo_or"].items(), key=lambda kv:-sum(kv[1].values())):
        if sum(cc.values())<2: continue
        rep.append("    [%s] %s"%(o, ", ".join("%s(%d)"%(w,n) for w,n in cc.most_common(8))))
    rep.append("")
    rows.append([a.date,term,p["n_occ"],p["n_ent"],"%.0f"%mk,val,
                 ";".join("%s"%w for w,_ in p["collo"].most_common(3))])
    for w,n in p["collo"].most_common(40): allcsv.append([term,w,n])

if a.figure:
    rx=re.compile(a.figure,re.I)
    rep.append("#"*70); rep.append("SUIVI FIGURE « %s »"%a.figure)
    co_marq=collections.Counter(); figcollo=collections.Counter(); freq=0; n=0
    FREQ=re.compile(r"\b(infr[ée]quentable|fr[ée]quentable|cordon sanitaire|respectab\w*)\b",re.I)
    for e in corpus:
        t=gettxt(e)
        if not rx.search(t): continue
        n+=1
        for term in termes:
            if re.search(term,t,re.I): co_marq[term]+=1
        if FREQ.search(t): freq+=1
        toks=[m.group(0).lower() for m in WORD.finditer(t)]
        for m in rx.finditer(t):
            pass
        for w in toks:
            if w not in STOP and len(w)>3: figcollo[w]+=1
    rep.append("  entrées mentionnant : %d"%n)
    rep.append("  marqueurs co-occurrents : %s"%", ".join("%s(%d)"%(k,v) for k,v in co_marq.most_common()))
    rep.append("  mentions « (in)fréquentable / cordon sanitaire / respectable » : %d"%freq)
    rep.append("  collocations autour du nom : %s"%", ".join("%s(%d)"%(w,v) for w,v in figcollo.most_common(15)))
    rep.append("")

open(a.out+"_rapport.txt","w",encoding="utf-8").write("\n".join(rep))
with open(a.out+"_collocations.csv","w",newline="",encoding="utf-8") as f:
    w=csv.writer(f); w.writerow(["marqueur","collocat","freq"]); w.writerows(allcsv)
if a.log:
    new = not os.path.exists(a.log)
    with open(a.log,"a",newline="",encoding="utf-8") as f:
        w=csv.writer(f)
        if new: w.writerow(["date","marqueur","n_occ","n_entrees","marquage_pct","tonalite_net","top3_collocs"])
        w.writerows(rows)
    print("→ log mis à jour :", a.log, "(%d lignes ajoutées)"%len(rows))
print("\n".join(rep[:22])); print("...")
print("→ %s_rapport.txt  +  %s_collocations.csv"%(a.out,a.out))
