#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Scraping programme-tv.com et serveur FastAPI pour la WebApp Programme TV.
Inspiré de scrap_licitor.py : requests + BeautifulSoup, throttle, User-Agent.
Données extraites : chaîne, émission (titre, type, description), heure début/fin, vignette.
"""

import re
import time
import random
import json
import urllib.parse
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional

import requests
from bs4 import BeautifulSoup
from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# ---------------------------------------------------------------------------
# Configuration scraping
# ---------------------------------------------------------------------------
BASE_URL = "https://www.programme-tv.com"
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
]
THROTTLE_MIN, THROTTLE_MAX = 1, 2

# Cache en mémoire (date_str -> data, timestamp)
_cache_jour: dict[str, tuple[dict, float]] = {}
_cache_chaine: dict[str, tuple[dict, float]] = {}
CACHE_TTL_SEC = 900  # 15 min


def _safe_request(url: str) -> requests.Response:
    """Requête HTTP avec User-Agent et throttle (politesse)."""
    time.sleep(random.uniform(THROTTLE_MIN, THROTTLE_MAX))
    headers = {"User-Agent": random.choice(USER_AGENTS)}
    return requests.get(url, headers=headers, timeout=25)


def _parse_duration(span_text: str) -> Optional[int]:
    """Extrait la durée en minutes depuis un texte du type 'Policier -  1:30 - France - 2024'."""
    if not span_text:
        return None
    # motif H:MM ou H:MM
    m = re.search(r"(\d+)\s*:\s*(\d+)", span_text)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    m = re.search(r"(\d+)\s*h", span_text, re.I)
    if m:
        return int(m.group(1)) * 60
    return None


def _parse_time(hour_str: str, base_date: date) -> Optional[datetime]:
    """Convertit '21:10' en datetime (jour base_date)."""
    if not hour_str or not hour_str.strip():
        return None
    m = re.match(r"(\d{1,2})\s*:\s*(\d{2})", hour_str.strip())
    if not m:
        return None
    h, mn = int(m.group(1)), int(m.group(2))
    if h > 23 or mn > 59:
        return None
    return datetime(base_date.year, base_date.month, base_date.day, h, mn, 0)


def _date_from_h1(soup: BeautifulSoup) -> date:
    """Extrait la date du titre h1 (ex. 'Le programme TV de ce soir - Mardi 10/03/2026')."""
    h1 = soup.select_one(".list-programm .row h1, .js-zone .row h1")
    if not h1:
        return date.today()
    text = h1.get_text(strip=True)
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, mo, d)
        except ValueError:
            pass
    return date.today()


def _durations_from_sidebar(soup: BeautifulSoup) -> dict[str, int]:
    """Récupère les durées depuis la sidebar .thisevening (programme id -> minutes)."""
    out = {}
    for item in soup.select(".thisevening .item"):
        link = item.select_one(".details a[href*='/television/']")
        span = item.select_one(".details span")
        if not link or not span:
            continue
        href = link.get("href", "")
        mid = re.search(r"/television/(\d+)/", href)
        if not mid:
            continue
        pid = mid.group(1)
        dur = _parse_duration(span.get_text(strip=True))
        if dur is not None:
            out[pid] = dur
    return out


def scrape_ce_soir(html_text: str, base_date: Optional[date] = None) -> dict:
    """
    Parse le HTML de la page d'accueil (ce soir) et retourne la structure :
    { "date": "YYYY-MM-DD", "channels": [ { "id", "name", "logo", "programs": [ { "id", "title", "type", "description", "start", "end", "thumbnail", "url" } ] } ] }
    """
    soup = BeautifulSoup(html_text, "html.parser")
    day = base_date or _date_from_h1(soup)
    date_str = day.isoformat()
    durations = _durations_from_sidebar(soup)

    channels = []
    zone = soup.select_one(".js-zone")
    if not zone:
        return {"date": date_str, "channels": []}

    for row in zone.select(".row"):
        chaine_el = row.select_one(".chaine a[href*='/chaine/']")
        if not chaine_el:
            continue
        href_ch = chaine_el.get("href", "")
        mid = re.search(r"/chaine/(\d+)/", href_ch)
        channel_id = mid.group(1) if mid else ""
        channel_name = row.select_one(".chaine .nom")
        channel_name = channel_name.get_text(strip=True) if channel_name else ""
        img_ch = row.select_one(".chaine img")
        logo = ""
        if img_ch:
            logo = img_ch.get("data-src") or img_ch.get("src") or ""
            if logo and not logo.startswith("http"):
                logo = BASE_URL.rstrip("/") + "/" + logo.lstrip("/")

        programs = []
        boxes = row.select(".box.sortorder[data-id]")
        for i, box in enumerate(boxes):
            pid = box.get("data-id", "")
            hour_el = box.select_one(".details .hour")
            title_el = box.select_one(".details .title")
            episode_el = box.select_one(".details .episode")
            type_el = box.select_one(".details .type")
            link_el = box.select_one("a[href*='/television/']")
            img_el = box.select_one(".width50 img")

            start_time = _parse_time(hour_el.get_text(strip=True) if hour_el else "", day) if hour_el else None
            title = title_el.get_text(strip=True) if title_el else ""
            description = episode_el.get_text(strip=True) if episode_el else ""
            genre = type_el.get_text(strip=True) if type_el else ""
            url_prog = link_el.get("href", "") if link_el else ""
            if url_prog and not url_prog.startswith("http"):
                url_prog = BASE_URL.rstrip("/") + "/" + url_prog.lstrip("/")
            thumbnail = ""
            if img_el:
                thumbnail = img_el.get("data-src") or img_el.get("src") or ""
                if thumbnail and not thumbnail.startswith("http"):
                    thumbnail = BASE_URL.rstrip("/") + "/" + thumbnail.lstrip("/")

            duration_min = durations.get(pid) if pid else None
            if duration_min is None and start_time:
                # Défaut : prochaine émission ou +30 min
                next_start = None
                if i + 1 < len(boxes):
                    next_el = boxes[i + 1].select_one(".details .hour")
                    if next_el:
                        next_start = _parse_time(next_el.get_text(strip=True), day)
                if next_start and start_time < next_start:
                    duration_min = int((next_start - start_time).total_seconds() / 60)
                else:
                    duration_min = 30
            end_time = None
            if start_time and duration_min:
                end_time = start_time + timedelta(minutes=duration_min)

            programs.append({
                "id": pid,
                "title": title,
                "type": genre,
                "description": description,
                "start": start_time.isoformat() if start_time else None,
                "end": end_time.isoformat() if end_time else None,
                "duration_minutes": duration_min,
                "thumbnail": thumbnail,
                "url": url_prog,
            })
        if channel_id and (channel_name or programs):
            channels.append({
                "id": channel_id,
                "name": channel_name,
                "logo": logo,
                "programs": programs,
            })

    vod = _scrape_vod(soup)
    return {"date": date_str, "channels": channels, "vod": vod}


def _scrape_vod(soup: BeautifulSoup) -> dict:
    """Extrait les nouveautés Netflix et Amazon Prime Video (section après le h1 VOD)."""
    netflix_logo, prime_logo = "", ""
    netflix_items, prime_items = [], []
    # Section VOD : après le h1 "Les nouveautés sur vos plateformes de streaming (VOD) préférées"
    h1 = None
    for el in soup.find_all("h1"):
        txt = (el.get_text(strip=True) or "").lower()
        if "nouveautés" in txt and "vod" in txt:
            h1 = el
            break
    if not h1:
        return {"netflix": {"logo": "", "items": []}, "prime": {"logo": "", "items": []}}
    for row in h1.find_all_next("div", class_="row"):
        chaine_a = row.select_one(".chaine a[href*='vod-']")
        if not chaine_a:
            continue
        href = chaine_a.get("href", "")
        if "vod-netflix" in href:
            if not netflix_logo:
                img_ch = row.select_one(".chaine img")
                if img_ch:
                    netflix_logo = img_ch.get("src") or img_ch.get("data-src") or ""
            target = netflix_items
        elif "vod-amazon" in href:
            if not prime_logo:
                img_ch = row.select_one(".chaine img")
                if img_ch:
                    prime_logo = img_ch.get("src") or img_ch.get("data-src") or ""
            target = prime_items
        else:
            continue
        for box in row.select(".box_new.sortorder"):
            link_el = box.select_one("a[href*='vod-detail-']")
            url_prog = link_el.get("href", "") if link_el else ""
            if url_prog and not url_prog.startswith("http"):
                url_prog = BASE_URL.rstrip("/") + "/" + url_prog.lstrip("/")
            img_el = box.select_one(".width50 img")
            thumb = (img_el.get("src") or img_el.get("data-src") or "") if img_el else ""
            if thumb and not thumb.startswith("http"):
                thumb = BASE_URL.rstrip("/") + "/" + thumb.lstrip("/")
            hour_el = box.select_one(".details .hour")
            title_el = box.select_one(".details .title")
            episode_el = box.select_one(".details .episode")
            type_el = box.select_one(".details .type")
            target.append({
                "title": title_el.get_text(strip=True) if title_el else "",
                "type": type_el.get_text(strip=True) if type_el else "",
                "description": episode_el.get_text(strip=True) if episode_el else "",
                "date": hour_el.get_text(strip=True) if hour_el else "",
                "thumbnail": thumb,
                "url": url_prog,
            })
    if netflix_logo and not netflix_logo.startswith("http"):
        netflix_logo = BASE_URL.rstrip("/") + "/" + netflix_logo.lstrip("/")
    if prime_logo and not prime_logo.startswith("http"):
        prime_logo = BASE_URL.rstrip("/") + "/" + prime_logo.lstrip("/")
    return {
        "netflix": {"logo": netflix_logo, "items": netflix_items},
        "prime": {"logo": prime_logo, "items": prime_items},
    }


def scrape_programme_detail(url: str) -> dict:
    """Récupère le détail depuis la page de l'émission (contenu de div.left.detail-programm)."""
    if not url or ("/television/" not in url and "/vod-detail-" not in url):
        return {"description": "", "title": ""}
    try:
        r = _safe_request(url)
        r.raise_for_status()
    except requests.RequestException:
        return {"description": "", "title": ""}
    soup = BeautifulSoup(r.text, "html.parser")
    # Bloc principal : div.left.detail-programm
    detail_block = soup.select_one("div.left.detail-programm")
    title = ""
    description_parts = []
    if detail_block:
        h1_el = detail_block.select_one("h1")
        if h1_el:
            title = h1_el.get_text(strip=True)
        # Texte d'introduction + synopsis long (y compris éventuels <intro> et <blockquote>).
        # On utilise separator=" " pour réinsérer des espaces entre les nœuds HTML
        # (ex. "Une famille en or" au lieu de "Unefamilleenor").
        for el in detail_block.select(
            "intro, .intro, p, blockquote, .synopsis, .description, [class*='synopsis'], [class*='description']"
        ):
            t = el.get_text(" ", strip=True)
            if t and len(t) > 20 and t not in description_parts:
                description_parts.append(t)
        if not description_parts:
            for el in detail_block.find_all(["p", "div"], class_=lambda c: c and "desc" in "".join(c).lower()):
                t = el.get_text(" ", strip=True)
                if t and len(t) > 20:
                    description_parts.append(t)
    if not title:
        for el in soup.select("h1"):
            t = el.get_text(strip=True)
            if t and len(t) < 200:
                title = t
                break
    if not description_parts:
        for sel in (".synopsis", ".description", "article p"):
            for el in soup.select(sel):
                t = el.get_text(" ", strip=True)
                if t and len(t) > 20:
                    description_parts.append(t)
                    break
    # Concatène l'ensemble des morceaux pour garder tout le texte disponible,
    # en séparant chaque bloc par un retour à la ligne.
    description = "\n\n".join(description_parts) if description_parts else ""
    return {"title": title, "description": description}


