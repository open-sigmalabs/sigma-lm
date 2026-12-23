"""Carte statique legere pour les blocs de reponse de Sigma.

Remplace le moteur web (QtWebEngine) : le lieu est geocode sur Nominatim, les
tuiles Esri sont telechargees puis assemblees en une image PNG native, dessinee
dans une carte arrondie PySide6. Aucun navigateur n'est embarque.
"""

from __future__ import annotations

import json
import math
import threading
import time
import urllib.parse
import urllib.request

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen

import reseau

USER_AGENT = "SigmaBarre/2.0 (carte statique Sigma)"
TAILLE_TUILE = 256
ZOOM_LIEU = 13
ZOOM_MAX = 17
ZOOM_MIN = 1
CACHE_MAX = 120
_CACHE_TUILES: dict[tuple[int, int, int, bool], bytes] = {}
_VERROU = threading.Lock()
_GEOCACHE: dict[str, tuple[float, float] | None] = {}
_GEOCACHE_MAX = 60


class ErreurCarte(Exception):
    """Erreur lisible pour l'utilisateur (lieu introuvable, reseau...)."""


def _lire(url: str, timeout: float = 8.0) -> bytes:
    reseau.verifier(url)
    requete = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(requete, timeout=timeout) as reponse:
        return reponse.read()


def geocoder(nom: str, timeout: float = 8.0) -> tuple[float, float] | None:
    """Coordonnees (latitude, longitude) d'un lieu via OpenStreetMap Nominatim."""
    cle = nom.strip()
    if not cle:
        return None
    with _VERROU:
        if cle in _GEOCACHE:
            return _GEOCACHE[cle]
    requete_url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {
            "format": "json",
            "limit": 1,
            "accept-language": "fr",
            "q": cle,
        }
    )
    reponse = json.loads(_lire(requete_url, timeout).decode("utf-8", "replace") or "[]")
    resultat = None
    if reponse:
        try:
            resultat = (float(reponse[0]["lat"]), float(reponse[0]["lon"]))
        except (KeyError, TypeError, ValueError):
            resultat = None
    with _VERROU:
        if len(_GEOCACHE) >= _GEOCACHE_MAX:
            _GEOCACHE.clear()
        _GEOCACHE[cle] = resultat
    return resultat


def url_tuile(z: int, x: int, y: int, satellite: bool = False) -> str:
    service = "World_Imagery" if satellite else "World_Street_Map"
    return (
        f"https://server.arcgisonline.com/ArcGIS/rest/services/{service}/MapServer/tile/{z}/{y}/{x}"
    )


def tuile(z: int, x: int, y: int, satellite: bool = False, timeout: float = 8.0) -> bytes:
    cle = (int(z), int(x), int(y), bool(satellite))
    with _VERROU:
        if cle in _CACHE_TUILES:
            return _CACHE_TUILES[cle]
    octets = _lire(url_tuile(*cle), timeout)
    with _VERROU:
        if len(_CACHE_TUILES) >= CACHE_MAX:
            _CACHE_TUILES.clear()
        _CACHE_TUILES[cle] = octets
    return octets


def monde(lat: float, lon: float, z: int) -> tuple[float, float]:
    """Position (pixels) du point dans la projection Web Mercator au zoom z."""
    n = float(2**z)
    x = (lon + 180.0) / 360.0 * TAILLE_TUILE * n
    latitude = max(-85.0511, min(85.0511, float(lat)))
    rad = math.radians(latitude)
    y = (1.0 - math.log(math.tan(rad) + 1.0 / math.cos(rad)) / math.pi) / 2.0 * TAILLE_TUILE * n
    return x, y


def cadrage(
    points: list[tuple[float, float]], largeur: int, hauteur: int
) -> tuple[int, float, float]:
    """Choisit le zoom et le centre du monde pour afficher tous les points."""
    if len(points) == 1:
        z = ZOOM_LIEU
        return z, *monde(points[0][0], points[0][1], z)
    marge_x, marge_y = min(160.0, largeur * 0.3), min(140.0, hauteur * 0.4)
    for z in range(ZOOM_MAX, ZOOM_MIN - 1, -1):
        xy = [monde(lat, lon, z) for lat, lon in points]
        xs = [p[0] for p in xy]
        ys = [p[1] for p in xy]
        if (max(xs) - min(xs)) <= largeur - marge_x and (max(ys) - min(ys)) <= hauteur - marge_y:
            return z, (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
    z = ZOOM_MIN
    xy = [monde(lat, lon, z) for lat, lon in points]
    xs = [p[0] for p in xy]
    ys = [p[1] for p in xy]
    return z, (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0


def _pinceau_etiquette(p: QPainter, texte: str, x: float, y: float, couleur: str) -> None:
    police = QFont(p.font())
    police.setPixelSize(11)
    police.setBold(True)
    p.setFont(police)
    metriques = p.fontMetrics()
    largeur = min(float(metriques.horizontalAdvance(texte) + 18), 240.0)
    court = metriques.elidedText(texte, Qt.ElideRight, int(largeur - 18))
    grand = max(22.0, float(metriques.height()) + 8.0)
    gauche = max(4.0, min(x - largeur / 2.0, float(p.device().width()) - largeur - 4.0))
    haut = max(4.0, y - grand)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 235) if not _est_sombre() else QColor(30, 31, 32, 235))
    p.drawRoundedRect(QRectF(gauche, haut, largeur, grand), grand / 2.0, grand / 2.0)
    p.setPen(QPen(QColor("#1f1f1f" if not _est_sombre() else "#e8eaed")))
    p.drawText(QRectF(gauche, haut, largeur, grand), int(Qt.AlignCenter), court)
    p.setBrush(QColor(couleur))


