"""LLM client for an OpenAI-compatible chat completions endpoint."""

import json
import os
import ssl
from urllib.error import HTTPError
from urllib.request import Request, urlopen

try:
    import certifi
except ImportError:
    certifi = None


class ToolCallError(ValueError):
    """A tool call could not be used by the application."""


class LLMClient:
    def __init__(self, url, model, credential_env):
        self.url = url
        self.model = model
        self.credential_env = credential_env
        self.tls = ssl.create_default_context()
        if certifi is not None:
            self.tls.load_verify_locations(cafile=certifi.where())

    def _complete(self, instructions, prompt, **options):
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "max_tokens": 512,
            **options,
        }
        request = Request(self.url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        if self.credential_env != "-":
            token = os.environ.get(self.credential_env)
            if not token or "\n" in token or "\r" in token:
                raise ValueError(f"Set a valid serving token in {self.credential_env} before calling the model.")
            request.add_unredirected_header("Authorization", f"Bearer {token}")
        try:
            with urlopen(request, timeout=40, context=self.tls) as response:
                return json.load(response)
        except HTTPError as error:
            if "tools" in options and error.code == 400:
                detail = error.read(8192).decode(errors="replace")
                if "--tool-call-parser" in detail or "--enable-auto-tool-choice" in detail:
                    raise ToolCallError("tool_calling_unavailable") from None
            raise

    def ask_json(self, instructions, context, *, schema=None):
        options = {}
        if schema is not None:
            options["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": schema, "strict": True},
            }
            options["chat_template_kwargs"] = {"enable_thinking": False}
        completion = self._complete(instructions, json.dumps(context), **options)
        try:
            content = completion["choices"][0]["message"]["content"].strip()
            if content.startswith("```") and content.endswith("```"):
                _, _, content = content.partition("\n")
                content = content[:-3].strip()
            return json.loads(content)
        except (KeyError, IndexError, TypeError, AttributeError, ValueError) as error:
            raise ValueError("The model did not return valid JSON in its chat response.") from error

    def call_tool(self, instructions, prompt, tools):
        choice = "required"
        if len(tools) == 1:
            choice = {"type": "function", "function": {"name": tools[0]["function"]["name"]}}
        try:
            completion = self._complete(
                instructions, prompt, tools=tools, tool_choice=choice,
                parallel_tool_calls=False,
                chat_template_kwargs={"enable_thinking": False},
            )
            message = completion["choices"][0]["message"]
            calls = message["tool_calls"]
            if not isinstance(calls, list) or len(calls) != 1:
                raise ValueError("Expected exactly one function call.")
            call = calls[0]
            name = call["function"]["name"]
            arguments = json.loads(call["function"]["arguments"])
            allowed = {tool["function"]["name"] for tool in tools}
            if call["type"] != "function" or name not in allowed or not isinstance(arguments, dict):
                raise ValueError("The model returned a function outside the active tool schema.")
        except ToolCallError:
            raise
        except (KeyError, IndexError, TypeError, AttributeError, ValueError) as error:
            raise ToolCallError("invalid_tool_call") from error
        return {"name": name, "arguments": arguments}
