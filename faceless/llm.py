import json
import urllib.error
import urllib.request


def llm_chat(messages: list, base_url: str, api_key: str, model: str, temperature: float = 0.9) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = json.dumps(
        {"model": model, "messages": messages, "temperature": temperature}
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def llm_models(base_url: str, api_key: str, timeout: float = 10) -> list:
    """Liste les modèles exposés par un endpoint OpenAI-compatible.

    Fonctionne avec FreeLLMAPI (http://localhost:3001/v1), Ollama,
    Mistral, OpenAI, etc. Retourne une liste d'ids (ex: ["auto", ...]).
    """
    url = base_url.rstrip("/") + "/models"
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read().decode("utf-8"))
    return [m.get("id", "") for m in data.get("data", [])]


def llm_smoke_test(base_url: str, api_key: str, model: str) -> str:
    """Mini complétion de bout en bout (quelques tokens) pour valider le routage."""
    return llm_chat(
        [{"role": "user", "content": "Réponds uniquement par le mot OK."}],
        base_url=base_url,
        api_key=api_key,
        model=model,
        temperature=0.0,
    )
