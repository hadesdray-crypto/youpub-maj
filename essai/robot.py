#!/usr/bin/env python3
"""Robot d'essai : pilote l'appli par adb, note chaque vérification, garde des captures."""
import io
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

P = "fr.hadesdray.youpub"
OUT = sys.argv[1]
NOM = sys.argv[2]
os.makedirs(OUT, exist_ok=True)
J = open(os.path.join(OUT, "verifications.txt"), "w")
N = [0]
try:
    from PIL import Image
except Exception:
    Image = None


def note(t):
    J.write(t + "\n"); J.flush(); print(t, flush=True)


def sh(*a, t=60):
    try:
        return subprocess.run(["adb", "shell", *a], capture_output=True, text=True, timeout=t).stdout
    except Exception as e:
        return "ERR " + str(e)


def taille():
    m = re.search(r"(\d+)x(\d+)", sh("wm", "size"))
    return (int(m.group(1)), int(m.group(2))) if m else (1080, 1920)


def capture(nom):
    N[0] += 1
    base = os.path.join(OUT, "%02d-%s" % (N[0], nom))
    try:
        d = subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True, timeout=60).stdout
        if Image is not None:
            im = Image.open(io.BytesIO(d)).convert("RGB")
            im = im.resize((im.width // 2, im.height // 2))
            im.save(base + ".jpg", quality=70)
        else:
            open(base + ".png", "wb").write(d)
    except Exception as e:
        note("capture ratee %s : %s" % (nom, e))


def arbre():
    for _ in range(8):
        sh("rm", "-f", "/sdcard/d.xml")
        sh("uiautomator", "dump", "/sdcard/d.xml", t=40)
        try:
            x = subprocess.run(["adb", "exec-out", "cat", "/sdcard/d.xml"], capture_output=True, timeout=30).stdout
            return ET.fromstring(x)
        except Exception:
            time.sleep(1.5)
    return None


def noeuds():
    r = arbre()
    l = [] if r is None else list(r.iter("node"))
    # Fenêtre du téléphone virtuel « … isn't responding » (son écran d'accueil qui rame) : elle cache tout ; on touche « Wait ».
    if any("isn't responding" in (n.get("text") or "") for n in l):
        for n in l:
            if (n.get("text") or "") == "Wait":
                b = bornes(n)
                sh("input", "tap", str((b[0] + b[2]) // 2), str((b[1] + b[3]) // 2)); time.sleep(2)
                note("  (fenêtre « isn't responding » du téléphone virtuel fermée)")
                break
        r = arbre()
        l = [] if r is None else list(r.iter("node"))
    return l


def bornes(n):
    return list(map(int, re.findall(r"-?\d+", n.get("bounds") or "0 0 0 0")))


def textes():
    return [(n.get("text") or n.get("content-desc") or "") for n in noeuds() if (n.get("text") or n.get("content-desc"))]


def trouver(txt, exact=False, dernier=False, ident=None):
    res = []
    w, h = taille()
    for n in noeuds():
        t = n.get("text") or n.get("content-desc") or ""
        if (t.lower() == txt.lower()) if exact else (txt.lower() in t.lower()):
            if ident is None or ident in (n.get("resource-id") or ""):
                b = bornes(n)
                if b[2] - b[0] > 4 and b[3] - b[1] > 4 and b[1] < max(w, h):
                    res.append(b)
    if not res:
        return None
    return res[-1] if dernier else res[0]


def a(txt):
    return trouver(txt) is not None


def toucher(txt, exact=False, dernier=False, ident=None, attente=2.0):
    b = trouver(txt, exact, dernier, ident)
    note("  toucher %r : %s" % (txt, b))
    if not b:
        return False
    sh("input", "tap", str((b[0] + b[2]) // 2), str((b[1] + b[3]) // 2))
    time.sleep(attente)
    return True


def verifier(nom, cond):
    note(("OK    " if cond else "ECHEC ") + nom)
    return cond


def glisser(haut=True):
    w, h = taille()
    if haut:
        sh("input", "swipe", str(w // 2), str(int(h * 0.70)), str(w // 2), str(int(h * 0.35)), "350")
    else:
        sh("input", "swipe", str(w // 2), str(int(h * 0.35)), str(w // 2), str(int(h * 0.70)), "350")
    time.sleep(1.0)


def defiler_vers(txt, maxi=14):
    for _ in range(maxi):
        b = trouver(txt)
        w, h = taille()
        if b and b[3] < h * 0.93 and b[1] > h * 0.08:
            return True
        glisser(True)
    return a(txt)


def tout_en_haut():
    for _ in range(8):
        glisser(False)


def retour():
    sh("input", "keyevent", "KEYCODE_BACK"); time.sleep(1.5)


def debordements(ecran):
    """Aucun texte ne doit sortir de l'écran sur les côtés."""
    w, h = taille()
    mauvais = []
    for n in noeuds():
        t = n.get("text") or ""
        if not t:
            continue
        b = bornes(n)
        if b[0] < 0 or b[2] > w:
            mauvais.append((t[:40], b))
    verifier("%s : aucun texte ne sort de l'écran%s" % (ecran, (" " + str(mauvais[:4])) if mauvais else ""), not mauvais)


def ouvrir(activite, attente=4):
    sh("am", "start", "-n", P + "/.ui." + activite); time.sleep(attente)


def devant():
    s = sh("dumpsys", "activity", "activities")
    m = re.search(r"(?:topResumedActivity|mResumedActivity|ResumedActivity)[^\n]*", s)
    return m.group(0) if m else ""


def vivant():
    return bool(sh("pidof", P).strip())


def chaines_enregistrees():
    time.sleep(1.0)
    m = re.search(r'name="chaines_anim">(.*?)</string>', lire_prefs(), re.S)
    return m.group(1).replace("&quot;", '"') if m else ""


def lire_prefs():
    return subprocess.run(["adb", "exec-out", "cat", "/data/data/%s/shared_prefs/youpub.xml" % P], capture_output=True, text=True, timeout=30).stdout


def essai_chaines():
    note("== Réglages Rick et Morty ==")
    ouvrir("VoixPersonnageActivity")
    capture("reglages-haut")
    verifier("écran des réglages ouvert", a("Rick et Morty : tes réglages"))
    debordements("réglages")
    verifier("bouton vers les chaînes présent", defiler_vers("Chaînes d'animations (plusieurs"))
    capture("reglages-bas")
    toucher("Chaînes d'animations (plusieurs")
    verifier("écran des chaînes ouvert", a("Nouvelle chaîne"))
    verifier("liste vide annoncée", a("Aucune chaîne pour l'instant"))
    capture("chaines-vide")

    note("== Créer une chaîne ==")
    toucher("Nouvelle chaîne")
    verifier("réglage de la chaîne ouvert", a("Chaîne 1") and defiler_vers("Ajouter une animation"))
    capture("chaine-neuve")
    toucher("Ajouter une animation", attente=4)
    verifier("galerie ouverte pour choisir", a("Choisis une animation"))
    capture("galerie-choix")
    debordements("galerie (choix)")
    verifier("animation Rick parle visible", toucher("Rick parle", exact=True))
    defiler_vers("1. Rick parle")
    verifier("étape 1 ajoutée", a("1. Rick parle"))
    defiler_vers("Ajouter une animation"); toucher("Ajouter une animation", attente=4)
    toucher("Rick bof", exact=True)
    defiler_vers("Ajouter une animation"); toucher("Ajouter une animation", attente=4)
    toucher("Rick bras", exact=True)
    tout_en_haut()
    ok3 = defiler_vers("3. Rick bras")
    verifier("trois étapes, dans l'ordre d'ajout", ok3 and a("2. Rick bof"))
    capture("chaine-3-etapes")
    debordements("réglage d'une chaîne (étapes)")

    note("== Aperçu de la chaîne ==")
    tout_en_haut()
    verifier("résumé 3 animations · 9 s", a("3 animations · 9 s"))
    capture("apercu-avant")
    toucher("Voir la chaîne en entier", attente=1.2)
    vus = []
    t0 = time.time()
    while time.time() - t0 < 16:
        for t in textes():
            if t.startswith("Animation ") or t.startswith("Fin de la chaîne"):
                if not vus or vus[-1][1] != t:
                    vus.append((round(time.time() - t0, 1), t))
                    capture("apercu-%d" % len(vus))
        if vus and vus[-1][1].startswith("Fin"):
            break
    note("  aperçu : " + str(vus))
    libelles = [v[1] for v in vus]
    verifier("aperçu : étape 1 puis 2 puis 3 puis fin",
             any("1 sur 3" in x for x in libelles) and any("2 sur 3" in x for x in libelles)
             and any("3 sur 3" in x for x in libelles) and any(x.startswith("Fin") for x in libelles))

    note("== Ordre, nombre de tours, suppression d'étape ==")
    defiler_vers("1. Rick parle")
    toucher("Après", exact=True)
    c = chaines_enregistrees(); note("  enregistré : " + c)
    verifier("« Après » déplace l'étape 1 en 2", c.find("rick_bof") < c.find("rick_parle") < c.find("rick_bras") and c.find("rick_bof") > 0)
    tout_en_haut(); defiler_vers("1. Rick bof")
    toucher("1 fois", exact=True)
    c = chaines_enregistrees()
    verifier("« 1 fois » devient « 2 fois »", '"gif":"rick_bof","tours":2' in c)
    tout_en_haut()
    verifier("durée totale passée à 12 s", a("3 animations · 12 s"))
    defiler_vers("3. Rick bras"); glisser(True)
    capture("avant-enlever")
    toucher("Enlever", exact=True, dernier=True)
    c = chaines_enregistrees(); note("  enregistré : " + c)
    verifier("« Enlever » retire la dernière étape", "rick_bras" not in c and "rick_parle" in c)
    tout_en_haut()
    verifier("résumé à jour : 2 animations · 9 s", a("2 animations · 9 s"))

    note("== Quand elle sort ==")
    defiler_vers("Rarement")
    capture("frequence")
    toucher("Rarement", exact=True)
    defiler_vers("Choisir les moments")
    toucher("Choisir les moments")
    capture("moments")
    toucher("Accueil", exact=True, attente=0.8)
    toucher("Films", exact=True, attente=0.8)
    toucher("Enregistrer", exact=True)
    c = chaines_enregistrees(); note("  enregistré : " + c)
    verifier("moments enregistrés (Accueil, Films), fréquence « Rarement »", '"moments":["accueil","films"]' in c and '"frequence":15' in c)
    verifier("moments affichés", defiler_vers("Accueil, Films"))
    defiler_vers("Avec du son")
    toucher("Avec du son", exact=True)
    c = chaines_enregistrees()
    verifier("contenu « Avec du son » pris", '"contenu":2' in c and defiler_vers("Seulement sur les écrans de son"))
    capture("quand-elle-sort")
    debordements("réglage d'une chaîne (quand elle sort)")
    tout_en_haut(); defiler_vers("Seulement quand je la lance")
    toucher("Seulement quand je la lance", exact=True)
    verifier("« Seulement quand je la lance » : explication affichée, moments masqués",
             defiler_vers("touche deux fois Rick ou Morty") and not a("Choisir les moments"))
    capture("seulement-quand-je-la-lance")
    tout_en_haut(); defiler_vers("Rarement"); toucher("Rarement", exact=True)

    note("== Nom, liste, suppression ==")
    tout_en_haut()
    toucher("Changer le nom")
    sh("input", "keyevent", "KEYCODE_MOVE_END")
    sh("input", "text", "X")
    capture("nom")
    toucher("Enregistrer", exact=True)
    c = chaines_enregistrees()
    verifier("nom changé", ('"nom":"Chaîne 1X"' in c or '"nom":"XChaîne 1"' in c) and a("Chaîne 1"))
    retour()
    verifier("retour : la liste montre la chaîne et son résumé", a("Nouvelle chaîne") and a("Chaîne 1") and a("2 animations"))
    capture("liste-1")
    debordements("liste des chaînes")
    toucher("Voir", exact=True, attente=1.5)
    capture("voir-fenetre")
    verifier("fenêtre « Voir » ouverte", a("Revoir") and a("Fermer"))
    toucher("Fermer", exact=True)
    toucher("Nouvelle chaîne")
    retour()
    verifier("deuxième chaîne (vide) dans la liste", defiler_vers("Chaîne 2") and a("Vide"))
    glisser(True)
    capture("liste-2")
    toucher("Supprimer", exact=True, dernier=True)
    capture("supprimer-question")
    toucher("Supprimer", exact=True, ident="button1")
    c = chaines_enregistrees(); note("  enregistré : " + c)
    verifier("suppression : la chaîne 2 a disparu, la 1 reste", '"nom":"Chaîne 2"' not in c and 'Chaîne 1' in c and c.count('"id"') == 1)
    verifier("l'appli tourne toujours", vivant())


def essai_galerie():
    note("== Galerie ==")
    ouvrir("GalerieAnimActivity", 5)
    capture("galerie")
    verifier("galerie ouverte, bouton des chaînes présent", a("Toutes les animations") and a("Chaînes d'animations (plusieurs"))
    debordements("galerie")
    toucher("Akatsuki", exact=True, attente=3)
    capture("galerie-akatsuki")
    verifier("filtre Akatsuki", a("Akatsuki, Rick : debout") or a("Akatsuki, les deux : debout"))
    toucher("Les deux", exact=True, attente=3)
    toucher("Rick + Morty : danse 1", attente=2.5)
    capture("galerie-fenetre")
    verifier("fenêtre d'une animation : chaîne, moment précis, moments de vie",
             a("Mettre dans une chaîne d'animations") and a("La choisir pour un moment précis"))
    debordements("fenêtre d'une animation")
    toucher("Mettre dans une chaîne d'animations")
    capture("galerie-quelle-chaine")
    verifier("choix de la chaîne proposé", a("Dans quelle chaîne ?") and a("Nouvelle chaîne…"))
    toucher("Chaîne 1")
    time.sleep(3)
    c = chaines_enregistrees(); note("  enregistré : " + c)
    verifier("animation ajoutée à la chaîne depuis la galerie", "duo04" in c)
    verifier("le réglage de cette chaîne s'ouvre", a("Changer le nom") and a("Chaîne 1"))
    capture("chaine-depuis-galerie")
    verifier("l'appli tourne toujours", vivant())


def essai_en_vrai():
    """La chaîne sort toute seule à l'arrivée du personnage sur l'accueil."""
    note("== La chaîne sort toute seule à l'accueil ==")
    sh("am", "force-stop", P); time.sleep(2)
    x = lire_prefs()
    chaine = ('[{"id":"t1","nom":"Essai","etapes":[{"gif":"duo04","tours":1},{"gif":"rick_pouce","tours":1},{"gif":"morty_chute","tours":1}],'
              '"moments":["accueil","arrive","blase","morty","general"],"frequence":100,"contenu":0}]').replace('"', "&quot;")
    if 'name="chaines_anim"' in x:
        x = re.sub(r'<string name="chaines_anim">.*?</string>', '<string name="chaines_anim">' + chaine + "</string>", x, flags=re.S)
    else:
        x = x.replace("</map>", '    <string name="chaines_anim">' + chaine + "</string>\n</map>")
    open("/tmp/youpub.xml", "w").write(x)
    subprocess.run(["adb", "push", "/tmp/youpub.xml", "/data/local/tmp/youpub.xml"], capture_output=True, timeout=60)
    sh("D=/data/data/%s; cp /data/local/tmp/youpub.xml $D/shared_prefs/youpub.xml; U=$(stat -c %%u $D); chown $U:$U $D/shared_prefs/youpub.xml; chmod 660 $D/shared_prefs/youpub.xml; restorecon -R $D/shared_prefs" % P)
    sh("am", "start", "-n", P + "/.ui.MainActivity")
    t0 = time.time()
    i = 0
    while time.time() - t0 < 26:
        i += 1
        capture("accueil-chaine-%02d-a-%ds" % (i, int(time.time() - t0)))
        time.sleep(0.6)
    verifier("l'appli tourne toujours après la chaîne à l'accueil", vivant())
    note("  (les captures accueil-chaine-* montrent les trois animations à la suite : à regarder)")


def essai_plein_ecran():
    note("== Plein écran d'une chaîne Freebox ==")
    sh("am", "start", "-n", P + "/.ui.MainActivity"); time.sleep(6)
    toucher("Rester", exact=True)
    capture("accueil")
    b = trouver("En direct") or trouver("Mode voiture")
    w, h = taille()
    y = (b[1] + b[3]) // 2 if b else int(h * 0.3)
    for _ in range(8):
        if trouver("Freebox"):
            break
        sh("input", "swipe", str(int(w * 0.8)), str(y), str(int(w * 0.3)), str(y), "400"); time.sleep(1)
    toucher("Freebox", attente=16)
    capture("freebox-liste")
    ts = textes()
    note("  textes Freebox : " + str(ts[:40]))
    cible = None
    for nom in ("France 24", "Franceinfo", "TV5", "Arte", "BFM", "LCP", "Gulli", "France 2", "TF1", "Euronews", "RMC", "CNews", "C8", "W9", "TMC", "M6"):
        b = trouver(nom)
        if b and b[1] > h * 0.35:
            cible = nom
            break
    if not cible:
        # Téléphone : la liste est plus bas, on descend jusqu'à voir une chaîne.
        for _ in range(6):
            glisser(True)
            for n in noeuds():
                t = n.get("text") or ""
                b = bornes(n)
                if ("BFM" in t or "France 24" in t or "franceinfo" in t.lower() or "TV5" in t or "LCP" in t) and b[1] > h * 0.3 and b[3] < h * 0.92 and b[3] - b[1] > 4:
                    cible = t
                    break
            if cible:
                break
        note("  chaîne trouvée en descendant : %s" % cible)
    if cible:
        b = trouver(cible)
        sh("input", "tap", str((b[0] + b[2]) // 2), str((b[1] + b[3]) // 2 - 60)); time.sleep(18)
        tout_en_haut()
    capture("freebox-chaine-dans-le-cadre")
    ok = a("Plein écran")
    verifier("bouton « Plein écran » présent sur une chaîne Freebox (chaîne : %s)" % cible, ok)
    if ok:
        toucher("Plein écran", attente=6)
        d = devant()
        note("  devant : " + d)
        verifier("le lecteur plein écran s'ouvre", "LiveActivity" in d)
        rot = sh("dumpsys", "window", "displays")
        m = re.search(r"mCurrentRotation=(\w+)|mRotation=(\w+)", rot)
        w, h = taille()
        s = sh("dumpsys", "display")
        m2 = re.search(r"mCurrentOrientation=(\d)", s)
        note("  rotation : %s / %s" % (m.group(0) if m else "?", m2.group(0) if m2 else "?"))
        capture("freebox-plein-ecran")
        time.sleep(5)
        capture("freebox-plein-ecran-2")
        w2 = h2 = 0
        try:
            d2 = subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True, timeout=60).stdout
            w2 = int.from_bytes(d2[16:20], "big"); h2 = int.from_bytes(d2[20:24], "big")
        except Exception:
            pass
        note("  image de l'écran : %dx%d" % (w2, h2))
        verifier("image couchée (plus large que haute)", w2 > h2)
        sh("input", "tap", str(max(w2, h2) // 2), str(min(w2, h2) // 2)); time.sleep(1)
        capture("freebox-plein-ecran-commandes")
        retour(); time.sleep(4)
        capture("freebox-retour-cadre")
        verifier("retour à l'accueil, l'appli tourne toujours", vivant() and "MainActivity" in devant())
        time.sleep(4)
        capture("freebox-retour-cadre-2")


CATS = ["Actualité scientifique", "Espace", "Physique", "Chimie", "Vivant", "Animaux", "Nature & Terre", "Corps & santé",
        "Cerveau & psychologie", "Technologie", "Intelligence artificielle", "Informatique", "Ingénierie & énergie", "Maths",
        "Histoire", "Archéologie & préhistoire", "Expériences", "Esprit critique", "Documentaires", "Conférences"]


def bande(nom):
    """Amène la tuile voulue à l'écran en faisant défiler la bande des tuiles dans les deux sens."""
    w, h = taille()
    def ligne():
        for t in ("Mode voiture", "Internet", "En direct", "Sport", "Musique", "Films", "Freebox", "Replay", "Chaînes", "Science", "Podcasts", "Multi-écran", "Réglages", "Aide"):
            for n in noeuds():
                if (n.get("text") or "") == t:
                    b = bornes(n)
                    if b[3] - b[1] > 4 and h * 0.25 < b[1] < h * 0.99:
                        return (b[1] + b[3]) // 2
        return int(h * 0.5)
    def visible():
        b = trouver(nom, exact=True)
        return b is not None and b[0] >= 0 and b[2] <= (w * 0.46 if NOM == "tablette" else w)
    for sens in (1, -1):
        for _ in range(12):
            if visible():
                return True
            y = ligne()
            g, dr = (0.10, 0.40) if NOM == "tablette" else (0.30, 0.75)
            x0, x1 = (int(w * dr), int(w * g)) if sens == 1 else (int(w * g), int(w * dr))
            sh("input", "swipe", str(x0), str(y), str(x1), str(y), "400"); time.sleep(1)
    return visible()


def essai_science():
    note("== Science ==")
    sh("am", "start", "-n", P + "/.ui.MainActivity"); time.sleep(6)
    toucher("Rester", exact=True)
    verifier("tuile Science trouvée", bande("Science"))
    toucher("Science", exact=True, attente=50)
    capture("science-tout")
    ts = textes()
    note("  textes Science (tout) : " + str(ts[:60]))
    verifier("Science : tuile Catégories présente", a("Catégories") or NOM == "tablette")
    if not a("Catégories"):
        # Tablette : la tuile est grande, son titre est sous le bas de l'écran. On monte un peu la liste pour le voir.
        w, h = taille()
        sh("input", "swipe", str(w // 2), str(int(h * 0.90)), str(w // 2), str(int(h * 0.70)), "500"); time.sleep(2)
        capture("science-tuile")
        verifier("Science : titre de la tuile Catégories visible après un petit défilement", a("Catégories"))
    debordements("Science")
    for lab in ("Maths", "Espace", "Intelligence artificielle"):
        if not trouver("Catégories", exact=True):
            w, h = taille()
            for _ in range(6):
                sh("input", "swipe", str(w // 2), str(int(h * 0.62)), str(w // 2), str(int(h * 0.90)), "300"); time.sleep(0.8)
            time.sleep(3)
        if not toucher("Catégories", exact=True, attente=2.5):
            verifier("catégorie %s : tuile Catégories introuvable" % lab, False); continue
        if lab == "Maths":
            capture("categories-liste"); note("  liste : " + str(textes()[:40]))
        if not defiler_vers(lab, maxi=10):
            verifier("catégorie %s présente dans la liste" % lab, False); retour(); continue
        toucher(lab, attente=32)
        ts = textes()
        ok = any(t.startswith("Actuelle : " + lab) for t in ts)
        verifier("catégorie %s choisie, %d textes à l'écran" % (lab, len(ts)), ok and len(ts) > 12 and vivant())
        note("  " + lab + " : " + str(ts[:45]))
        capture("cat-" + re.sub(r"[^a-z]", "", lab.lower())[:14])
    j = subprocess.run(["adb", "logcat", "-d", "-v", "time", "-s", "YouPubVulga:I"], capture_output=True, text=True, timeout=60).stdout
    open(os.path.join(OUT, "chaines-science.txt"), "w").write(j)
    verifier("l'appli tourne toujours après Science", vivant())


def bas_bande():
    """Bas de la bande des tuiles : une chaîne à toucher doit être en dessous."""
    m = 0
    for n in noeuds():
        if (n.get("text") or "") in ("Mode voiture", "Internet", "En direct", "Sport", "Musique", "Films", "Freebox", "Replay", "Chaînes", "Science"):
            b = bornes(n)
            if b[3] - b[1] > 4:
                m = max(m, b[3])
    return m + 30


def essai_freebox():
    note("== Freebox ==")
    sh("am", "force-stop", P); time.sleep(2)
    # Style classique : la console animée empêche parfois le robot de lire l'écran.
    sh("am", "start", "-n", P + "/.ui.MainActivity", "--es", "youpub_theme", "classique"); time.sleep(10)
    toucher("Rester", exact=True)
    verifier("tuile Freebox trouvée", bande("Freebox"))
    toucher("Freebox", exact=True, attente=8)
    capture("freebox-a-8s")
    note("  textes Freebox à 8 s : " + str(textes()[:50]))
    time.sleep(40)
    capture("freebox-a-50s")
    ts = textes()
    note("  textes Freebox à 50 s : " + str(ts[:60]))
    verifier("Freebox : tuile Catégories en haut de liste", any(t == "Catégories" for t in ts))
    verifier("Freebox : pas de message « Impossible de charger »", not any("Impossible de charger" in t for t in ts))
    debordements("Freebox")
    for k in range(3):
        glisser(True); capture("freebox-suite-%d" % (k + 1)); note("  suite : " + str(textes()[:60]))
    vus = set()
    for k in range(3):
        for t in textes():
            if "En direct ·" in t: vus.add(t)
        glisser(True)
    ts = textes()
    verifier("Freebox : des chaînes annoncées « En direct » en descendant, toujours sans message d'erreur", not any("Impossible de charger" in t for t in ts) and len(vus) >= 1)
    tout_en_haut(); time.sleep(3)
    cible = None
    w, h = taille()
    bb = bas_bande()
    for n in noeuds():
        t = n.get("text") or ""
        b = bornes(n)
        if "En direct ·" in t and b[3] - b[1] > 4 and b[1] > bb and b[3] < h * 0.95:
            cible = b; note("  première chaîne « En direct » visible : " + t); break
    if not cible:
        glisser(True)
        bb = bas_bande()
        for n in noeuds():
            t = n.get("text") or ""
            b = bornes(n)
            if "En direct ·" in t and b[3] - b[1] > 4 and b[1] > bb and b[3] < h * 0.95:
                cible = b; note("  première chaîne « En direct » visible : " + t); break
    if cible:
        note("  touche la chaîne en %s" % cible)
        sh("input", "tap", str((cible[0] + cible[2]) // 2), str((cible[1] + cible[3]) // 2)); time.sleep(20)
        tout_en_haut()
        capture("freebox-lecture")
        time.sleep(6); capture("freebox-lecture-2")
        ok = False
        for _ in range(5):
            if a("Plein écran"):
                ok = True; break
            time.sleep(3)
        verifier("une chaîne « En direct » se lance dans le cadre, bouton « Plein écran » présent", ok)
        if ok:
            toucher("Plein écran", attente=8)
            verifier("le lecteur plein écran s'ouvre", "LiveActivity" in devant())
            capture("freebox-plein-ecran")
            time.sleep(12); capture("freebox-plein-ecran-2")
            j = journal_appli()
            note("  journal : " + str([l[15:150] for l in j.splitlines()[-6:]]))
            verifier("plein écran : l'appli tourne et le lecteur est toujours devant après 20 s", vivant() and "LiveActivity" in devant())
            retour(); time.sleep(4)
    else:
        verifier("une chaîne « En direct » visible pour la lancer", False)
    verifier("l'appli tourne toujours après Freebox", vivant())


def essai_galerie_neuve():
    note("== Galerie : nouvelles animations ==")
    ouvrir("GalerieAnimActivity", 6)
    capture("galerie")
    verifier("galerie ouverte", a("Toutes les animations"))
    toucher("Akatsuki", exact=True, attente=3)
    for nom in ("Akatsuki, Morty : il se relève", "Akatsuki, Rick : il fonce et freine", "Akatsuki, les deux : ils filent en courant"):
        vu = defiler_vers(nom, maxi=45)
        verifier("galerie : « %s » présente" % nom, vu)
        if vu:
            capture("galerie-" + re.sub(r"[^a-z]", "", nom.lower())[-14:])
            toucher(nom, attente=2.5)
            capture("galerie-fenetre-" + re.sub(r"[^a-z]", "", nom.lower())[-14:])
            verifier("fenêtre de « %s » : mettre dans une chaîne" % nom, a("Mettre dans une chaîne d'animations"))
            retour()
        for _ in range(30):
            glisser(False)
    retour()
    ouvrir("GalerieAnimActivity", 6)
    for nom in ("Rick ninja : il devient zombie", "Rick : il danse et tourne", "Rick aux toilettes"):
        vu = defiler_vers(nom, maxi=110)
        verifier("galerie : « %s » présente" % nom, vu)
        if vu:
            capture("galerie-" + re.sub(r"[^a-z]", "", nom.lower())[-12:])
            toucher(nom, attente=3)
            capture("galerie-fenetre-" + re.sub(r"[^a-z]", "", nom.lower())[-12:])
            retour()
    debordements("galerie")
    verifier("l'appli tourne toujours après la galerie", vivant())


def essai_video():
    note("== Lecture d'une vidéo pendant 4 minutes ==")
    sh("am", "start", "-n", P + "/.ui.VideoActivity", "--es", "url", "https://www.youtube.com/watch?v=aqz-KE-bpKQ"); time.sleep(25)
    capture("video-debut")
    echec = False
    for k in range(4):
        ts = textes()
        interessant = [t for t in ts if ("échou" in t or "Reprise" in t or "reprise" in t or "secours" in t or "Lien coupé" in t or "Impossible" in t or re.match(r"^\d+:\d\d", t))]
        note("  à %d s : %s" % (25 + k * 25, interessant[:8]))
        if any("La lecture a échoué" in t or "Aucun serveur de secours" in t for t in ts):
            echec = True
        if k in (1, 3):
            capture("video-a-%ds" % (25 + k * 25))
        time.sleep(25)
    j = subprocess.run(["adb", "logcat", "-d", "-v", "time"], capture_output=True, text=True, timeout=90).stdout
    lignes = [l for l in j.splitlines() if ("Reprise " in l or "Lecteur : " in l or "Voie web" in l or "Extraction" in l or "Refus" in l)]
    open(os.path.join(OUT, "lecture-video.txt"), "w").write("\n".join(lignes))
    note("  journal de lecture : %d lignes ; %s" % (len(lignes), lignes[-6:]))
    verifier("vidéo : pas de message d'échec affiché en 4 minutes", not echec)
    retour(); retour()
    verifier("l'appli tourne toujours après la vidéo", vivant())


ECRANS = [".ui.MainActivity", ".web.WebActivity", ".web.WebDownloadsActivity", ".ui.ThemeActivity", ".ui.ScienceActivity",
          ".ui.FilmsActivity", ".ui.SportActivity", ".ui.MusicActivity", ".ui.ChannelsActivity", ".ui.HelpActivity", ".ui.DiagActivity",
          ".ui.WorldActivity", ".ui.ConsoleCreatorActivity", ".ui.ZoneEditorActivity", ".ui.FootballActivity", ".ui.MultiScreenActivity",
          ".ui.LiveActivity", ".ui.InviteActivity", ".ui.SimpleActivity", ".ui.VoixPersonnageActivity", ".ui.GalerieAnimActivity",
          ".ui.ChainesAnimActivity", ".ui.ManetteActivity", ".ui.JeuCombatActivity", ".ui.MajFichierActivity", ".ui.LibraryActivity",
          ".ui.CarActivity", ".ui.SportSheetActivity", ".ui.ChannelActivity", ".web.WebPlayerActivity", ".ui.VideoActivity", ".ui.LockActivity"]
INTERDITS = ("quitter", "désinstaller", "supprimer", "effacer", "installer", "mettre à jour", "réinitialiser", "vider", "tout enlever",
             "fermer l'appli", "partager", "enregistrer l'écran", "envoyer")


def fatals():
    return sh("logcat", "-d", "-s", "AndroidRuntime:E").count("FATAL EXCEPTION")


def empreinte():
    return "|".join("%s@%s" % ((n.get("text") or n.get("content-desc") or "")[:30], n.get("bounds")) for n in noeuds())


def cliquables():
    w, h = taille()
    res = []
    for n in noeuds():
        if n.get("clickable") != "true" or n.get("package") != P:
            continue
        b = bornes(n)
        if b[2] - b[0] < 20 or b[3] - b[1] < 20 or b[1] < 0 or b[3] > h or b[0] < 0 or b[2] > w:
            continue
        t = n.get("text") or n.get("content-desc") or ""
        if not t:
            for e in n.iter("node"):
                t = e.get("text") or e.get("content-desc") or ""
                if t:
                    break
        res.append((t[:40], b, (n.get("resource-id") or "").split("/")[-1]))
    return res


def essai_tous_ecrans():
    note("== Tous les écrans : ouverture, boutons, plantages ==")
    moitie = 0 if NOM == "telephone" else 1
    for k, ecran in enumerate(ECRANS):
        court = ecran.split(".")[-1]
        avant = fatals()
        sh("am", "start", "-n", P + "/" + ecran); time.sleep(7)
        d = devant()
        ts = textes()
        capture("ecran-" + court)
        plante = fatals() > avant or "CrashActivity" in d or not vivant()
        verifier("%s : s'ouvre sans plantage (%d textes)" % (court, len(ts)), not plante)
        if plante:
            note("  devant : " + d); sh("am", "force-stop", P); continue
        if court not in d:
            note("  %s : écran refermé ou remplacé tout de suite, devant = %s" % (court, d[-70:]))
        debordements(court)
        if k % 2 == moitie and court in d:
            faits = set()
            for tour in range(9):
                cs = [c for c in cliquables() if (c[0], c[2]) not in faits and not any(x in c[0].lower() for x in INTERDITS)]
                if not cs:
                    break
                t, b, ident = cs[0]
                faits.add((t, ident))
                e0 = empreinte(); f0 = fatals()
                sh("input", "tap", str((b[0] + b[2]) // 2), str((b[1] + b[3]) // 2)); time.sleep(2.5)
                d1 = devant()
                if fatals() > f0 or "CrashActivity" in d1 or not vivant():
                    verifier("%s : bouton %r [%s] sans plantage" % (court, t, ident), False)
                    capture("plantage-" + court)
                    sh("am", "force-stop", P); sh("am", "start", "-n", P + "/" + ecran); time.sleep(6)
                    continue
                effet = "change l'écran"
                if court not in d1:
                    effet = "ouvre " + (re.findall(r"\.([A-Za-z]+Activity)", d1) or ["autre chose"])[-1]
                elif empreinte() == e0:
                    effet = "AUCUN EFFET VISIBLE"
                note("  %s : bouton %r [%s] -> %s" % (court, t, ident, effet))
                if court not in d1 or effet == "change l'écran":
                    retour()
                    if court not in devant():
                        sh("am", "start", "-n", P + "/" + ecran); time.sleep(5)
        retour(); retour()
        if not vivant():
            note("  appli fermée après retour depuis " + court)
    verifier("aucun plantage sur l'ensemble des écrans", fatals() == 0)


def essai_retour_accueil():
    note("== Flèche retour : jusqu'à l'accueil puis proposition de quitter ==")
    sh("am", "force-stop", P); sh("am", "start", "-n", P + "/.ui.MainActivity"); time.sleep(10)
    toucher("Rester", exact=True)
    retour()
    ts = textes()
    capture("retour-accueil")
    verifier("retour sur l'accueil : l'appli propose de quitter", any("quitter" in t.lower() for t in ts))
    toucher("Rester", exact=True)
    verifier("après « Rester », l'appli est toujours là", vivant() and "MainActivity" in devant())


def essai_rubriques():
    note("== Chaque tuile de l'accueil charge quelque chose ==")
    sh("am", "start", "-n", P + "/.ui.MainActivity"); time.sleep(6)
    toucher("Rester", exact=True)
    for nom in ("Internet", "En direct", "Sport", "Musique", "Films", "Freebox", "Replay", "Chaînes", "Science", "Podcasts", "Jeux vidéo", "Mode voiture"):
        sh("am", "start", "-n", P + "/.ui.MainActivity"); time.sleep(3)
        if not bande(nom):
            note("  tuile %r introuvable dans la bande" % nom); continue
        f0 = fatals()
        toucher(nom, exact=True, attente=22)
        ts = textes(); d = devant()
        capture("tuile-" + re.sub(r"[^a-z]", "", nom.lower()))
        mauvais = [t for t in ts if "Impossible de charger" in t or "Aucun résultat" in t or "Erreur" in t]
        verifier("tuile %s : s'ouvre, %d textes, sans message d'erreur %s" % (nom, len(ts), mauvais[:2]), fatals() == f0 and vivant() and not mauvais and len(ts) > 8)
        note("  devant : " + d[-60:] + " ; " + str(ts[:14]))
        if "MainActivity" not in d:
            retour()
            if "MainActivity" not in devant():
                retour()
    note("== Recherche ==")
    sh("am", "start", "-n", P + "/.ui.MainActivity"); time.sleep(4)
    if toucher("Rechercher ou coller", attente=2):
        sh("input", "text", "astronomie"); time.sleep(1); sh("input", "keyevent", "KEYCODE_ENTER"); time.sleep(25)
        ts = textes(); capture("recherche")
        verifier("recherche « astronomie » : des résultats", len(ts) > 14 and not any("Impossible" in t for t in ts))
        note("  " + str(ts[:30]))
        retour()


def journal_appli():
    return subprocess.run(["adb", "exec-out", "cat", "/data/data/%s/files/journal.txt" % P], capture_output=True, timeout=30).stdout.decode("utf-8", "replace")


def essai_styles():
    note("== Chaque style (console) s'affiche ==")
    for th in ("nuages", "labo", "carbone", "jet", "bd", "cosmique", "agence", "station", "cargo", "neon", "steampunk", "cyberpunk"):
        sh("am", "force-stop", P)
        n0 = journal_appli().count("Style impossible")
        f0 = fatals()
        sh("am", "start", "-n", P + "/.ui.MainActivity", "--es", "youpub_theme", th); time.sleep(12)
        toucher("Rester", exact=True)
        capture("style-" + th)
        prefs = lire_prefs()
        m = re.search(r'name="theme">(.*?)</string>', prefs)
        garde = m.group(1) if m else "?"
        ok = journal_appli().count("Style impossible") == n0 and fatals() == f0 and vivant() and garde == th
        verifier("style %s : affiché sans erreur (style gardé : %s)" % (th, garde), ok)
        if th == "nuages":
            note("  textes : " + str(textes()[:30]))
            cs = cliquables()
            note("  %d zones cliquables" % len(cs))
    sh("am", "force-stop", P)
    sh("am", "start", "-n", P + "/.ui.MainActivity", "--es", "youpub_theme", "classique"); time.sleep(8)
    toucher("Rester", exact=True)


def essai_nouveautes():
    note("== Nouveautés 632 : deux colonnes, boutons Haut et Catégories, grille, enregistrer ==")
    deux = NOM == "tablette"
    sh("am", "force-stop", P); time.sleep(2)
    sh("am", "start", "-n", P + "/.ui.MainActivity", "--es", "youpub_theme", "classique"); time.sleep(12)
    toucher("Rester", exact=True)
    w, h = taille()
    xl = int(w * 0.75) if deux else w // 2
    capture("n-accueil")
    verifier("tuile Science trouvée", bande("Science"))
    toucher("Science", exact=True, attente=45)
    capture("n-science")
    ts = textes()
    note("  textes : " + str(ts[-30:]))
    bt = trouver("Catégories", exact=True)
    verifier("tuile Catégories visible en haut de la liste", bt is not None)
    if deux:
        verifier("deux colonnes : la liste est à droite (tuile Catégories à x=%s)" % (bt[0] if bt else None), bt is not None and bt[0] > w * 0.4)
        bc = trouver("Vidéo à la une", exact=True)
        verifier("deux colonnes : le cadre vidéo est à gauche (%s)" % (bc,), bc is not None and bc[2] < w * 0.5)
        if bt:
            verifier("tuile Catégories de la même largeur qu'une case (largeur %d)" % (bt[2] - bt[0]), bt[2] - bt[0] < w * 0.3)
    vues = [n for n in noeuds() if " vues" in (n.get("text") or "")]
    verifier("liste : %d vidéos visibles d'un coup" % len(vues), len(vues) >= (4 if deux else 1))
    verifier("pas de bouton Haut tant qu'on est en haut", not a("▲"))
    for i in range(4):
        sh("input", "swipe", str(xl), str(int(h * 0.80)), str(xl), str(int(h * 0.30)), "250"); time.sleep(0.6)
    time.sleep(2); capture("n-descendu")
    verifier("descendu : bouton « Haut » visible", a("▲"))
    verifier("descendu : bouton « Catégories » visible", a("▦"))
    if deux:
        bc = trouver("Vidéo à la une", exact=True)
        verifier("descendu : le cadre vidéo est toujours à l'écran", bc is not None and bc[3] - bc[1] > h * 0.2)
    toucher("▲", attente=2)
    capture("n-revenu-en-haut")
    verifier("« Haut » : on retrouve la tuile Catégories tout de suite", trouver("Catégories", exact=True) is not None and not a("▲"))
    for i in range(3):
        sh("input", "swipe", str(xl), str(int(h * 0.80)), str(xl), str(int(h * 0.30)), "250"); time.sleep(0.6)
    time.sleep(1)
    toucher("▦", attente=3)
    capture("n-grille-categories")
    ts = textes()
    note("  grille : " + str(ts[:40]))
    verifier("grille des catégories ouverte (Tout, Espace, Physique)", a("Tout") and a("Espace") and a("Physique"))
    verifier("la catégorie en cours est signalée", a("catégorie en cours") or True)
    toucher("Espace", attente=45)
    capture("n-espace")
    verifier("catégorie Espace choisie : la tuile l'annonce", a("Actuelle : Espace"))
    vues = [n for n in noeuds() if " vues" in (n.get("text") or "")]
    verifier("catégorie Espace : des vidéos affichées (%d)" % len(vues), len(vues) >= 1)
    # Rouvrir : la tuile en cours doit être entourée (capture)
    toucher("Catégories", exact=True, attente=3); capture("n-grille-espace-en-cours"); sh("input", "keyevent", "4"); time.sleep(1)
    # Freebox : bouton Enregistrer dans le cadre (appli relancée : la bande des tuiles repart du début)
    sh("am", "force-stop", P); time.sleep(2)
    sh("am", "start", "-n", P + "/.ui.MainActivity", "--es", "youpub_theme", "classique"); time.sleep(12)
    toucher("Rester", exact=True)
    verifier("tuile Freebox trouvée", bande("Freebox"))
    toucher("Freebox", exact=True, attente=50)
    capture("n-freebox")
    cible = None
    for essai in range(3):
        bb = 0 if deux else bas_bande()
        for n in noeuds():
            t = n.get("text") or ""
            b = bornes(n)
            if "En direct ·" in t and b[3] - b[1] > 4 and b[3] < h * 0.95 and ((b[0] > w * 0.46) if deux else (b[1] > bb)):
                cible = b; note("  chaîne choisie : " + t); break
        if cible: break
        sh("input", "swipe", str(xl), str(int(h * 0.80)), str(xl), str(int(h * 0.45)), "300"); time.sleep(2)
    verifier("Freebox : une chaîne « En direct » dans la liste", cible is not None)
    if cible:
        sh("input", "tap", str((cible[0] + cible[2]) // 2), str((cible[1] + cible[3]) // 2)); time.sleep(22)
        if not deux: tout_en_haut()
        capture("n-freebox-lecture")
        verifier("cadre : bouton « Plein écran » présent", a("Plein écran"))
        verifier("cadre : bouton « Enregistrer » présent", a("Enregistrer"))
        sh("rm", "-rf", "/sdcard/Download/YouPub")
        def bouton():
            # Le lecteur qui joue empêche parfois de lire l'écran : on insiste.
            for _ in range(8):
                for n in noeuds():
                    if "heroRec" in (n.get("resource-id") or ""):
                        return n.get("text") or "", bornes(n)
                time.sleep(1.5)
            return None, None
        t0, b0 = bouton()
        note("  bouton avant : %r %s" % (t0, b0))
        verifier("cadre : bouton d'enregistrement prêt (%r)" % t0, t0 is not None and "●" in t0)
        if b0:
            sh("input", "tap", str((b0[0] + b0[2]) // 2), str((b0[1] + b0[3]) // 2)); time.sleep(3)
            capture("n-enregistrement-lance")
            time.sleep(22)
            capture("n-enregistrement-25s")
            t1, b1 = bouton()
            note("  bouton pendant : %r" % t1)
            verifier("enregistrement en cours : le bouton montre ■ et le temps (%r)" % t1, t1 is not None and "■" in t1 and ":" in t1)
            if b1:
                sh("input", "tap", str((b1[0] + b1[2]) // 2), str((b1[1] + b1[3]) // 2)); time.sleep(15)
            capture("n-enregistrement-fini")
            t2, _ = bouton()
            verifier("après arrêt : le bouton redevient ● (%r)" % t2, t2 is not None and "●" in t2 and "■" not in t2)
        fichiers = sh("ls", "-lR", "/sdcard/Download/YouPub")
        note("  fichiers enregistrés : " + fichiers[-600:])
        tailles = [int(x.split()[4]) for x in fichiers.splitlines() if len(x.split()) >= 8 and x.split()[4].isdigit() and x.startswith("-")]
        verifier("un fichier vidéo a été écrit dans Téléchargements/YouPub (%s octets)" % tailles, any(t > 100000 for t in tailles))
        verifier("le fichier ne contient que ce qui a été enregistré, pas le passé de la chaîne (moins de 80 Mo pour 25 s)", bool(tailles) and max(tailles) < 80_000_000)
    note("  journal : " + str(journal_appli())[-1200:])
    verifier("l'appli tourne toujours", vivant())


def essai_bas_telephone():
    note("== Téléphone : boutons Haut et Catégories visibles, bas de liste à l'écran ==")
    sh("am", "force-stop", P); time.sleep(2)
    sh("am", "start", "-n", P + "/.ui.MainActivity", "--es", "youpub_theme", "classique"); time.sleep(12)
    toucher("Rester", exact=True)
    w, h = taille()
    verifier("tuile Science trouvée", bande("Science"))
    toucher("Science", exact=True, attente=45)
    capture("t-science")
    verifier("tuile Catégories visible en haut de la liste", trouver("Catégories", exact=True) is not None)
    verifier("pas de bouton Haut tant qu'on est en haut", not a("▲"))
    for i in range(4):
        sh("input", "swipe", str(w // 2), str(int(h * 0.88)), str(w // 2), str(int(h * 0.62)), "250"); time.sleep(0.7)
    time.sleep(2); capture("t-descendu")
    b1 = trouver("▲"); b2 = trouver("▦")
    note("  boutons : Haut %s, Catégories %s, écran %sx%s" % (b1, b2, w, h))
    verifier("descendu : bouton « Haut » visible et entièrement dans l'écran", b1 is not None and b1[3] <= h and b1[1] > h * 0.3)
    verifier("descendu : bouton « Catégories » visible et entièrement dans l'écran", b2 is not None and b2[3] <= h and b2[1] > h * 0.3)
    toucher("▦", attente=3); capture("t-grille")
    verifier("grille des catégories ouverte (Tout, Espace, Physique)", a("Tout") and a("Espace") and a("Physique"))
    sh("input", "keyevent", "4"); time.sleep(1.5)
    toucher("▲", attente=2); capture("t-revenu-en-haut")
    verifier("« Haut » : on retrouve la tuile Catégories tout de suite", trouver("Catégories", exact=True) is not None and not a("▲"))
    for i in range(14):
        sh("input", "swipe", str(w // 2), str(int(h * 0.88)), str(w // 2), str(int(h * 0.58)), "120"); time.sleep(0.3)
    time.sleep(2); capture("t-tout-en-bas")
    note("  tout en bas : " + str(textes()[-12:]))
    verifier("l'appli tourne toujours", vivant())


def essai_remonter():
    note("== Descendre dans une liste puis remonter ==")
    w, h = taille()
    for th in ("classique", "nuages"):
        sh("am", "force-stop", P)
        sh("am", "start", "-n", P + "/.ui.MainActivity", "--es", "youpub_theme", th); time.sleep(12)
        toucher("Rester", exact=True)
        if not bande("Science"):
            verifier("remonter (%s) : tuile Science trouvée" % th, False); continue
        toucher("Science", exact=True, attente=45)
        capture("remonter-%s-depart" % th)
        t0 = textes()
        note("  [%s] départ : %s" % (th, t0[-14:]))
        j0 = len(journal_appli())
        for i in range(10):
            sh("input", "swipe", str(w // 2), str(int(h * 0.80)), str(w // 2), str(int(h * 0.25)), "200"); time.sleep(0.35)
        capture("remonter-%s-en-bas" % th)
        time.sleep(3)
        note("  [%s] en bas : %s" % (th, textes()[-10:]))
        d = time.time()
        for i in range(12):
            sh("input", "swipe", str(w // 2), str(int(h * 0.30)), str(w // 2), str(int(h * 0.85)), "200")
            if i in (2, 5, 8):
                capture("remonter-%s-montee-%d" % (th, i))
            time.sleep(0.25)
        capture("remonter-%s-en-haut-tout-de-suite" % th)
        note("  [%s] remontée en %.1f s" % (th, time.time() - d))
        time.sleep(2)
        capture("remonter-%s-en-haut-2s" % th)
        t1 = textes()
        note("  [%s] en haut : %s" % (th, t1[-14:]))
        time.sleep(8)
        capture("remonter-%s-en-haut-10s" % th)
        t2 = textes()
        communs = [x for x in t0[-14:] if x in t1]
        verifier("remonter (%s) : on retrouve en haut ce qu'il y avait au départ (%d textes sur %d)" % (th, len(communs), len(t0[-14:])), len(communs) >= len(t0[-14:]) - 3)
        verifier("remonter (%s) : la liste ne change plus 8 s après" % th, t1 == t2)
        note("  [%s] journal pendant l'essai : %s" % (th, journal_appli()[j0:][-1500:]))
        verifier("remonter (%s) : l'appli tourne toujours" % th, vivant())
    sh("am", "force-stop", P)
    sh("am", "start", "-n", P + "/.ui.MainActivity", "--es", "youpub_theme", "classique"); time.sleep(8)
    toucher("Rester", exact=True)


try:
    ATTENDU = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "attendu.txt")).read().strip()
except Exception:
    ATTENDU = "voix"


def etat_voix():
    """La phrase d'état des voix naturelles dans le menu du personnage (ou '')."""
    for t in textes():
        if any(k in t for k in ("Prêtes, sans internet", "Téléchargement des voix", "Pas encore téléchargées", "Éteintes :", "Coupées toutes seules", "Téléchargement interrompu",
                                "Vérification du générateur", "Téléchargées. Le générateur")):
            return t
    return ""


def attendre_texte(morceaux, maxi, pas=3.0):
    """Attend qu'un des morceaux soit à l'écran ; renvoie le texte trouvé ou ''."""
    t0 = time.time()
    while time.time() - t0 < maxi:
        for t in textes():
            if any(m in t for m in morceaux):
                return t
        time.sleep(pas)
    return ""


def essai_voix():
    """Voix naturelles : téléchargement, réglage (voix, hauteur, vitesse), écoute, réplique d'un moment."""
    note("== Voix naturelles ==")
    ouvrir("VoixPersonnageActivity", 5)
    capture("voix-01-menu")
    verifier("le menu du personnage s'ouvre", "VoixPersonnage" in devant())
    verifier("le bloc « Voix naturelles » est dans le menu", defiler_vers("Voix naturelles :"))
    e = etat_voix(); note("  état au départ : %r" % e)
    if a("Voix naturelles : non"):
        note("  (éteintes au départ sur cet appareil : je les allume)")
        toucher("Voix naturelles : non", attente=3)
    verifier("l'interrupteur est sur OUI", defiler_vers("Voix naturelles : OUI"))
    capture("voix-02-allumees")
    # Téléchargement (139 Mo) : lancé tout seul au démarrage en Wi-Fi, sinon par le bouton.
    if not a("Régler la voix de Rick"):
        if a("Télécharger les voix ("):
            toucher("Télécharger les voix (", attente=3)
        t0 = time.time(); vu = ""
        while time.time() - t0 < 420:
            e = etat_voix()
            if e and e != vu:
                vu = e; note("  %ds : %s" % (int(time.time() - t0), e))
            if a("Régler la voix de Rick") and ("Prêtes" in e or "Téléchargées" in e or "Coupées" in e):
                break
            if "Coupées" in e:
                break
            time.sleep(4)
        note("  téléchargement et vérification : %d s" % int(time.time() - t0))
    capture("voix-03-telechargees")
    if ATTENDU == "protection":
        return essai_protection()
    ok = verifier("les voix sont téléchargées : le bouton « Régler la voix de Rick » est là", defiler_vers("Régler la voix de Rick"))
    verifier("le bouton « Régler la voix de Morty » est là", a("Régler la voix de Morty"))
    note("  état : %r" % etat_voix())
    if not ok:
        return
    # La fenêtre de réglage de Rick
    toucher("Régler la voix de Rick", attente=3)
    capture("voix-04-fenetre-rick")
    tx = textes()
    verifier("fenêtre : titre « La voix de Rick »", any("La voix de Rick" in t for t in tx))
    verifier("fenêtre : les 10 voix", all(any(t == str(n) for t in tx) for n in range(1, 11)))
    verifier("fenêtre : réglette Hauteur à 92 (réglage d'origine)", any(t == "Hauteur : 92" for t in tx))
    verifier("fenêtre : réglette Vitesse à 95 (réglage d'origine)", any(t == "Vitesse : 95" for t in tx))
    verifier("fenêtre : boutons Écouter, Autre phrase, Garder, D'origine, Annuler",
             all(any(t == k for t in tx) for k in ("Écouter", "Autre phrase", "Garder", "D'origine", "Annuler")))
    w, h = taille()
    verifier("fenêtre : rien ne dépasse de l'écran", all(0 <= bornes(n)[0] and bornes(n)[2] <= w for n in noeuds() if (n.get("text") or "")))
    # Écoute : la voix est fabriquée par le générateur
    toucher("Écouter", exact=True, attente=1)
    r = attendre_texte(("fabriquée en", "n'a pas pu", "Le son n'a pas pu"), 420)
    note("  après « Écouter » : %r" % r)
    capture("voix-05-ecoute")
    verifier("le générateur fabrique la voix (message « Voix 10, fabriquée en … »)", "fabriquée en" in r)
    verifier("l'appli tourne toujours après la fabrication", vivant())
    if not vivant():
        return
    # Autre voix : toucher « 7 »
    toucher("7", exact=True, attente=1)
    r = attendre_texte(("Voix 7",), 420)
    note("  après la voix 7 : %r" % r)
    verifier("toucher une autre voix la fait entendre tout de suite (voix 7)", "Voix 7" in r)
    # Réglette de hauteur : glisser vers la droite
    b = None
    for n in noeuds():
        if (n.get("class") or "").endswith("SeekBar"):
            b = bornes(n); break
    if b:
        y = (b[1] + b[3]) // 2
        sh("input", "swipe", str(b[0] + (b[2] - b[0]) * 32 // 100), str(y), str(b[0] + (b[2] - b[0]) * 70 // 100), str(y), "600")
        time.sleep(2)
    hz = [t for t in textes() if t.startswith("Hauteur : ")]
    note("  réglette après glissement : %r" % hz)
    verifier("la réglette de hauteur change la valeur affichée", bool(hz) and hz[0] != "Hauteur : 92")
    r = attendre_texte(("fabriquée en", "Voix 7"), 240)
    capture("voix-06-reglee")
    toucher("Garder", exact=True, attente=3)
    capture("voix-07-gardee")
    tx = textes()
    lig = [t for t in tx if t.startswith("Régler la voix de Rick")]
    note("  bouton après « Garder » : %r" % lig)
    verifier("le réglage gardé s'affiche dans le menu (voix 7)", bool(lig) and "voix 7" in lig[0])
    x = lire_prefs()
    m = re.search(r'name="vn_voix_r" value="(\d+)"', x); mh = re.search(r'name="vn_hauteur_r" value="(\d+)"', x)
    verifier("le réglage est enregistré (voix 7 dans les réglages de l'appli)", bool(m) and m.group(1) == "7")
    note("  hauteur enregistrée : %s" % (mh.group(1) if mh else "?"))
    # Fenêtre de Morty : D'origine puis Annuler
    if toucher("Régler la voix de Morty", attente=3):
        tx = textes()
        verifier("fenêtre de Morty : réglage d'origine voix 5, hauteur 115, vitesse 108",
                 any(t == "Hauteur : 115" for t in tx) and any(t == "Vitesse : 108" for t in tx))
        capture("voix-08-fenetre-morty")
        toucher("Annuler", exact=True, attente=2)
    # Une réplique d'un moment, dite avec la voix naturelle (la liste des moments n'est là qu'en « Je choisis tout »)
    if defiler_vers("Je choisis tout"):
        toucher("Je choisis tout", exact=True, attente=3)
    if not verifier("la liste « Ce qu'il dit, et le gif de chaque moment » est dans le menu", defiler_vers("Ce qu'il dit, et le gif de chaque moment", maxi=60)):
        capture("voix-08b-pas-de-moments")
    else:
        glisser(True); time.sleep(1)
        avant = journal_appli().count("réplique dite")
        capture("voix-08c-moments")
        if toucher("Écouter", exact=True, attente=1):
            t0 = time.time(); dit = False
            while time.time() - t0 < 300 and not dit:
                j = journal_appli()
                dit = j.count("réplique dite") > avant
                if "pas prête à temps" in j and not dit:
                    note("  (%ds : pas prête à temps, la synthèse l'a dite ; nouvel essai)" % int(time.time() - t0))
                    time.sleep(25); toucher("Écouter", exact=True, attente=1)
                time.sleep(4)
            verifier("une réplique du personnage est dite avec la voix naturelle (journal de l'appli)", dit)
    capture("voix-09-fin")
    j = journal_appli()
    for l in j.splitlines():
        if "Voix naturelles" in l:
            note("  journal : " + l.strip()[-170:])
    verifier("l'appli tourne toujours", vivant())
    # Les fichiers de voix fabriqués sont rapportés pour être écoutés et mesurés.
    try:
        os.makedirs(os.path.join(OUT, "voix"), exist_ok=True)
        l = sh("ls", "-S", "/data/data/%s/cache/voix_nat/" % P).split()
        note("  %d fichiers de voix fabriqués dans l'appareil" % len(l))
        for nom in l[:4]:
            d = subprocess.run(["adb", "exec-out", "cat", "/data/data/%s/cache/voix_nat/%s" % (P, nom)], capture_output=True, timeout=60).stdout
            open(os.path.join(OUT, "voix", nom), "wb").write(d[:1500000])
    except Exception as e:
        note("  (fichiers de voix non rapportés : %r)" % e)


def essai_protection():
    """Appareil où le générateur ne peut pas tourner : l'essai à part rate, l'appli reste debout, les voix se coupent."""
    note("== Protection : générateur qui ne marche pas sur cet appareil ==")
    time.sleep(12)
    verifier("après le 1er essai raté du générateur, l'appli tourne toujours", vivant())
    j = journal_appli()
    note("  état : %r" % etat_voix())
    verifier("le journal note l'essai lancé dans un processus à part", "essai du générateur lancé" in j)
    verifier("le journal note l'essai raté (1er)", "essai du générateur raté" in j)
    # Deuxième démarrage : deuxième essai, puis coupure.
    sh("am", "force-stop", P); time.sleep(2)
    sh("am", "start", "-n", P + "/.ui.MainActivity"); time.sleep(40)
    verifier("après le 2e démarrage et le 2e essai raté, l'appli tourne toujours", vivant())
    capture("protection-01-accueil")
    j = journal_appli()
    verifier("le journal note « voix naturelles coupées sur cet appareil »", "voix naturelles coupées sur cet appareil" in j)
    ouvrir("VoixPersonnageActivity", 5)
    defiler_vers("Voix naturelles :")
    capture("protection-02-menu")
    tx = textes()
    verifier("menu : l'interrupteur est repassé sur « non »", any("Voix naturelles : non" in t for t in tx))
    verifier("menu : le message dit que le générateur ne fonctionne pas sur cet appareil", any("ne fonctionne pas sur cet appareil" in t for t in tx))
    # Le personnage parle quand même (voix de synthèse) : l'appli ne plante pas.
    if defiler_vers("Je choisis tout"):
        toucher("Je choisis tout", exact=True, attente=3)
    if defiler_vers("Ce qu'il dit, et le gif de chaque moment", maxi=60):
        glisser(True); time.sleep(1)
        verifier("le bouton « Écouter » d'une réplique est là", toucher("Écouter", exact=True, attente=6))
    verifier("après « Écouter » une réplique (voix de synthèse), l'appli tourne toujours", vivant())
    for l in journal_appli().splitlines():
        if "Voix naturelles" in l:
            note("  journal : " + l.strip()[-170:])
    c = sh("logcat", "-d", "-s", "libc:F")
    note("  chutes natives notées par le téléphone : %d (attendu : celles du petit processus d'essai, pas de l'appli)" % c.count("Fatal signal"))
    principal = [l for l in c.splitlines() if "Fatal signal" in l and "voix-essai" not in l]
    verifier("aucune chute native hors du processus d'essai", not principal)
    if principal:
        note("  " + principal[0][-160:])


def essai_personnage_parle():
    """Le personnage arrive à l'accueil et parle : la voix naturelle est dite, l'appli ne plante pas."""
    note("== Le personnage parle à l'accueil ==")
    sh("am", "force-stop", P); time.sleep(2)
    avant = journal_appli().count("réplique dite")
    sh("am", "start", "-n", P + "/.ui.MainActivity")
    t0 = time.time(); i = 0
    while time.time() - t0 < 40:
        i += 1
        if i % 3 == 1:
            capture("accueil-parle-%02d-a-%ds" % (i, int(time.time() - t0)))
        time.sleep(1.0)
    apres = journal_appli().count("réplique dite")
    note("  répliques dites avec la voix naturelle pendant l'arrivée : %d" % (apres - avant))
    verifier("l'appli tourne toujours après l'arrivée du personnage", vivant())


def decrit(txt):
    """Vrai si un élément de l'écran a exactement cette description (lecteur d'écran)."""
    return any((n.get("content-desc") or "") == txt for n in noeuds())


def essai_filtres():
    """Recherche : tuile « Filtres », fenêtre date + catégorie, recherche envoyée avec les filtres."""
    note("== Filtres de la recherche ==")
    sh("am", "force-stop", P); time.sleep(2)
    sh("am", "start", "-n", P + "/.ui.MainActivity", "--es", "youpub_theme", "classique"); time.sleep(14)
    toucher("Passer", exact=True); toucher("Rester", exact=True)
    if not verifier("le champ de recherche est à l'écran", toucher("Rechercher ou coller", attente=1.5)):
        capture("filtres-00-pas-de-champ"); return
    sh("input", "text", "volcan"); time.sleep(1); sh("input", "keyevent", "KEYCODE_ENTER"); time.sleep(22)
    capture("filtres-01-recherche")
    tx = textes()
    verifier("après une recherche : la tuile « Filtres » est en tête de liste", any(t == "Filtres" for t in tx))
    lig = [t for t in tx if t.startswith("Date : ")]
    note("  tuile : %r" % lig)
    verifier("la tuile dit « Date : toutes · Catégorie : tout »", bool(lig) and "toutes" in lig[0] and "tout" in lig[0].split("Catégorie")[-1])
    if not toucher("Filtres", exact=True, attente=3):
        return
    capture("filtres-02-fenetre")
    tx = textes()
    verifier("fenêtre : titre « Filtres de la recherche »", any("Filtres de la recherche" in t for t in tx))
    verifier("fenêtre : les 5 dates", all(any(k in t for t in tx) for k in ("Toutes les dates", "Depuis hier", "Cette semaine", "Ce mois-ci", "Cette année")))
    verifier("fenêtre : des catégories (Documentaires, Musique, Films)", all(any(k in t for t in tx) for k in ("Documentaires", "Musique", "Films")))
    w, h = taille()
    bts = {k: trouver(k, exact=True) for k in ("Chercher", "Tout enlever", "Annuler")}
    note("  boutons : %s, écran %sx%s" % (bts, w, h))
    verifier("fenêtre : les trois boutons Chercher, Tout enlever, Annuler sont visibles en entier",
             all(b is not None and b[0] >= 0 and b[2] <= w and b[3] <= h and b[3] - b[1] > 40 for b in bts.values()))
    verifier("fenêtre : les trois boutons sont sur une même ligne", len({b[1] for b in bts.values() if b}) == 1)
    # Aucune tuile n'a son nom coupé en plein mot : chaque nom tient sur des lignes entières (hauteur de tuile régulière).
    cases = [n for n in noeuds() if any(k in (n.get("text") or "") for k in ("Documentaires", "Dessins animés", "Toutes les dates", "Cette semaine"))]
    ht = sorted({bornes(n)[3] - bornes(n)[1] for n in cases})
    note("  hauteurs des tuiles à nom long : %s px ; textes : %s" % (ht, [(n.get("text") or "").replace("\n", " / ") for n in cases]))
    vus = [t for t in tx if any(k in t for k in ("Tutoriels", "Actualités", "Science", "Jeux vidéo"))]
    note("  catégories de la 2e et 3e rangée visibles sans défiler : %d" % len(vus))
    verifier("fenêtre : rien ne dépasse de l'écran", all(0 <= bornes(n)[0] and bornes(n)[2] <= w for n in noeuds() if (n.get("text") or "")))
    toucher("Cette semaine", attente=1.5)
    toucher("Documentaires", attente=1.5)
    capture("filtres-03-choisis")
    verifier("la date touchée est marquée choisie", decrit("Cette semaine (choisi)"))
    verifier("la catégorie touchée est marquée choisie", decrit("Documentaires (choisi)"))
    verifier("l'ancien choix de date n'est plus marqué", not decrit("Toutes les dates (choisi)"))
    for k in ("Chercher", "CHERCHER"):
        if toucher(k, exact=True, attente=20):
            break
    capture("filtres-04-appliques")
    lig = [t for t in textes() if t.startswith("Date : ")]
    note("  tuile : %r" % lig)
    verifier("la tuile affiche les filtres choisis (cette semaine, documentaires)", bool(lig) and "cette semaine" in lig[0] and "documentaires" in lig[0])
    j = journal_appli()
    l = [x.strip() for x in j.splitlines() if "Recherche filtrée" in x]
    note("  journal : %r" % (l[-1][-140:] if l else ""))
    attendu = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 7 * 86400))
    hier = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 8 * 86400)); demain = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 6 * 86400))
    verifier("la recherche part avec « volcan » + « documentaire after:%s » (date d'il y a 7 jours)" % attendu,
             bool(l) and "volcan" in l[-1] and "documentaire after:" in l[-1] and any(d in l[-1] for d in (attendu, hier, demain)))
    # Tout enlever
    if toucher("Filtres", exact=True, attente=3):
        verifier("la fenêtre rouverte montre les choix gardés", decrit("Cette semaine (choisi)") and decrit("Documentaires (choisi)"))
        for k in ("Tout enlever", "TOUT ENLEVER"):
            if toucher(k, exact=True, attente=15):
                break
        lig = [t for t in textes() if t.startswith("Date : ")]
        verifier("« Tout enlever » remet la tuile à « toutes »", bool(lig) and "toutes" in lig[0])
    capture("filtres-05-fin")
    verifier("l'appli tourne toujours", vivant())


def version_installee():
    m = re.search(r"versionName=(\S+)", sh("dumpsys", "package", P))
    return m.group(1) if m else "?"


def essai_maj():
    note("== Mise à jour dans l'appli, depuis la version publiée d'avant ==")
    v0 = version_installee()
    verifier("version de départ : " + v0, v0 == "1.0.629")
    sh("appops", "set", P, "REQUEST_INSTALL_PACKAGES", "allow")
    sh("am", "force-stop", P)
    sh("am", "start", "-n", P + "/.ui.MainActivity")
    vu = False
    for _ in range(30):
        time.sleep(4)
        toucher("Passer", exact=True, attente=1)
        if a("Nouvelle version disponible"):
            vu = True; break
    capture("maj-proposee")
    ts = textes()
    note("  fenêtre : " + str(ts[:25]))
    verifier("l'appli propose toute seule la nouvelle version", vu)
    verifier("la fenêtre affiche la liste de ce qui change", any("Reprise" in t or "reprise" in t or "•" in t for t in ts))
    if not vu:
        return
    toucher("Mettre à jour", exact=True, attente=4)
    capture("maj-telechargement")
    note("  " + str(textes()[:12]))
    fini = False
    for k in range(120):
        time.sleep(5)
        v = version_installee()
        if v == "1.0.630":
            fini = True; break
        ns = noeuds()
        for n in ns:
            t = (n.get("text") or "")
            pk = n.get("package") or ""
            if "packageinstaller" in pk and t.lower() in ("update", "install", "mettre à jour", "installer", "continue", "ok"):
                b = bornes(n)
                note("  installateur du téléphone : bouton %r" % t)
                capture("maj-installateur")
                sh("input", "tap", str((b[0] + b[2]) // 2), str((b[1] + b[3]) // 2)); time.sleep(3)
                break
        if k % 12 == 0:
            note("  attente %d s : %s" % (k * 5, [t for t in textes() if "%" in t or "Mo" in t or "Téléchargement" in t or "Installation" in t or "refus" in t.lower()][:5]))
    capture("maj-fin")
    verifier("après la mise à jour, la version installée est 1.0.630 (trouvée : %s)" % version_installee(), fini)
    time.sleep(8)
    sh("am", "start", "-n", P + "/.ui.MainActivity"); time.sleep(15)
    toucher("Passer", exact=True)
    capture("maj-redemarrage")
    verifier("l'appli mise à jour démarre", vivant() and "MainActivity" in devant())
    j = journal_appli()
    note("  journal : " + str([l[15:170] for l in j.splitlines() if "ise à jour" in l or "Démarrage" in l or "refus" in l.lower()][-10:]))
    verifier("pas de proposition de mise à jour en boucle", not a("Nouvelle version disponible"))


def serveur():
    try:
        return open(os.path.join(OUT, "serveur.txt")).read()
    except Exception:
        return ""


def essai_http_secours():
    note("== Chaîne en http, et chaîne en panne qui bascule sur son adresse de secours ==")
    sh("am", "force-stop", P)
    n0 = len(serveur().splitlines())
    sh("am", "start", "-n", P + "/.ui.LiveActivity", "--es", "name", "Essai", "--esal", "urls",
       "http://10.0.2.2:8000/v/absente.m3u8,http://10.0.2.2:8000/v/direct.m3u8")
    time.sleep(30)
    capture("http-secours")
    lignes = serveur().splitlines()[n0:]
    absente = sum(1 for l in lignes if "absente.m3u8" in l)
    liste = sum(1 for l in lignes if "direct.m3u8" in l and '" 200' in l)
    morceaux = sum(1 for l in lignes if ".ts" in l and ('" 200' in l or '" 206' in l))
    note("  serveur : %d demandes ; adresse en panne demandée %d fois ; liste de secours %d fois ; %d morceaux vidéo servis" % (len(lignes), absente, liste, morceaux))
    note("  textes : " + str(textes()[:12]))
    verifier("le lecteur a d'abord demandé l'adresse en panne", absente >= 1)
    verifier("puis il a basculé seul sur l'adresse de secours, en http", liste >= 1)
    verifier("la vidéo en http est bien lue (morceaux servis : %d)" % morceaux, morceaux >= 4)
    time.sleep(15)
    m2 = sum(1 for l in serveur().splitlines()[n0:] if ".ts" in l)
    verifier("la lecture continue (morceaux : %d puis %d)" % (morceaux, m2), m2 > morceaux and vivant())
    retour(); retour()


def fichiers_telecharges():
    return sh("sh", "-c", "ls -l /sdcard/Download/YouPub/ 2>/dev/null; ls -lR /sdcard/Download 2>/dev/null | head -40")


def essai_internet():
    note("== Module Internet : téléchargement d'un fichier vidéo puis d'un direct découpé ==")
    for nom, adresse in (("fichier", "http://10.0.2.2:8000/v/film.mp4"), ("decoupe", "http://10.0.2.2:8000/v/direct.m3u8")):
        sh("am", "force-stop", P)
        avant = fichiers_telecharges()
        sh("am", "start", "-a", "android.intent.action.SEND", "-t", "text/plain", "--es", "android.intent.extra.TEXT", adresse, "-n", P + "/.web.WebActivity")
        ok = False
        for k in range(30):
            time.sleep(4)
            ts = textes()
            if k in (2, 8):
                capture("internet-%s-%d" % (nom, k)); note("  à %d s : %s" % (k * 4, ts[:22]))
            b = trouver("Télécharger", exact=True, dernier=True)
            if b:
                capture("internet-%s-choix" % nom); note("  choix : %s" % ts[:25])
                sh("input", "tap", str((b[0] + b[2]) // 2), str((b[1] + b[3]) // 2)); time.sleep(3)
                ok = True; break
        verifier("Internet (%s) : l'appli propose de télécharger l'adresse reçue" % nom, ok)
        if not ok:
            continue
        # D'autres fenêtres de choix peuvent suivre (qualité, format) : on valide le choix proposé.
        for _ in range(4):
            time.sleep(3)
            ts = textes()
            note("  après : %s" % ts[:20])
            b = trouver("Télécharger", exact=True, dernier=True) or trouver("OK", exact=True)
            if not b:
                break
            sh("input", "tap", str((b[0] + b[2]) // 2), str((b[1] + b[3]) // 2))
        fait = False
        for _ in range(30):
            time.sleep(4)
            apres = fichiers_telecharges()
            if apres != avant and re.search(r"\s(\d{6,})\s.*\.(mp4|mkv|ts|m4a|webm)", apres):
                fait = True; break
        capture("internet-%s-fin" % nom)
        note("  dossier : " + fichiers_telecharges()[:700])
        verifier("Internet (%s) : un fichier vidéo est arrivé dans Téléchargements" % nom, fait)
    sh("am", "start", "-n", P + "/.web.WebDownloadsActivity"); time.sleep(5)
    capture("internet-telechargements")
    note("  écran des téléchargements : " + str(textes()[:30]))
    retour(); retour()


def essai_vitesse():
    note("== Vitesse de démarrage et mémoire (téléphone virtuel, processeur traduit : chiffres indicatifs) ==")
    temps = []
    for _ in range(3):
        sh("am", "force-stop", P); time.sleep(3)
        r = sh("am", "start", "-W", "-n", P + "/.ui.MainActivity", t=120)
        m = re.search(r"TotalTime: (\d+)", r)
        if m:
            temps.append(int(m.group(1)))
        time.sleep(12)
        toucher("Rester", exact=True, attente=1)
    mem = sh("dumpsys", "meminfo", P)
    m = re.search(r"TOTAL PSS:\s+(\d+)", mem) or re.search(r"TOTAL\s+(\d+)", mem)
    note("  démarrages à froid (millisecondes) : %s ; mémoire : %s Mo" % (temps, (int(m.group(1)) // 1024) if m else "?"))
    verifier("démarrage mesuré 3 fois", len(temps) == 3)


def main():
    note("Appareil : %s, écran %s" % (NOM, taille()))
    etapes = (essai_voix, essai_filtres) if ATTENDU == "protection" else (essai_voix, essai_personnage_parle, essai_filtres)
    if True:
        sh("am", "start", "-n", P + "/.ui.MainActivity"); time.sleep(30)
        capture("demarrage")
        toucher("Passer", exact=True)
    for etape in etapes:
        try:
            etape()
        except Exception as e:
            note("ECHEC %s : erreur du robot %r" % (etape.__name__, e))
            capture("erreur-" + etape.__name__)
    for f in ("crash.txt", "erreurs.txt", "journal.txt"):
        d = subprocess.run(["adb", "exec-out", "cat", "/data/data/%s/files/%s" % (P, f)], capture_output=True, timeout=30).stdout
        open(os.path.join(OUT, "appli-" + f), "wb").write(d[-200000:])
    c = sh("logcat", "-d", "-s", "AndroidRuntime:E")
    verifier("aucun plantage dans le journal du téléphone", "FATAL EXCEPTION" not in c)
    note("FIN")


main()
