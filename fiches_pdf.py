"""Fiche PDF à transmettre, une par intervention : /fiches/antonin-atger-<fiche>.pdf

Construite à chaque construction du site à partir de la fiche Markdown (contenu/interventions/*.md),
de references.yaml (témoignages), de retours.yaml (notes des participants) et de site.yaml
(rubrique « fiche_pdf » : téléphone, e-mail, texte de présentation). Une fiche modifiée a donc
toujours un PDF à jour. Mise en page : gabarits/fiche-pdf.html, imprimée par Chrome (Playwright).

Chrome est cherché dans cet ordre : celui de Playwright, Google Chrome, Microsoft Edge.
Sans navigateur, les PDF ne sont pas faits et le lien n'apparaît pas sur les pages (le site
se construit quand même).
"""
import base64
import datetime
import re
from pathlib import Path

ICI = Path(__file__).parent

# Ce qui n'a pas sa place sur papier : vidéos, photos, encadrés d'avis (repris à part), lecteurs intégrés.
RETIRER = ["figure", "video", "iframe", "script", "style", "div.video", "div.cadre-wrap", "div.retours-distanciel",
           "p.format-distance__num", "form"]
# Sections du site qui ne parlent qu'à l'écran.
SECTIONS_ECRAN = re.compile(r"version(s)? filmée|vidéo|en images", re.I)


