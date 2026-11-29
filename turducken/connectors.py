"""Connectors to every sponsor service.

Three ways to reach a service, tried in this order:

1. **Sprites gateway** (the intended way). When Turducken runs inside a Sprite,
   it calls ``https://api.sprites.dev/v1/gateway/<provider>/<connection_id>/<path>``
   with *no credentials at all*; the gateway injects them. Connections are
   discovered automatically via ``GET /v1/gateway/list``.
2. **Direct** with an API key from the environment (for running on a laptop).
3. **Offline** stand-ins, so a rehearsal never breaks. Offline mode is always
   announced on the dashboard; it is never presented as a live call.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

GATEWAY = os.environ.get("SPRITES_GATEWAY", "https://api.sprites.dev/v1/gateway")

SERVICES = ["anthropic", "ollama", "openrouter", "typesafe", "pinecone", "apify", "box", "github"]

DIRECT = {
    "anthropic": ("https://api.anthropic.com", "ANTHROPIC_API_KEY", "x-api-key", ""),
    "ollama": ("https://ollama.com", "OLLAMA_API_KEY", "Authorization", "Bearer "),
    "openrouter": ("https://openrouter.ai/api", "OPENROUTER_API_KEY", "Authorization", "Bearer "),
    "typesafe": ("https://api.typesafe.ai", "TYPESAFE_API_KEY", "Authorization", "Bearer "),
    "pinecone": ("https://api.pinecone.io", "PINECONE_API_KEY", "Api-Key", ""),
    "apify": ("https://api.apify.com", "APIFY_TOKEN", "Authorization", "Bearer "),
    "box": ("https://api.box.com", "BOX_TOKEN", "Authorization", "Bearer "),
    "github": ("https://api.github.com", "GITHUB_TOKEN", "Authorization", "Bearer "),
}


@dataclass
class Route:
    service: str
    mode: str  # gateway | direct | offline
    base: str = ""
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def live(self) -> bool:
        return self.mode != "offline"


def _walk(obj: Any):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def discover_gateway(timeout: float = 8.0) -> dict[str, str]:
    """Ask the Sprites gateway which connectors this Sprite may use."""
    found: dict[str, str] = {}
    try:
        r = httpx.get(f"{GATEWAY}/list", timeout=timeout)
        if r.status_code != 200:
            return found
        data = r.json()
    except Exception:
        return found
    for d in _walk(data):
        text = " ".join(str(d.get(k, "")) for k in ("provider", "type", "slug", "name", "kind")).lower()
        base = d.get("base_url") or d.get("baseUrl") or d.get("url") or d.get("gateway_url")
        conn = d.get("connection_id") or d.get("id")
        for svc in SERVICES:
            if svc in text and svc not in found:
                if isinstance(base, str) and base.startswith("http"):
                    found[svc] = base.rstrip("/")
                elif conn:
                    prov = d.get("provider") or svc
                    found[svc] = f"{GATEWAY}/{prov}/{conn}"
    return found


def resolve_routes(force_offline: bool = False) -> dict[str, Route]:
    routes: dict[str, Route] = {}
    gw = {} if force_offline else discover_gateway()
    for svc in SERVICES:
        override = os.environ.get(f"TURDUCKEN_URL_{svc.upper()}")
        base, keyvar, hdr, prefix = DIRECT[svc]
        key = os.environ.get(keyvar)
        if force_offline:
            routes[svc] = Route(svc, "offline")
        elif override:
            h = {hdr: prefix + key} if key else {}
            routes[svc] = Route(svc, "gateway" if not key else "direct", override.rstrip("/"), h)
        elif svc in gw:
            routes[svc] = Route(svc, "gateway", gw[svc])
        elif key:
            routes[svc] = Route(svc, "direct", base, {hdr: prefix + key})
        else:
            routes[svc] = Route(svc, "offline")
    return routes


class Http:
    def __init__(self, route: Route):
        self.route = route
        self.c = httpx.Client(timeout=httpx.Timeout(180, connect=15))

    def req(self, method: str, path: str, **kw) -> httpx.Response:
        h = {**self.route.headers, **kw.pop("headers", {})}
        url = path if path.startswith("http") else f"{self.route.base}{path}"
        r = self.c.request(method, url, headers=h, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"{self.route.service} {method} {path} -> {r.status_code}: {r.text[:300]}")
        return r


# ---------------------------------------------------------------- LLMs -----

class LLM:
    """Chat completion across Anthropic, Ollama Cloud and OpenRouter."""

    def __init__(self, routes: dict[str, Route]):
        self.routes = routes
        self._http = {s: Http(r) for s, r in routes.items() if r.live}

    def available(self, provider: str) -> bool:
        return provider in self._http

    def chat(self, provider: str, model: str, system: str, user: str,
             temperature: float = 0.4, max_tokens: int = 6000) -> str:
        if provider == "anthropic" and "anthropic" in self._http:
            r = self._http["anthropic"].req("POST", "/v1/messages", headers={"anthropic-version": "2023-06-01"}, json={
                "model": model, "max_tokens": max_tokens,
                "system": system, "messages": [{"role": "user", "content": user}]})
            return "".join(b.get("text", "") for b in r.json().get("content", []))
        if provider == "ollama" and "ollama" in self._http:
            r = self._http["ollama"].req("POST", "/api/chat", json={
                "model": model, "stream": False, "options": {"temperature": temperature},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            return r.json()["message"]["content"]
        if "openrouter" in self._http:  # universal fallback
            r = self._http["openrouter"].req("POST", "/v1/chat/completions", json={
                "model": model if "/" in model else f"anthropic/{model}", "temperature": temperature,
                "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            return r.json()["choices"][0]["message"]["content"]
        raise LookupError(f"no live route for {provider}")


# ------------------------------------------------------------ TypeSafe -----

class Grandpa:
    """TypeSafe AI's Jev (a System One decision model) as the family judge.

    Jev returns typed decisions (yes/no, choice, score) with calibrated
    probabilities, so it is a natural judge: it never writes an essay, it rules.
    """

    def __init__(self, route: Route, model: str | None = None):
        # Jev on TypeSafe's API, or any System One model (e.g. Ollama's local tev1:0.8b)
        self.route, self.model = route, model or os.environ.get("TURDUCKEN_JEV_MODEL", "jev-latest")
        self.http = Http(route) if route.live else None

    def decide(self, state: Any, questions: dict[str, dict]) -> dict[str, dict]:
        if not self.http:
            return self._offline(state, questions)
        try:
            r = self.http.req("POST", "/v1/systemone", json={
                "model": self.model, "state": state, "questions": self._spec(questions)})
            return self._normalise(r.json().get("answers", {}), questions)
        except Exception as e:
            out = self._offline(state, questions)
            out["_error"] = {"value": str(e)[:200]}
            return out

    @staticmethod
    def _spec(questions: dict[str, dict]) -> dict[str, dict]:
        """Our questions -> the System One schema (noul / choice / score)."""
        out = {}
        for k, q in questions.items():
            t = q["type"]
            if t in ("boolean", "noul"):
                d = {"type": "noul", "instructions": q["instructions"]}
                if q.get("criteria"):
                    d["criteria"] = q["criteria"]
            elif t == "choice":
                d = {"type": "choice", "instructions": q["instructions"],
                     "criteria": q.get("criteria") or {o: None for o in q.get("options", [])}}
            else:
                d = {"type": "score", "instructions": q["instructions"],
                     "criteria": q.get("criteria") or ["very poor", "poor", "okay", "good", "excellent"]}
            out[k] = d
        return out

    @staticmethod
    def _normalise(answers: dict, questions: dict) -> dict[str, dict]:
        out = {}
        for k, q in questions.items():
            a = answers.get(k, {}) or {}
            t = q["type"]
            if t in ("boolean", "noul"):
                p = a.get("noul", a.get("probability", a.get("value")))
                if isinstance(p, bool):
                    p = 1.0 if p else 0.0
                p = float(p if p is not None else 0.5)
                out[k] = {"value": p >= 0.5, "p": p}
            elif t == "choice":
                dist = a.get("probabilities") or a.get("distribution") or a.get("scores")
                val = a.get("choice") or a.get("value")
                if isinstance(dist, dict) and dist:
                    val = val or max(dist, key=lambda x: float(dist[x]))
                    p = float(dist.get(val, max(dist.values())))
                else:
                    p = float(a.get("confidence", a.get("probability", 0.5)))
                out[k] = {"value": val, "p": p}
            else:
                levels = len(q.get("criteria") or ["", "", "", "", ""])
                v = float(a.get("score", a.get("value", (levels - 1) / 2)))
                out[k] = {"value": v / max(levels - 1, 1), "p": float(a.get("confidence", 0.5))}
        return out

    @staticmethod
    def _offline(state: Any, questions: dict) -> dict[str, dict]:
        """Transparent heuristics so rehearsals work without a key."""
        s = json.dumps(state) if not isinstance(state, str) else state
        out = {}
        for k, q in questions.items():
            if q["type"] in ("boolean", "noul"):
                hard = bool(re.search(r"if\s+\w+\s*==\s*\d{3,}|return\s+\d{4,}|EXPECTED|special.?case", s))
                out[k] = {"value": hard, "p": 0.9 if hard else 0.1}
            elif q["type"] == "choice":
                opts = list(q.get("criteria") or q.get("options") or ["a"])
                out[k] = {"value": opts[0], "p": 0.5}
            else:
                lines = s.count("\\n") + 1
                out[k] = {"value": max(0.3, min(0.95, 1.1 - lines / 400)), "p": 0.4}
        return out


# ------------------------------------------------------------ Pinecone -----

def _hash_embed(text: str, dim: int = 256) -> list[float]:
    v = [0.0] * dim
    toks = re.findall(r"[a-z_]+", text.lower())
    for a, b in zip(toks, toks[1:] + [""]):
        for tok in (a, f"{a} {b}"):
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            v[h % dim] += 1.0 if (h >> 9) & 1 else -1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class FamilyMemory:
    """Pinecone as the family's long-term memory.

    * Every finished dinner upserts: task embedding -> which relative won,
      per-relative win/loss counts. Next dinner queries similar past tasks to
      seed the bandit priors, so compute flows to relatives who win this
      *kind* of task.
    * Patch embeddings detect near-duplicate universes ("same person").
    """

    def __init__(self, route: Route, local_path: Path):
        self.route = route
        self.http = Http(route) if route.live else None
        self.index_host = os.environ.get("TURDUCKEN_URL_PINECONE_INDEX") or os.environ.get("PINECONE_INDEX_HOST")
        if self.index_host and not self.index_host.startswith("http"):
            self.index_host = "https://" + self.index_host
        self.namespace = "turducken"
        # the index lives on its own host; the gateway covers api.pinecone.io (embeddings),
        # so index reads/writes use the key from the environment if one is set
        k = os.environ.get("PINECONE_API_KEY")
        self.index_headers = {"X-Pinecone-API-Version": "2025-04", **({"Api-Key": k} if k else {})}
        self.local_path = local_path
        self.local: list[dict] = json.loads(local_path.read_text()) if local_path.exists() else []
        self.embed_mode = "offline"
        self.field = os.environ.get("TURDUCKEN_PINECONE_FIELD", "chunk_text")
        self.doc_headers = {**self.index_headers, "X-Pinecone-API-Version": "2026-07"}
        self.last_error = ""

    # Pinecone 2026-07 indexes with a document schema use the documents API.
    def _doc_upsert(self, rid: str, text: str, record: dict) -> None:
        url = f"{self.index_host}/namespaces/{self.namespace}/documents/upsert"
        try:
            self.http.req("POST", url, headers=self.doc_headers, json={"documents": [
                {"_id": rid, self.field: text[:4000], "record": json.dumps(record)}]})
        except Exception:  # schema may reject undeclared fields: pack the record into the text
            self.http.req("POST", url, headers=self.doc_headers, json={"documents": [
                {"_id": rid, self.field: text[:3000] + "\n@@REC@@" + json.dumps(record)}]})

    def _doc_search(self, text: str, k: int) -> list[dict]:
        url = f"{self.index_host}/namespaces/{self.namespace}/documents/search"
        last = None
        for kind in ("embed", "text"):
            try:
                r = self.http.req("POST", url, headers=self.doc_headers, json={
                    "top_k": k, "include_fields": ["*"],
                    "score_by": [{"type": kind, "fields": [self.field], "query": text[:2000]}]})
                break
            except Exception as e:
                last = e
                if "amespace" in str(e) and "404" in str(e):
                    return []
        else:
            raise last
        j = r.json()
        items = (j.get("matches") or j.get("documents") or j.get("hits")
                 or (j.get("result") or {}).get("hits") or [])
        out = []
        for h in items:
            doc = {**h, **(h.get("fields") or {}), **(h.get("document") or {})}
            rec = doc.get("record")
            body = str(doc.get(self.field, ""))
            if not rec and "@@REC@@" in body:
                rec = body.split("@@REC@@", 1)[1]
            try:
                rec = json.loads(rec) if isinstance(rec, str) else (rec or {})
            except Exception:
                rec = {}
            out.append({"score": h.get("_score", h.get("score", 0.0)), **rec})
        return out

    def embed(self, texts: list[str], kind: str = "passage") -> list[list[float]]:
        if self.http:
            try:
                r = self.http.req("POST", "/embed", headers={"X-Pinecone-API-Version": "2025-04"}, json={
                    "model": "multilingual-e5-large", "inputs": [{"text": t[:4000]} for t in texts],
                    "parameters": {"input_type": kind, "truncate": "END"}})
                self.embed_mode = "pinecone"
                return [d["values"] for d in r.json()["data"]]
            except Exception:
                pass
        self.embed_mode = "offline"
        return [_hash_embed(t) for t in texts]

    def remember(self, task_text: str, record: dict) -> str:
        rid = hashlib.sha1((task_text + json.dumps(record, sort_keys=True)).encode()).hexdigest()[:16]
        where = "local"
        if self.http and self.index_host:
            try:  # 0) document-schema index (Pinecone API 2026-07)
                self._doc_upsert(rid, task_text, record)
                where = "pinecone"
            except Exception as e:
                self.last_error = str(e)
        if where == "local" and self.http and self.index_host:
            # 1) integrated index: Pinecone embeds the text itself
            try:
                line = json.dumps({"_id": rid, "chunk_text": task_text[:4000], "title": record.get("task", ""),
                                   "record": json.dumps(record)})
                self.http.req("POST", f"{self.index_host}/records/namespaces/{self.namespace}/upsert",
                              headers={**self.index_headers, "Content-Type": "application/x-ndjson"},
                              content=line + "\n")
                where = "pinecone"
            except Exception:
                # 2) classic index: we embed, then upsert vectors
                try:
                    vec = self.embed([task_text])[0]
                    if self.embed_mode == "pinecone":
                        self.http.req("POST", f"{self.index_host}/vectors/upsert", headers=self.index_headers,
                                      json={"namespace": self.namespace,
                                            "vectors": [{"id": rid, "values": vec, "metadata": {"record": json.dumps(record)}}]})
                        where = "pinecone"
                except Exception:
                    pass
        self.local.append({"id": rid, "vec": _hash_embed(task_text), "record": record})
        self.local_path.parent.mkdir(parents=True, exist_ok=True)
        self.local_path.write_text(json.dumps(self.local))
        return where

    def recall(self, task_text: str, k: int = 5) -> tuple[list[dict], str]:
        if self.http and self.index_host:
            try:  # document-schema index (Pinecone API 2026-07)
                return self._doc_search(task_text, k), "pinecone"
            except Exception as e:
                self.last_error = str(e)
            try:  # integrated index search
                r = self.http.req("POST", f"{self.index_host}/records/namespaces/{self.namespace}/search",
                                  headers=self.index_headers,
                                  json={"query": {"inputs": {"text": task_text[:4000]}, "top_k": k}, "fields": ["record"]})
                hits = r.json().get("result", {}).get("hits", [])
                return [{"score": h.get("_score", 0.0), **json.loads(h.get("fields", {}).get("record", "{}"))}
                        for h in hits], "pinecone"
            except Exception as e:
                if "404" in str(e) and "amespace" in str(e):
                    return [], "pinecone"  # fresh index: nothing remembered yet
                self.last_error = (self.last_error + " | " + str(e)).strip(" |")
            try:  # classic index query
                vec = self.embed([task_text], "query")[0]
                if self.embed_mode == "pinecone":
                    r = self.http.req("POST", f"{self.index_host}/query", headers=self.index_headers,
                                      json={"namespace": self.namespace, "vector": vec, "topK": k, "includeMetadata": True})
                    hits = [{"score": m["score"], **json.loads(m["metadata"]["record"])} for m in r.json().get("matches", [])]
                    return hits, "pinecone"
            except Exception as e:
                self.last_error = (getattr(self, "last_error", "") + " | " + str(e)).strip(" |")
        q = _hash_embed(task_text)
        scored = sorted(({"score": cosine(q, e["vec"]), **e["record"]} for e in self.local),
                        key=lambda x: -x["score"])
        return scored[:k], "local"


# --------------------------------------------------------------- Apify -----

class Researcher:
    """Apify Actors give the Cousin Who Googles real web context."""

    ACTOR = os.environ.get("TURDUCKEN_APIFY_ACTOR", "apify~rag-web-browser")

    def __init__(self, route: Route):
        self.http = Http(route) if route.live else None
        tok = os.environ.get("APIFY_TOKEN")
        self.direct = (Http(Route("apify", "direct", "https://api.apify.com",
                                  {"Authorization": "Bearer " + tok}))
                       if tok and route.mode != "direct" else None)

    last_error = ""

    def research(self, query: str, offline_docs: str = "") -> tuple[str, str]:
        if not self.http:
            return offline_docs, "offline"
        res = self._research(self.http, query)
        if res is None and self.direct:
            gw_err = self.last_error
            res = self._research(self.direct, query)
            if res is None:
                self.last_error = gw_err + " || direct: " + self.last_error
        return (res, "apify") if res else (offline_docs, "offline")

    def _research(self, http, query: str):
        body = {"query": query, "maxResults": 3}
        errors = []

        def text_of(items):
            if isinstance(items, dict):
                items = items.get("items") or items.get("data") or []
            return "\n\n".join((i.get("markdown") or i.get("text") or "")[:3000]
                                for i in items if isinstance(i, dict))

        for v in ("/v2", ""):
            # 1) one-shot synchronous run
            try:
                r = http.req("POST", f"{v}/acts/{self.ACTOR}/run-sync-get-dataset-items",
                                  params={"timeout": 90}, json=body)
                t = text_of(r.json())
                if t.strip():
                    return t[:9000]
                errors.append("sync run returned no text")
            except Exception as e:
                errors.append(str(e)[:160])
            # 2) start a run, wait for it, then read its dataset
            try:
                r = http.req("POST", f"{v}/acts/{self.ACTOR}/runs",
                                  params={"waitForFinish": 60}, json=body)
                run = r.json().get("data", {})
                ds = run.get("defaultDatasetId")
                for _ in range(6):
                    if run.get("status") in ("SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"):
                        break
                    run = http.req("GET", f"{v}/actor-runs/{run['id']}",
                                        params={"waitForFinish": 30}).json().get("data", {})
                if ds:
                    items = http.req("GET", f"{v}/datasets/{ds}/items",
                                          params={"format": "json", "clean": 1}).json()
                    t = text_of(items)
                    if t.strip():
                        return t[:9000]
                errors.append(f"async run {run.get('status')} with no text")
            except Exception as e:
                errors.append(str(e)[:160])
        self.last_error = " || ".join(errors)
        return None


# ----------------------------------------------------------------- Box -----

class Archive:
    """Box is the family photo album: every dinner's report is filed there."""

    def __init__(self, route: Route, local_dir: Path):
        self.http = Http(route) if route.live else None
        self.local_dir = local_dir
        self.folder = os.environ.get("TURDUCKEN_BOX_FOLDER", "0")
        self.upload_base = os.environ.get("TURDUCKEN_URL_BOX_UPLOAD")

    def file(self, name: str, content: bytes) -> str:
        self.local_dir.mkdir(parents=True, exist_ok=True)
        (self.local_dir / name).write_bytes(content)
        if not self.http:
            return f"local:{self.local_dir / name}"
        attrs = json.dumps({"name": name, "parent": {"id": self.folder}})
        for url in filter(None, [self.upload_base and f"{self.upload_base}/api/2.0/files/content",
                                 "/2.0/files/content", "https://upload.box.com/api/2.0/files/content"]):
            try:
                r = self.http.req("POST", url, files={"attributes": (None, attrs), "file": (name, content)})
                e = r.json()["entries"][0]
                return f"https://app.box.com/file/{e['id']}"
            except Exception:
                continue
        return f"local:{self.local_dir / name}"