def fetch_page_ce_soir(for_date: Optional[date] = None) -> str:
    """Récupère le HTML de la page « ce soir » (ou pour une date donnée)."""
    if for_date and for_date != date.today():
        # URL avec date : /DDMMYYYY/tnt/ma-soiree.html
        ddmmyyyy = for_date.strftime("%d%m%Y")
        url = f"{BASE_URL}/{ddmmyyyy}/tnt/ma-soiree.html"
    else:
        url = BASE_URL + "/"
    r = _safe_request(url)
    r.raise_for_status()
    return r.text


def get_programme_jour(for_date: Optional[date] = None) -> dict:
    """Retourne le programme du jour (ce soir) avec cache. VOD lue depuis la page d'accueil."""
    d = for_date or date.today()
    key = d.isoformat()
    if key in _cache_jour:
        data, ts = _cache_jour[key]
        if time.time() - ts < CACHE_TTL_SEC:
            return data
    try:
        html = fetch_page_ce_soir(for_date)
        data = scrape_ce_soir(html, for_date)
        # VOD (Netflix / Prime) est sur la page d'accueil, pas sur la page "ce soir" datée
        try:
            r_home = _safe_request(BASE_URL + "/")
            r_home.raise_for_status()
            soup_home = BeautifulSoup(r_home.text, "html.parser")
            data["vod"] = _scrape_vod(soup_home)
        except requests.RequestException:
            data.setdefault("vod", {"netflix": {"logo": "", "items": []}, "prime": {"logo": "", "items": []}})
        _cache_jour[key] = (data, time.time())
        return data
    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=f"Scraper indisponible: {e}")