def _nettoyer(html_txt):
    """HTML de la fiche → (présentation, sections [(titre, html)]) prêts pour le papier."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html_txt, "html.parser")
    for sel in RETIRER:
        for el in soup.select(sel):
            el.decompose()
    # liens : le texte reste, l'adresse du site est rendue lisible quand elle est utile
    for a in soup.find_all("a"):
        a.unwrap()
    for el in soup.find_all(["div", "section"]):
        el.unwrap()
    # phrase qui annonçait un bloc retiré (« Ce qu'en ont dit les étudiants… : »)
    for p_ in soup.find_all("p"):
        suivant = p_.find_next_sibling()
        if p_.get_text(strip=True).endswith(":") and (suivant is None or suivant.name not in ("ul", "ol")):
            p_.decompose()
    for h in soup.find_all("h3"):
        h.name = "h4"
    for bq in soup.select("blockquote.inquietude"):
        bq["class"] = ["inquietude"]
    intro, sections, courant = [], [], None
    for el in list(soup.children):
        if getattr(el, "name", None) is None:
            if str(el).strip():
                (courant[1] if courant else intro).append(str(el))
            continue
        if el.name == "h2":
            courant = (el.get_text(" ", strip=True).replace(" {#programme}", ""), [])
            sections.append(courant)
            continue
        if not el.get_text(strip=True):
            continue
        (courant[1] if courant else intro).append(str(el))
    sections = [(t, "".join(c)) for t, c in sections if c and not SECTIONS_ECRAN.search(t)]
    return "".join(intro), sections


def _qr_svg(url):
    import segno
    return segno.make(url, error="m").svg_inline(scale=3, border=0, dark="#14222c")


def _image_data(chemin):
    """Image du site → data: URI (Chrome n'a pas à aller la chercher)."""
    if not chemin:
        return ""
    f = ICI / chemin.lstrip("/")
    if not f.exists():
        return ""
    from PIL import Image
    import io
    im = Image.open(f).convert("RGB")
    im.thumbnail((1400, 1400))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _police(nom):
    f = ICI / "static" / "polices" / nom
    return "data:font/woff2;base64," + base64.b64encode(f.read_bytes()).decode() if f.exists() else ""


def _navigateur(p):
    import os
    essais = [{}, {"channel": "chrome"}, {"channel": "msedge"}]
    if os.environ.get("CHROME"):
        essais.insert(0, {"executable_path": os.environ["CHROME"]})
    if Path("/opt/pw-browsers/chromium").exists():
        essais.insert(0, {"executable_path": "/opt/pw-browsers/chromium"})
    derniere = None
    for opts in essais:
        try:
            return p.chromium.launch(**opts)
        except Exception as e:
            derniere = e
    raise RuntimeError(f"aucun navigateur Chrome ou Edge trouvé ({str(derniere).splitlines()[0]})")


def donnees_fiche(f, conf, refs, retours, chiffres):
    reglages = dict(conf.get("fiche_pdf") or {})
    langue = f.get("langue", "fr")
    t = TEXTES[langue]
    if langue != "fr":
        for k in ("accroche", "presentation", "references"):
            reglages[k] = reglages.get(f"{k}_{langue}") or reglages.get(k)
    intro, sections = _nettoyer(f.get("html", ""))
    temoins = [t for t in (refs.get("temoignages") or []) if t.get("intervention") == f["slug"]][:2]
    notes = [r["note"] for r in retours if r.get("intervention") == f["slug"] and isinstance(r.get("note"), (int, float))]
    avis = [r for r in retours if r.get("intervention") == f["slug"] and r.get("texte") and len(r["texte"]) > 60][:2]
    url = conf["url"].rstrip("/") + f["url"]
    formats = []
    if f.get("presentiel", True):
        formats.append(t["presentiel"])
    if f.get("distance"):
        formats.append(t["distance"] if formats else t["distance"][0].upper() + t["distance"][1:])
    lieu = f.get("ou") or t["lieu_defaut"]
    return {
        "f": f, "intro": intro, "sections": sections, "temoins": temoins, "avis": avis if not temoins else [],
        "note": (round(sum(notes) / len(notes), 1), len(notes)) if len(notes) >= 5 else None,
        "url": url, "url_court": url.replace("https://", ""), "qr": _qr_svg(url),
        "formats": t["ou"].join(formats), "lieu": lieu, "t": t, "langue": langue,
        "materiel": f.get("materiel") or t["materiel_defaut"],
        "visuel": _image_data(f.get("visuel")), "portrait": _image_data(reglages.get("portrait")),
        "reglages": reglages, "chiffres": chiffres,
        "date": datetime.date.today(),
    }


TEXTES = {
    "fr": {"fiche": "Fiche d'intervention", "pratique": "Informations pratiques", "duree": "Durée", "publics": "Publics",
           "format": "Format", "lieu": "Lieu", "materiel": "Matériel à prévoir", "financement": "Financement",
           "programmes": "S'inscrit dans", "presentiel": "En présentiel", "distance": "à distance (visio)",
           "ou": " ou ", "partout": " ; à distance partout", "materiel_defaut": "Un vidéoprojecteur et le son. Rien d'autre.",
           "lieu_defaut": "Sur place en Auvergne-Rhône-Alpes et en Île-de-France, en tournée ailleurs",
           "adage": "Réservable sur ADAGE par les établissements scolaires (part collective du pass Culture) ; sur devis pour les autres structures.",
           "devis": "Sur devis, avec un tarif adapté au nombre de séances.",
           "avis": "Ce qu'en disent ceux qui l'ont accueillie", "moyenne": "/20 de moyenne, sur {n} retours écrits de participants",
           "intervenant": "L'intervenant", "accueilli": "Plus de {l} établissements (collèges, lycées, médiathèques…) m'ont déjà accueilli.",
           "organiser": "Organiser cette intervention",
           "etape1": "Écrivez-moi en précisant votre public, le nombre de participants et la période envisagée.",
           "etape2_adage": "Nous fixons la date et le format ensemble. Pour un établissement scolaire, je crée l'offre ADAGE à son nom et le chef d'établissement la valide : l'établissement n'a rien à avancer. Pour les autres structures, je vous envoie un devis.",
           "etape2": "Nous fixons la date et le format ensemble. Je vous envoie un devis.",
           "etape3": "Plusieurs séances peuvent s'enchaîner dans la journée. Hors Auvergne-Rhône-Alpes et Île-de-France, regrouper plusieurs groupes ou structures voisines permet de partager les frais de déplacement.",
           "qr": "La fiche en ligne,<br>avec la vidéo et les avis", "maj": "Fiche mise à jour en {d}"},
    "en": {"fiche": "Session sheet", "pratique": "Practical information", "duree": "Length", "publics": "Audiences",
           "format": "Format", "lieu": "Where", "materiel": "Equipment needed", "financement": "Fees",
           "programmes": "Fits in with", "presentiel": "On site", "distance": "online (video call)",
           "ou": " or ", "partout": "", "materiel_defaut": "A projector and sound. Nothing else.",
           "lieu_defaut": "On site or online", "adage": "", "devis": "On quotation, with a rate adapted to the number of sessions.",
           "avis": "What hosts say", "moyenne": "/20 on average, from {n} written participant reviews",
           "intervenant": "About me", "accueilli": "More than {l} schools and libraries have already welcomed me.",
           "organiser": "Book this session",
           "etape1": "Write to me with your audience, the number of participants and the dates you have in mind.",
           "etape2_adage": "", "etape2": "We set the date and format together, and I send you a quotation.",
           "etape3": "Several sessions can follow one another on the same day, and grouping nearby schools or institutions shares the travel costs.",
           "qr": "This page online,<br>with video and reviews", "maj": "Updated {d}"},
}

MOIS_EN = "January February March April May June July August September October November December".split()
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()


def generer(fiches, env, conf, refs, retours, chiffres, sortie):
    """Écrit sortie/fiches/antonin-atger-<slug>.pdf pour chaque fiche ; renseigne f['fiche_pdf'].
    Renvoie le nombre de PDF faits (0 sans navigateur)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Fiches PDF : non faites (Playwright absent : pip install -r requirements.txt).")
        return 0
    gabarit = env.get_template("fiche-pdf.html")
    polices = {n: _police(f"{n}.woff2") for n in ("inter-latin-400-normal", "inter-latin-400-italic", "inter-latin-500-normal",
                                                    "inter-latin-600-normal", "space-grotesk-latin-500-normal",
                                                    "space-grotesk-latin-600-normal", "space-grotesk-latin-700-normal")}
    dossier = sortie / "fiches"
    dossier.mkdir(parents=True, exist_ok=True)
    faits = 0
    try:
        with sync_playwright() as p:
            nav = _navigateur(p)
            page = nav.new_page()
            for f in fiches:
                if f.get("hors_catalogue") or f.get("sans_fiche_pdf"):
                    continue
                d = donnees_fiche(f, conf, refs, retours, chiffres)
                mois = MOIS_EN if d["langue"] == "en" else MOIS
                d["date_fr"] = f"{mois[d['date'].month - 1]} {d['date'].year}"
                nom = f"antonin-atger-{f['slug']}.pdf"
                for niveau in range(4):   # resserre la mise en page tant que la fiche dépasse deux pages
                    page.set_content(gabarit.render(polices=polices, niveau=niveau, **d), wait_until="load")
                    pdf = page.pdf(format="A4", print_background=True, prefer_css_page_size=True, tagged=True)
                    if len(re.findall(rb"/Type\s*/Page\b", pdf)) <= 2:
                        break
                (dossier / nom).write_bytes(pdf)
                f["fiche_pdf"] = f"/fiches/{nom}"
                faits += 1
            nav.close()
    except Exception as e:
        print(f"Fiches PDF : arrêtées ({e}).")
    if faits:
        print(f"Fiches PDF : {faits} faites → /fiches/")
    return faits
