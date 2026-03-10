# WebApp Programme TV

Application autonome pour afficher les grilles TV (source : programme-tv.com) **sans publicité**, avec frise chronologique et détail par chaîne.

## Structure

- **programme-tv.py** : scraper (requests + BeautifulSoup) + serveur FastAPI (API + service du frontend)
- **frontend/** : page d’accueil (grille du jour, frise, popup détail) et page par chaîne

## Lancer l’application

```bash
cd webapp-programme-tv
pip install -r requirements.txt
python programme-tv.py
```

Ouvrir [http://localhost:8001](http://localhost:8001).

## API

- `GET /api/programme-tv/jour?date_jour=YYYY-MM-DD` : programme du jour (toutes les chaînes)
- `GET /api/programme-tv/chaine/{id}?date_jour=YYYY-MM-DD` : programme du jour pour une chaîne
- `GET /health` : santé du serveur

## Données extraites

Par émission : chaîne, titre, type (film, série, documentaire, jeu, magazine, etc.), description, heure début/fin, durée, vignette, lien détail.