def get_programme_chaine(channel_id: str, for_date: Optional[date] = None) -> dict:
    """Retourne le programme du jour pour une chaîne (filtre sur get_programme_jour)."""
    data = get_programme_jour(for_date)
    for ch in data.get("channels", []):
        if ch.get("id") == channel_id:
            return {"date": data["date"], "channel": ch}
    return {"date": data.get("date", ""), "channel": {"id": channel_id, "name": "", "logo": "", "programs": []}}


# ---------------------------------------------------------------------------
# FastAPI
# ---------------------------------------------------------------------------
app = FastAPI(title="Programme TV", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_frontend_dir = Path(__file__).resolve().parent / "frontend"


@app.get("/api/programme-tv/jour")
def api_jour(date_jour: Optional[str] = Query(None, description="YYYY-MM-DD")):
    """Programme du jour pour toutes les chaînes (page ce soir)."""
    d = None
    if date_jour:
        try:
            d = datetime.strptime(date_jour, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=400, detail="Date invalide (attendu YYYY-MM-DD)")
    return get_programme_jour(d)


@app.get("/api/programme-tv/chaine/{channel_id}")
def api_chaine(channel_id: str, date_jour: Optional[str] = Query(None)):
    """Programme du jour pour une chaîne."""
    d = None
    if date_jour:
        try:
            d = datetime.strptime(date_jour, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=400, detail="Date invalide")
    return get_programme_chaine(channel_id, d)


@app.get("/api/programme-tv/detail")
def api_detail(url: str = Query(..., description="URL de la page de l'émission (programme-tv.com)")):
    """Détail d'une émission : on va chercher la page via le lien href (ex. programme-tv.com/vod-detail-netflix/...)."""
    # L'URL doit être une page programme-tv.com (lien href), pas une URL d'API
    # Décodage explicite au cas où l'URL serait encore encodée (%, %3A, %2F, etc.)
    decoded_url = urllib.parse.unquote(url) if url else url

    if not decoded_url or "/api" in decoded_url:
        raise HTTPException(status_code=400, detail="URL invalide")

    original_url = decoded_url
    final_url = decoded_url
    if final_url and not final_url.startswith(("http://", "https://")):
        final_url = BASE_URL.rstrip("/") + "/" + final_url.lstrip("/")

    if not final_url or "programme-tv.com" not in final_url:
        raise HTTPException(status_code=400, detail="URL invalide")
    detail = scrape_programme_detail(final_url)
    return detail


@app.get("/health")
def health():
    return {"status": "ok"}


if _frontend_dir.is_dir():
    app.mount("/", StaticFiles(directory=str(_frontend_dir), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
