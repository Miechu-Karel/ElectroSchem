"""Wspólna reguła kolizji prostokątów schematu."""


def hitboxes_overlap(a, b):
    # Krawędzie i narożniki mogą się stykać. Tolerancja usuwa błędy obrotu.
    return (min(a.right(), b.right()) - max(a.left(), b.left()) > 0.01
            and min(a.bottom(), b.bottom()) - max(a.top(), b.top()) > 0.01)
