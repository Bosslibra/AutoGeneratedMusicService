"""ACE-Step 1.5 provider (local model, zero cost) talking to its REST API.

STATUS: written against the documented API (docs/en/API.md of ACE-Step 1.5) but NOT yet tested
against a real server (no GPU available during development). `verified` stays False until it
has been run on the GPU machine.

Server (on the GPU machine):  python -m acestep.api_server   -> http://127.0.0.1:8001
Workflow: POST /release_task -> POST /query_result (poll) -> GET /v1/audio?path=...
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from urllib.parse import urljoin

import httpx

from ..config import get_settings
from .base import (
    GenerationRequest,
    GenerationResult,
    MusicGenerationProvider,
    ProviderError,
    ProviderStatus,
)


class AceStepProvider(MusicGenerationProvider):
    name = "acestep"
    label = "ACE-Step 1.5 (locale, gratuito)"
    verified = False
    supports_negative_prompt = False
    supports_bpm = True
    max_duration_s = 600
    notes = (
        "Modello locale con licenza MIT. NON ancora testato su un server reale: "
        "il test di velocita/qualita sulla GTX 1070 e' in sospeso."
    )

    def __init__(self) -> None:
        s = get_settings()
        self.base = s.acestep_url.rstrip("/") + "/"
        self.timeout = s.acestep_timeout_seconds
        self.headers = {"Authorization": f"Bearer {s.acestep_api_key}"} if s.acestep_api_key else {}

    def check(self) -> ProviderStatus:
        try:
            r = httpx.get(urljoin(self.base, "health"), headers=self.headers, timeout=3)
            r.raise_for_status()
            return ProviderStatus(True, f"server raggiungibile ({self.base})")
        except Exception as exc:  # noqa: BLE001
            return ProviderStatus(False, f"server ACE-Step non raggiungibile su {self.base}: {type(exc).__name__}")

    def generate(self, request: GenerationRequest, dest_dir: Path) -> GenerationResult:
        body = {
            "prompt": request.prompt,
            "lyrics": "[Instrumental]",
            "audio_duration": max(10, min(request.duration_s, self.max_duration_s)),
            "batch_size": 1,
            "seed": request.seed,
            "use_random_seed": False,
            "audio_format": "wav",
            "task_type": "text2music",
            "thinking": False,
        }
        if request.bpm:
            body["bpm"] = request.bpm
        try:
            with httpx.Client(base_url=self.base, headers=self.headers, timeout=60) as client:
                task_id = self._unwrap(client.post("release_task", json=body))["task_id"]
                result = self._poll(client, task_id)
                dest_dir.mkdir(parents=True, exist_ok=True)
                path = dest_dir / "original.wav"
                self._download(client, result["file"], path)
        except ProviderError:
            raise
        except httpx.HTTPError as exc:
            raise ProviderError(f"ACE-Step non raggiungibile: {exc}") from exc
        return GenerationResult(path=path, seed=request.seed, cost=0.0, info={"task_id": task_id, "metas": result.get("metas")})

    # -- helpers -----------------------------------------------------------------------------
    @staticmethod
    def _unwrap(resp: httpx.Response) -> dict:
        if resp.status_code == 429:
            raise ProviderError("coda ACE-Step piena, riprovo piu tardi")
        if resp.status_code >= 400:
            raise ProviderError(f"ACE-Step HTTP {resp.status_code}: {resp.text[:200]}", retryable=resp.status_code >= 500)
        return resp.json()["data"]

    def _poll(self, client: httpx.Client, task_id: str) -> dict:
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            rows = self._unwrap(client.post("query_result", json={"task_id_list": [task_id]}))
            row = next((r for r in rows if r.get("task_id") == task_id), None)
            if row and row.get("status") == 1:
                parsed = json.loads(row["result"]) if isinstance(row["result"], str) else row["result"]
                entry = parsed[0] if isinstance(parsed, list) else parsed
                if not entry.get("file"):
                    raise ProviderError("ACE-Step ha risposto senza file audio")
                return entry
            if row and row.get("status") == 2:
                raise ProviderError("generazione fallita lato ACE-Step")
            time.sleep(3)
        raise ProviderError("timeout in attesa di ACE-Step")

    @staticmethod
    def _download(client: httpx.Client, file_ref: str, dest: Path) -> None:
        url = file_ref if file_ref.startswith(("/", "http")) else f"v1/audio?path={file_ref}"
        with client.stream("GET", url.lstrip("/") if not url.startswith("http") else url, timeout=300) as r:
            if r.status_code >= 400:
                raise ProviderError(f"download audio fallito (HTTP {r.status_code})")
            with open(dest, "wb") as fh:
                for chunk in r.iter_bytes():
                    fh.write(chunk)
