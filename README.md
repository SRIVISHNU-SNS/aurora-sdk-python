<img src="docs/aurora.png" alt="Aurora" width="72">

# Aurora Python SDK

[![CI](https://github.com/aurorax-inc/aurora-sdk-python/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/aurorax-inc/aurora-sdk-python/actions/workflows/ci.yml?query=branch%3Amain) ![Python 3.10+](docs/python-version.png) [![License: Apache 2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](https://github.com/aurorax-inc/aurora-sdk-python/blob/main/LICENSE)

Python client for the Aurora REST API, with synchronous and asynchronous interfaces. Create requests, track their progress, and retrieve call results.

## Installation

Add the SDK to your project with uv:

```sh
uv add git+https://github.com/aurorax-inc/aurora-sdk-python.git
```

## Quick start

Set `AURORA_API_KEY` to your project key. List up to five requests:

```python
from aurorax_sdk import Aurora

with Aurora() as client:
    for request in client.list_requests(limit=5).requests:
        print(request.request_id, request.status)
```

## Documentation

- [SDK guide](docs/usage.md) — create requests, paginate results, handle errors, and configure retries.
- [Aurora API reference](https://sdk.aurorax.co/docs/api-reference/introduction) — endpoints, request bodies, and responses.
