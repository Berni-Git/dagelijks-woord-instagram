#!/usr/bin/env python3
"""
Publie l'image générée sur Instagram (API Instagram avec connexion Instagram).

Version avec diagnostic : affiche le détail complet des erreurs renvoyées par
Meta, vérifie le token et l'accès à l'image avant de publier, et réessaie
automatiquement en cas d'erreur serveur (5xx).

Variables d'environnement requises :
  IG_USER_ID, IG_ACCESS_TOKEN, IMAGE_URL
"""
import os
import sys
import time
import requests

GRAPH_API = "https://graph.instagram.com/v23.0"


def request_with_retry(method, url, retries=3, wait=20, **kwargs):
    """Réessaie automatiquement si Meta répond par une erreur serveur (5xx)."""
    resp = None
    for attempt in range(1, retries + 1):
        resp = requests.request(method, url, timeout=60, **kwargs)
        if resp.status_code < 500:
            return resp
        print(f"Erreur serveur {resp.status_code} (tentative {attempt}/{retries}) : {resp.text}")
        if attempt < retries:
            time.sleep(wait)
    return resp


def fail(step, resp):
    print(f"\n=== ECHEC à l'étape : {step} ===", file=sys.stderr)
    print(f"Code HTTP : {resp.status_code}", file=sys.stderr)
    print(f"Réponse de Meta : {resp.text}", file=sys.stderr)
    sys.exit(1)


def main():
    ig_user_id = os.environ["IG_USER_ID"]
    access_token = os.environ["IG_ACCESS_TOKEN"]
    image_url = os.environ["IMAGE_URL"]

    here = os.path.dirname(os.path.abspath(__file__))
    caption_path = os.path.join(here, "caption.txt")
    caption = ""
    if os.path.exists(caption_path):
        with open(caption_path, encoding="utf-8") as f:
            caption = f.read()

    # Diagnostic 1 : le token est-il valide ?
    me = requests.get(
        f"{GRAPH_API}/me",
        params={"fields": "id,username", "access_token": access_token},
        timeout=30,
    )
    print(f"[Diagnostic token] HTTP {me.status_code} : {me.text}")

    # Diagnostic 2 : l'image est-elle accessible publiquement ?
    try:
        img = requests.head(image_url, timeout=30, allow_redirects=True)
        print(f"[Diagnostic image] HTTP {img.status_code}, type : {img.headers.get('Content-Type')}")
    except requests.RequestException as e:
        print(f"[Diagnostic image] Impossible d'accéder à l'image : {e}")

    # 1. Créer le conteneur média
    create_resp = request_with_retry(
        "POST",
        f"{GRAPH_API}/{ig_user_id}/media",
        data={"image_url": image_url, "caption": caption, "access_token": access_token},
    )
    if not create_resp.ok:
        fail("création du conteneur média", create_resp)
    creation_id = create_resp.json()["id"]
    print(f"Conteneur média créé : {creation_id}")

    # 2. Attendre que Meta ait fini de traiter l'image
    for _ in range(10):
        status_resp = requests.get(
            f"{GRAPH_API}/{creation_id}",
            params={"fields": "status_code", "access_token": access_token},
            timeout=30,
        )
        if not status_resp.ok:
            fail("vérification du statut", status_resp)
        status = status_resp.json().get("status_code")
        print(f"Statut du conteneur : {status}")
        if status == "FINISHED":
            break
        time.sleep(5)
    else:
        print("Le conteneur n'est pas prêt après plusieurs tentatives.", file=sys.stderr)
        sys.exit(1)

    # 3. Publier
    publish_resp = request_with_retry(
        "POST",
        f"{GRAPH_API}/{ig_user_id}/media_publish",
        data={"creation_id": creation_id, "access_token": access_token},
    )
    if not publish_resp.ok:
        fail("publication", publish_resp)
    print("Publication réussie :", publish_resp.json())


if __name__ == "__main__":
    main()