def _est_sombre() -> bool:
    try:
        import theme

        return bool(theme.SOMBRE)
    except Exception:
        return False


def _dessiner_epingle(p: QPainter, x: float, y: float, couleur: str) -> None:
    chemin = QPainterPath()
    chemin.addEllipse(QPointF(x, y - 22.0), 11.0, 11.0)
    chemin.moveTo(x - 8.5, y - 14.5)
    chemin.lineTo(x + 8.5, y - 14.5)
    chemin.lineTo(x, y)
    chemin.closeSubpath()
    p.setPen(QPen(QColor("#ffffff"), 2.2))
    p.setBrush(QColor(couleur))
    p.drawPath(chemin)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#ffffff"))
    p.drawEllipse(QPointF(x, y - 22.0), 4.4, 4.4)


def charger_image(
    spec: dict,
    largeur: int = 480,
    hauteur: int = 276,
    satellite: bool = False,
    pause=time.sleep,
) -> bytes:
    """Geocode, telecharge les tuiles et renvoie l'image PNG de la carte."""
    largeur = max(120, min(900, int(largeur)))
    hauteur = max(100, min(900, int(hauteur)))
    points: list[tuple[float, float, str, str]] = []
    try:
        if spec.get("type") == "itineraire" and spec.get("origine") and spec.get("destination"):
            origine = str(spec["origine"])
            destination = str(spec["destination"])
            a = geocoder(origine)
            if a is None:
                raise ErreurCarte("Lieu introuvable sur OpenStreetMap.")
            pause(1.0)  # une requete Nominatim par seconde au plus
            b = geocoder(destination)
            if b is None:
                raise ErreurCarte("Lieu introuvable sur OpenStreetMap.")
            points = [
                (a[0], a[1], origine, "#188038"),
                (b[0], b[1], destination, "#d93025"),
            ]
        else:
            lieu = str(
                spec.get("destination") or spec.get("lieu") or spec.get("titre") or ""
            ).strip()
            if not lieu:
                raise ErreurCarte("Lieu introuvable sur OpenStreetMap.")
            position = geocoder(lieu)
            if position is None:
                raise ErreurCarte("Lieu introuvable sur OpenStreetMap.")
            points = [(position[0], position[1], lieu, "#d93025")]
    except ErreurCarte:
        raise
    except Exception:
        raise ErreurCarte("Service de localisation injoignable.") from None

    z, centre_x, centre_y = cadrage([(pt[0], pt[1]) for pt in points], largeur, hauteur)
    gauche = centre_x - largeur / 2.0
    haut = centre_y - hauteur / 2.0
    n = 2**z
    tx0 = max(0, int(math.floor(gauche / TAILLE_TUILE)))
    ty0 = max(0, int(math.floor(haut / TAILLE_TUILE)))
    tx1 = min(n - 1, int(math.floor((gauche + largeur) / TAILLE_TUILE)))
    ty1 = min(n - 1, int(math.floor((haut + hauteur) / TAILLE_TUILE)))
    if (tx1 - tx0 + 1) * (ty1 - ty0 + 1) > 36:
        raise ErreurCarte("Fond de carte injoignable : vérifiez la connexion.")

    image = QImage(largeur, hauteur, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor("#1e1f20" if satellite else "#e8eaed"))
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    try:
        for ty in range(ty0, ty1 + 1):
            for tx in range(tx0, tx1 + 1):
                try:
                    octets = tuile(z, tx, ty, satellite)
                except Exception:
                    raise ErreurCarte(
                        "Fond de carte injoignable : vérifiez la connexion."
                    ) from None
                im = QImage()
                if not im.loadFromData(QByteArray(octets)):
                    raise ErreurCarte("Fond de carte injoignable : vérifiez la connexion.")
                p.drawImage(QPointF(tx * TAILLE_TUILE - gauche, ty * TAILLE_TUILE - haut), im)

        coordonnees = []
        for lat, lon, _nom, _couleur in points:
            wx, wy = monde(lat, lon, z)
            coordonnees.append((wx - gauche, wy - haut))
        if len(coordonnees) == 2:
            (ax, ay), (bx, by) = coordonnees
            p.setPen(QPen(QColor(255, 255, 255, 230), 7.0, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(ax, ay), QPointF(bx, by))
            p.setPen(QPen(QColor("#1a73e8"), 4.0, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(ax, ay), QPointF(bx, by))
        for (lat, lon, nom, couleur), (x, y) in zip(points, coordonnees):
            if -20 <= x <= largeur + 20 and -20 <= y <= hauteur + 30:
                _pinceau_etiquette(p, nom, x, y - 38.0, couleur)
                _dessiner_epingle(p, x, y, couleur)

        attribution = "© Esri World Imagery" if satellite else "© Esri · OpenStreetMap"
        police = QFont(p.font())
        police.setPixelSize(9)
        p.setFont(police)
        p.setPen(QColor("#e8eaed" if satellite else "#3c4043"))
        p.setBrush(QColor(30, 31, 32, 150) if satellite else QColor(255, 255, 255, 190))
        largeur_attr = float(p.fontMetrics().horizontalAdvance(attribution) + 12)
        rect_attr = QRectF(largeur - largeur_attr - 6.0, hauteur - 20.0, largeur_attr, 16.0)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(rect_attr, 8.0, 8.0)
        p.setPen(QColor("#e8eaed" if satellite else "#3c4043"))
        p.drawText(rect_attr, int(Qt.AlignCenter), attribution)
    finally:
        p.end()

    tampon = QBuffer()
    tampon.open(QIODevice.WriteOnly)
    image.save(tampon, "PNG")
    return bytes(tampon.data())
