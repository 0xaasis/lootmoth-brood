"""Outside services, reached through Sprites connectors.

Every call goes to the connector gateway inside the Sprite, so no
API key ever sits on the Sprite or in this repo. Each function is a
thin wrapper: the moths' own rules decide stamps, these only fetch,
file, remember and speak.
"""

import json
import os
import urllib.error
import urllib.request
import uuid

GATEWAY = "http://sprite.internal/v1/gateway"
BOX = GATEWAY + "/box/LpAdcbDdARrCLh4Hx9XQLg"
TAVILY = GATEWAY + "/tavily/eNUi8y-4A6gXhs_cT0sOTg"
PINECONE = GATEWAY + "/pinecone/00yG6pJ1qhkMAIw35XyEnw"
DEEPGRAM = GATEWAY + "/deepgram/C7TfEpwr8zX_FvBmzx4i7A"
INDEX = "lootmoth-scams"


class ConnectorError(Exception):
    pass


def _call(method, url, data=None, raw=None, ctype="application/json"):
    body = raw
    if body is None and data is not None:
        body = json.dumps(data).encode()
    req = urllib.request.Request(url, method=method, data=body,
                                 headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read()
    except urllib.error.HTTPError as err:
        raise ConnectorError("%s %s -> %d %s" % (
            method, url.rsplit("/", 2)[-2], err.code,
            err.read()[:300].decode("utf-8", "replace")))
    except OSError as err:
        # Provider name only: gateway addresses never go in logs.
        provider = url[len(GATEWAY) + 1:].split("/")[0] \
            if url.startswith(GATEWAY) else "connector"
        raise ConnectorError("%s unreachable: %s" % (provider, err))


def _json(method, url, data=None):
    _, _, body = _call(method, url, data=data)
    return json.loads(body)


# Tavily finds real offers on their official pages.
def tavily_search(query, max_results=5):
    out = _json("POST", TAVILY + "/search",
                {"query": query, "max_results": max_results})
    return out.get("results", [])


# Box keeps the proof. One small text file per stamp.
def box_entries(folder_id="0"):
    out = _json("GET", BOX + "/2.0/folders/%s/items?limit=1000"
                % folder_id)
    return out.get("entries", [])


def box_list(folder_id="0"):
    return {e["name"]: e["id"] for e in box_entries(folder_id)
            if e.get("type") == "file"}


def box_find_folder(name):
    for entry in box_entries("0"):
        if entry.get("type") == "folder" and entry["name"] == name:
            return entry["id"]
    return None


def _box_body(name, text, attrs):
    boundary = "----lootmoth" + uuid.uuid4().hex
    body = (
        "--%s\r\nContent-Disposition: form-data; name=\"attributes\"\r\n"
        "Content-Type: application/json\r\n\r\n%s\r\n"
        "--%s\r\nContent-Disposition: form-data; name=\"file\"; "
        "filename=\"%s\"\r\nContent-Type: text/plain\r\n\r\n%s\r\n"
        "--%s--\r\n" % (boundary, attrs, boundary, name, text, boundary)
    ).encode()
    return body, "multipart/form-data; boundary=" + boundary


def box_upload(name, text, existing_id=None):
    """Upload one proof file. Attributes part must come before file.

    A rerun uploads a new version of the same file, so the proof in
    Box always matches the stamp on the page.
    """
    if existing_id:
        body, ctype = _box_body(name, text, json.dumps({"name": name}))
        url = BOX + "/upload/files/%s/content" % existing_id
    else:
        attrs = json.dumps({"name": name, "parent": {"id": "0"}})
        body, ctype = _box_body(name, text, attrs)
        url = BOX + "/upload/files/content"
    _, _, resp = _call("POST", url, raw=body, ctype=ctype)
    entry = json.loads(resp)["entries"][0]
    return {"name": entry["name"], "id": entry["id"]}


# Pinecone is the brood's memory of scam lines it has already graded.
def pinecone_embed(texts, kind):
    out = _json("POST", PINECONE + "/embed", {
        "model": "multilingual-e5-large",
        "inputs": [{"text": t} for t in texts],
        "parameters": {"input_type": kind, "truncate": "END"},
    })
    return [d["values"] for d in out["data"]]


def pinecone_ensure_index():
    try:
        _json("GET", PINECONE + "/indexes/" + INDEX)
    except ConnectorError:
        _json("POST", PINECONE + "/indexes", {
            "name": INDEX, "dimension": 1024, "metric": "cosine",
            "spec": {"serverless": {"cloud": "aws", "region": "us-east-1"}},
        })


def pinecone_remember(patterns):
    """patterns: list of (id, line, kind). Stored as passage vectors."""
    pinecone_ensure_index()
    vectors = pinecone_embed([p[1] for p in patterns], "passage")
    _json("POST", PINECONE + "/indexes/" + INDEX + "/vectors/upsert", {
        "vectors": [{"id": pid, "values": vec,
                     "metadata": {"text": line, "kind": kind}}
                    for (pid, line, kind), vec in zip(patterns, vectors)],
    })
    return len(patterns)


def pinecone_recall(line):
    """Closest remembered scam line, or None. Returns (score, text, kind)."""
    vec = pinecone_embed([line], "query")[0]
    out = _json("POST", PINECONE + "/indexes/" + INDEX + "/query", {
        "vector": vec, "topK": 1, "includeMetadata": True,
        "filter": {"kind": {"$eq": "fee"}}})
    matches = out.get("matches") or []
    if not matches:
        return None
    top = matches[0]
    return top["score"], top["metadata"]["text"], top["metadata"]["kind"]


def pinecone_stats():
    return _json("POST",
                 PINECONE + "/indexes/" + INDEX + "/describe_index_stats", {})



# Deepgram gives the winner a voice. Returns mp3 bytes.
def deepgram_speak(text):
    _, ctype, body = _call(
        "POST", DEEPGRAM + "/v1/speak?model=aura-2-thalia-en",
        data={"text": text})
    if "audio" not in ctype:
        raise ConnectorError("deepgram returned " + ctype)
    return body

# Tavily re-reads a page we already stamped, so grading can check
# whether the exact proof line is still on it.
def tavily_extract(url):
    out = _json("POST", TAVILY + "/extract", {"urls": [url]})
    results = out.get("results") or []
    if not results:
        raise ConnectorError("tavily extract returned nothing for " + url)
    return results[0].get("raw_content") or results[0].get("content") or ""


# Box metadata: the same fields that are written inside each proof
# file, attached to the file itself. Needs a metadata template on
# the account. If the plan does not allow one, the error is
# returned to the caller and reported as-is, never faked. The file
# description carries the fields either way.
BOX_TEMPLATE = "lootmothProof"
BOX_FIELDS = ["stamp", "offerUrl", "exactLine", "timestampUtc",
              "moth", "gradedResult"]


def box_ensure_template():
    try:
        return _json("GET", BOX + "/2.0/metadata_templates/enterprise/"
                     + BOX_TEMPLATE + "/schema")
    except ConnectorError:
        pass
    return _json("POST", BOX + "/2.0/metadata_templates/schema", {
        "scope": "enterprise",
        "templateKey": BOX_TEMPLATE,
        "displayName": "LootMoth proof",
        "fields": [{"type": "string", "key": k, "displayName": k}
                   for k in BOX_FIELDS],
    })


def box_set_metadata(file_id, fields):
    """Attach proof fields to a Box file. Returns how it went."""
    try:
        box_ensure_template()
        _json("POST", BOX + "/2.0/files/%s/metadata/enterprise/%s"
              % (file_id, BOX_TEMPLATE), fields)
        return {"metadata": "attached", "template": BOX_TEMPLATE}
    except ConnectorError as err:
        return {"metadata": "unavailable", "error": str(err)[:240]}


def box_set_description(file_id, text):
    try:
        _json("PUT", BOX + "/2.0/files/" + file_id,
              {"description": text[:1000]})
        return True
    except ConnectorError:
        return False


# Box AI, asked honestly. On a plan without it this returns the
# error Box gives, and the page says so.
def box_ai_ask(file_id, question):
    out = _json("POST", BOX + "/2.0/ai/ask", {
        "mode": "single_item_qa",
        "prompt": question,
        "items": [{"id": file_id, "type": "file"}],
    })
    return out.get("answer") or json.dumps(out)[:400]


def box_download(file_id):
    _, _, body = _call("GET", BOX + "/2.0/files/%s/content" % file_id)
    return body.decode("utf-8", "replace")


def box_versions(file_id):
    """Version history, or the honest error. Free plan says upgrade."""
    try:
        out = _json("GET", BOX + "/2.0/files/%s/versions" % file_id)
        return {"available": True,
                "versions": len(out.get("entries", []))}
    except ConnectorError as err:
        return {"available": False, "error": str(err)[:220]}


# Model gateway: Cloudflare Workers AI through a Custom API connector.
# The connector ID is set in the Sprite environment, never in this
# repo: MODEL_CONNECTOR_ID names the connector, MODEL_PROVIDER
# names its gateway prefix (custom_api unless set otherwise), and
# MODEL_NAME names the model to ask for. Until MODEL_CONNECTOR_ID
# is set, model_chat raises ModelUnavailable and no model run is
# claimed anywhere. The key stays in the connector either way.
class ModelUnavailable(Exception):
    pass


def model_config():
    return {
        "connector_id": os.environ.get("MODEL_CONNECTOR_ID", ""),
        "provider": os.environ.get("MODEL_PROVIDER", "custom_api"),
        "model": os.environ.get("MODEL_NAME", ""),
    }


def model_chat(messages, tools=None, response_format=None,
               temperature=None):
    """One OpenAI-compatible chat completion through the gateway.

    POSTs to /chat/completions on the configured model connector
    and returns the parsed response. Raises ModelUnavailable with
    a clear reason when the connector is not configured yet.
    response_format carries a JSON schema when the caller wants
    schema-shaped output instead of tool calls.
    """
    cfg = model_config()
    if not cfg["connector_id"]:
        raise ModelUnavailable(
            "model connector not configured: MODEL_CONNECTOR_ID is "
            "not set, so no model run has happened")
    payload = {"messages": messages}
    if cfg["model"]:
        payload["model"] = cfg["model"]
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    if response_format:
        payload["response_format"] = response_format
    if temperature is not None:
        payload["temperature"] = temperature
    url = "%s/%s/%s/chat/completions" % (
        GATEWAY, cfg["provider"], cfg["connector_id"])
    return _json("POST", url, payload)
