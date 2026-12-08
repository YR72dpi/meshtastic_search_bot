# Architecture and operation

This document describes the internal workings of the Meshtastic Search Bot, with a focus on the business logic, the pipeline architecture and the Vireonix → Ollama fallback mechanism.

It is the technical version of the project: algorithms, components, data flows and technologies used.

## 1. Overview

The bot receives text messages on a dedicated Meshtastic channel, interprets the commands, fetches external data (SearXNG, OpenStreetMap, Géorisques), then returns a short answer tailored for the LoRa network.

The main components are:

- Meshtastic: message receiving / sending
- Python bot: application logic
- SearXNG: web search
- OpenStreetMap / Nominatim: geolocation
- LLM router: single entry point for all text generation
- Ollama: local fallback
- Vireonix: preferred provider, if available

## 2. Technical stack

```text
Application layer
├── Python 3
├── Meshtastic TCP interface
├── requests
├── Docker Compose
├── prompt templates (Markdown)
└── custom command parsing

External services
├── Vireonix (preferred LLM provider, OpenAI-compatible API)
├── Ollama (local fallback LLM)
├── SearXNG (web search JSON API)
├── OpenStreetMap / Nominatim (geocoding and reverse geocoding)
├── Géorisques API (French risk lookup)
└── Meshtastic radio network
```

Responsibilities are separated:

- `bot.py`: command orchestration
- `tool/llm.py`: LLM abstraction layer
- `tool/llm_providers/*.py`: provider clients
- `tool/*.py`: external service integrations
- `prompt/*.md`: prompt templates

## 3. The LLM layer

The single entry point is:

- `tool/llm.py`

The `call_llm(prompt)` function centralizes all LLM calls in the project.

The flow is as follows:

1. The bot calls `call_llm(...)`
2. The router tries Vireonix first
3. If Vireonix fails (network error, timeout, `429`, `5xx`, empty or invalid response), the router retries once or twice depending on the retry logic
4. If it keeps failing, the router falls back to Ollama
5. If Ollama works, the answer is returned
6. If both providers fail, an explicit error propagates back to the caller

The goal is to avoid duplicating the fallback logic in every function of the project.

### Relevant files

```text
tool/
├── llm.py                  # public global router
├── llm_providers/
│   ├── __init__.py         # imports and orchestration
│   ├── vireonix.py         # Vireonix client
│   └── ollama.py           # Ollama client
```

### LLM decision diagram

```mermaid
flowchart TD
    A["Call call_llm(prompt)"] --> B{"Vireonix configured?"}
    B -->|No| C["Try Ollama"]
    B -->|Yes| D["Attempt Vireonix"]
    D --> E{"Valid response?"}
    E -->|Yes| F["Return response"]
    E -->|No| G{"Retryable error? 429 / 5xx"}
    G -->|Yes| H["Retry Vireonix"]
    G -->|No| C
    H --> I{"2nd attempt successful?"}
    I -->|Yes| F
    I -->|No| C
    C --> J{"Ollama responds?"}
    J -->|Yes| K["Return Ollama response"]
    J -->|No| L["Final error: no provider available"]
```

## 4. Why this design?

The code was structured so that the business-logic functions do not need to know which LLM is being used.

For example, a module that synthesizes an answer or extracts a place name does not need to write:

- `call_ollama(...)`
- or `call_vireonix(...)`

It simply calls:

- `call_llm(prompt)`

This keeps:

- a single fallback logic
- a central control point for logging and diagnostics
- consistent behavior across the whole application

## 4. The exact fallback behavior

The fallback logic is:

```python
for provider in ["vireonix", "ollama"]:
    try:
        response = call_provider(provider, prompt)
        if response is valid:
            return response
    except Exception:
        log failure
        continue

raise RuntimeError("All LLM providers failed")
```

### Cases considered a "failure"

The router considers a response invalid when it is:

- empty
- `None`
- `"none"`, `"null"`, etc.
- not usable by the code

On the Vireonix side, the client also applies a retry logic for errors of type:

- `429`
- `500`, `502`, `503`, `504`
- `error.type` matching `rate_limit_exceeded`, `server_error`, `internal_error`

In practice, the rule is:

- 2 attempts maximum for Vireonix
- very short exponential backoff
- then fall back to Ollama

## 5. Commands that use the LLM

The bot functions that go through the router are typically:

- `extract_place_name(...)`
- `build_search_query(...)`
- `generate_answer(...)`
- `translate(...)`

They all use the same method: `call_llm(...)`.

This guarantees that a provider failure does not break the whole bot flow.

## 6. Web search flow

For `/search` or for a free-form request:

1. the bot receives a text message
2. the LLM router rephrases the query or generates a synthetic answer as needed
3. SearXNG fetches the web results
4. the bot builds a concise answer for Meshtastic

### Example sequence

```text
Meshtastic message
    ↓
Bot receives text
    ↓
call_llm(prompt)
    ↓
Vireonix ? -> retry / fallback
    ↓
Ollama if needed
    ↓
SearXNG query / answer generation
    ↓
Meshtastic reply
```

## 7. `/osm` flow

For `/osm`, the bot:

1. looks up a place via OpenStreetMap / Nominatim
2. if needed, runs a web search to find the correct place name
3. calls the LLM to extract the actual proper name from the SearXNG results
4. runs a more precise OSM search again
5. formats the result with name, address and coordinates

The LLM is therefore used here to clean up a place search, not to format the final address.

## 8. `/gps` flow

`/gps` does not depend on the LLM:

- the bot reads the node's GPS position
- calls Nominatim for reverse geocoding
- returns `Long`, `Lat` and, if available, the address

## 9. Error handling

The project is deliberately tolerant of external failures:

- if the primary provider is slow, it falls back
- if the response is invalid, it falls back
- if both fail, the bot returns a degraded message instead of crashing completely

This is particularly important for a system that must stay robust on a LoRa radio network, where reliability and fault tolerance matter more than a "perfect" generation on the first try.

## 10. Summary

The system is built around a simple principle:

- the bot never calls LLMs directly from business-logic code
- it calls a single router
- this router automatically picks the best available backend
- Vireonix is the preferred provider
- Ollama is the reliable local fallback

This is the right trade-off to keep a system useful even when an external service goes down.
