"""Gemma 4 E4B client for an OpenAI-compatible OpenShift AI endpoint."""

import json
import os
import ssl
from urllib.request import Request, urlopen

try:
    import certifi
except ImportError:
    certifi = None


class GemmaClient:
    def __init__(self, url, model, credential_env):
        self.url = url
        self.model = model
        self.credential_env = credential_env
        self.tls = ssl.create_default_context()
        if certifi is not None:
            self.tls.load_verify_locations(cafile=certifi.where())

    def ask_json(self, instructions, context):
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": json.dumps(context)},
            ],
            "temperature": 0,
            "max_tokens": 512,
        }
        request = Request(self.url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        if self.credential_env != "-":
            token = os.environ.get(self.credential_env)
            if not token or "\n" in token or "\r" in token:
                raise ValueError(f"Set a valid serving token in {self.credential_env} before calling the model.")
            request.add_unredirected_header("Authorization", f"Bearer {token}")
        with urlopen(request, timeout=40, context=self.tls) as response:
            completion = json.load(response)

        try:
            content = completion["choices"][0]["message"]["content"].strip()
            if content.startswith("```") and content.endswith("```"):
                _, _, content = content.partition("\n")
                content = content[:-3].strip()
            return json.loads(content)
        except (KeyError, IndexError, TypeError, AttributeError, ValueError) as error:
            raise ValueError("The model did not return valid JSON in its chat response.") from error
