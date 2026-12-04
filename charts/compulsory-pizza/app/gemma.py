"""Gemma 4 E4B client for an OpenAI-compatible OpenShift AI endpoint."""

import json
import os
from urllib.request import Request, urlopen


class GemmaClient:
    def __init__(self, url, model, credential_env):
        self.url = url
        self.model = model
        self.credential_env = credential_env

    def ask_json(self, instructions, context):
        headers = {"Content-Type": "application/json"}
        if self.credential_env != "-":
            token = os.environ.get(self.credential_env)
            if not token:
                raise ValueError(
                    f"Attach an OpenShell provider that supplies {self.credential_env} before using the model."
                )
            headers["Authorization"] = f"Bearer {token}"

        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": json.dumps(context)},
            ],
            "temperature": 0,
            "max_tokens": 512,
        }
        request = Request(self.url, data=json.dumps(body).encode(), headers=headers)
        with urlopen(request, timeout=40) as response:
            completion = json.load(response)

        try:
            content = completion["choices"][0]["message"]["content"].strip()
            if content.startswith("```") and content.endswith("```"):
                _, _, content = content.partition("\n")
                content = content[:-3].strip()
            return json.loads(content)
        except (KeyError, IndexError, TypeError, AttributeError, ValueError) as error:
            raise ValueError("The model did not return valid JSON in its chat response.") from error
