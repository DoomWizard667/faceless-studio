from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

# Endpoints typiques d'un routeur FreeLLMAPI local (Docker / one-liner, app bureau)
ROUTER_CANDIDATES = [
    "http://localhost:3001/v1",
    "http://127.0.0.1:3001/v1",
    "http://127.0.0.1:31415/v1",
]

LLM_MAX_RETRIES = 4
LLM_RETRY_BASE_DELAY = 4.0


def _auth_headers(api_key: str) -> dict:
    return {"Authorization": f"Bearer {api_key}"}


def llm_chat(messages: list, base_url: str, api_key: str, model: str, temperature: float = 0.9) -> str:
    """Completion OpenAI-compatible avec retries 429/5xx et erreurs reseau.

    Les tiers gratuits des routeurs (FreeLLMAPI) renvoient frequemment des
    429 en fin de journee : backoff exponentiel plafonne, puis abandon
    (l'appelant recoit l'exception et retombe sur le generateur hors-ligne).
    """
    url = base_url.rstrip("/") + "/chat/completions"
    payload = json.dumps(
        {"model": model, "messages": messages, "temperature": temperature}
    ).encode("utf-8")
    last_error: Exception | None = None
    for attempt in range(LLM_MAX_RETRIES):
        request = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json", **_auth_headers(api_key)},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                data = json.loads(response.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as exc:
            if exc.code not in (429,) and exc.code < 500:
                raise
            last_error = exc
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError) as exc:
            last_error = exc
        if attempt + 1 < LLM_MAX_RETRIES:
            delay = min(LLM_RETRY_BASE_DELAY * (2 ** attempt), 30.0)
            print(f"   LLM : HTTP/network retry ({attempt + 1}/{LLM_MAX_RETRIES}) dans {delay:.0f}s")
            time.sleep(delay)
    raise last_error if last_error else RuntimeError("LLM chat echoue sans erreur connue")


def llm_models(base_url: str, api_key: str, timeout: float = 10) -> list:
    """Liste les modèles exposés par un endpoint OpenAI-compatible.

    Fonctionne avec FreeLLMAPI (http://localhost:3001/v1), Ollama,
    Mistral, OpenAI, etc. Retourne une liste d'ids (ex: ["auto", ...]).
    """
    url = base_url.rstrip("/") + "/models"
    request = urllib.request.Request(url, headers=_auth_headers(api_key))
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read().decode("utf-8"))
    return [m.get("id", "") for m in data.get("data", [])]


def detect_router(timeout: float = 1.5) -> str | None:
    """Détecte un routeur FreeLLMAPI local en cours d'exécution.

    Sonde les endpoints connus via /models. Une réponse 401/403 compte
    quand même comme « routeur présent » (clé unifiée manquante).
    Retourne la base URL détectée ou None.
    """
    probe_key = os.environ.get("LLM_API_KEY", "").strip() or "freellmapi-local"
    for base in ROUTER_CANDIDATES:
        try:
            llm_models(base, probe_key, timeout=timeout)
            return base
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                return base
        except (urllib.error.URLError, OSError, ValueError):
            continue
    return None


def resolve_llm() -> tuple:
    """Résout (base_url, api_key, model) pour le scripteur.

    Priorité : variables LLM_* du .env, sinon auto-détection d'un routeur
    FreeLLMAPI local (modèle "auto"), sinon défaut Mistral.
    """
    base = os.environ.get("LLM_BASE_URL", "").strip()
    key = os.environ.get("LLM_API_KEY", "").strip()
    model = os.environ.get("LLM_MODEL", "").strip()
    detected = None
    if not base or not key:
        detected = detect_router()
    if not base:
        base = detected or "https://api.mistral.ai/v1"
    if not model:
        model = "auto" if (detected or ":3001" in base or ":31415" in base) else "mistral-small-latest"
    return base, key, model


def llm_smoke_test(base_url: str, api_key: str, model: str) -> str:
    """Mini complétion de bout en bout (quelques tokens) pour valider le routage."""
    return llm_chat(
        [{"role": "user", "content": "Réponds uniquement par le mot OK."}],
        base_url=base_url,
        api_key=api_key,
        model=model,
        temperature=0.0,
    )