# -------------------------------------------------------------- GitHub -----

class GitHub:
    def __init__(self, route: Route, local_dir: Path):
        self.http = Http(route) if route.live else None
        self.local_dir = local_dir

    def open_pr(self, repo: str, base: str, branch: str, files: dict[str, str | None],
                title: str, body: str) -> str:
        import base64
        if not self.http or not repo:
            self.local_dir.mkdir(parents=True, exist_ok=True)
            p = self.local_dir / f"{branch.replace('/', '_')}.md"
            p.write_text(f"# {title}\n\n{body}\n")
            return f"local:{p}"
        sha = self.http.req("GET", f"/repos/{repo}/git/ref/heads/{base}").json()["object"]["sha"]
        self.http.req("POST", f"/repos/{repo}/git/refs", json={"ref": f"refs/heads/{branch}", "sha": sha})
        for path, content in files.items():
            cur = None
            try:
                cur = self.http.req("GET", f"/repos/{repo}/contents/{path}", params={"ref": branch}).json().get("sha")
            except Exception:
                pass
            if content is None:
                if cur:
                    self.http.req("DELETE", f"/repos/{repo}/contents/{path}",
                                  json={"message": f"turducken: remove {path}", "sha": cur, "branch": branch})
                continue
            payload = {"message": f"turducken: update {path}", "branch": branch,
                       "content": base64.b64encode(content.encode()).decode()}
            if cur:
                payload["sha"] = cur
            self.http.req("PUT", f"/repos/{repo}/contents/{path}", json=payload)
        pr = self.http.req("POST", f"/repos/{repo}/pulls",
                           json={"title": title, "head": branch, "base": base, "body": body}).json()
        return pr["html_url"]


@dataclass
class Kitchen:
    """All connectors, wired once per run."""
    routes: dict[str, Route]
    llm: LLM
    grandpa: Grandpa
    memory: FamilyMemory
    research: Researcher
    archive: Archive
    github: GitHub

    @classmethod
    def build(cls, workdir: Path, offline: bool = False) -> "Kitchen":
        routes = resolve_routes(force_offline=offline)
        return cls(routes, LLM(routes), Grandpa(routes["typesafe"]),
                   FamilyMemory(routes["pinecone"], workdir / "memory.json"),
                   Researcher(routes["apify"]), Archive(routes["box"], workdir / "archive"),
                   GitHub(routes["github"], workdir / "prs"))

    def status(self) -> dict[str, str]:
        return {s: r.mode for s, r in self.routes.items()}
