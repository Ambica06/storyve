import requests
import json
from config.constants import OLLAMA_URL
from config.settings import CONTEXT_TOKENS, LLM_TIMEOUT_SECONDS, MODEL_NAME, TEMPERATURE


def extract_json(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}") + 1

        if start != -1 and end > start:
            return json.loads(text[start:end])

        raise ValueError("Model response contains no JSON object")


def call_llm(prompt):
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL_NAME,
            "prompt": prompt,
            "stream": False,
            # Makes Ollama constrain the output to valid JSON.
            "format": "json",
            "options": {
                "temperature": TEMPERATURE,
                "num_ctx": CONTEXT_TOKENS,
            },
        },
        timeout=LLM_TIMEOUT_SECONDS,
    )

    if response.status_code != 200:
        raise Exception(response.text)

    output = response.json()["response"]

    return extract_json(output)
