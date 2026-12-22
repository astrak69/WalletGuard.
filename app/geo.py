"""Villes connues (latitude, longitude). Dans une vraie application mobile, la position vient
du GPS du téléphone ; ici l'interface de démonstration choisit une ville pour simuler le contexte."""
import random

CITIES: dict[str, tuple[float, float]] = {
    "Casablanca": (33.5731, -7.5898), "Rabat": (34.0209, -6.8416), "Marrakech": (31.6295, -7.9811),
    "Fès": (34.0181, -5.0078), "Tanger": (35.7595, -5.8340), "Agadir": (30.4278, -9.5981),
    "Oujda": (34.6814, -1.9086), "Meknès": (33.8935, -5.5473), "Kénitra": (34.2610, -6.5802),
    "Tétouan": (35.5889, -5.3626), "Laâyoune": (27.1253, -13.1625),
}


def locate(city: str) -> tuple[float, float]:
    lat, lng = CITIES[city]
    return round(lat + random.uniform(-0.02, 0.02), 5), round(lng + random.uniform(-0.02, 0.02), 5)
