#
# Copyright (c) 2026 The Good Penguin Ltd
#
# SPDX-License-Identifier: MIT
#
# Upload files to a Galapagos endpoint

import http.client
import json
import socket
import urllib.request
import urllib.error
import uuid

MAX_MESSAGE_LENGTH = 500


def _encode_multipart(fields, files):
    boundary = uuid.uuid4().hex
    body = bytearray()

    for name, value in fields.items():
        if value is None:
            continue
        body += (
            f'--{boundary}\r\n'
            f'Content-Disposition: form-data; name="{name}"\r\n'
            f'\r\n'
            f'{value}\r\n'
        ).encode()

    for name, (filename, content) in files.items():
        body += (
            f'--{boundary}\r\n'
            f'Content-Disposition: form-data; name="{name}"; '
            f'filename="{filename}"\r\n'
            f'Content-Type: application/octet-stream\r\n'
            f'\r\n'
        ).encode()
        body += content
        body += b'\r\n'

    body += f'--{boundary}--\r\n'.encode()
    return f'multipart/form-data; boundary={boundary}', bytes(body)


def _extract_server_message(raw):
    raw = raw.strip()
    try:
        message = json.loads(raw).get("message")
    except (ValueError, AttributeError):
        message = None
    if message:
        return str(message)
    # Not the JSON we expect, for example an HTML error page from a proxy
    if len(raw) > MAX_MESSAGE_LENGTH:
        raw = raw[:MAX_MESSAGE_LENGTH] + "..."
    return raw or "(empty response)"


def upload(url, product_key, fields, files, timeout=120):
    """POST form fields and files ({name: (filename, bytes)}) to a
    Galapagos endpoint. Returns (ok, message). This function does not
    raise an exception for a network or server failure."""
    content_type, body = _encode_multipart(fields, files)

    request = urllib.request.Request(url, data=body, method="POST")
    request.add_header("Product-Key", product_key)
    request.add_header("Content-Type", content_type)

    timed_out = f"Upload to {url} timed out after {timeout}s"
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode(errors="replace")
            return True, _extract_server_message(raw)
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        message = _extract_server_message(raw)
        return False, f"Galapagos rejected the upload ({e.code} {e.reason}): {message}"
    except urllib.error.URLError as e:
        if isinstance(e.reason, socket.timeout):
            return False, timed_out
        return False, f"Could not reach Galapagos at {url}: {e.reason}"
    except socket.timeout:
        return False, timed_out
    except (http.client.HTTPException, OSError) as e:
        return False, f"Connection to {url} failed: {e!r}"


def send(d, what, endpoint, product_key, fields, paths):
    """Upload the files in paths ({name: path}) to a Galapagos endpoint """
    import os
    import bb

    files = {}
    for name, path in paths.items():
        try:
            with open(path, "rb") as f:
                files[name] = (os.path.basename(path), f.read())
        except OSError as e:
            bb.warn(f"Galapagos {what} upload failed: could not read {path}: {e.strerror}")
            return False

    url = d.getVar("GALAPAGOS_URL").rstrip("/") + endpoint
    bb.plain(f"Uploading {' and '.join(paths.values())} to Galapagos")
    ok, message = upload(url, product_key, fields, files)
    if not ok:
        bb.warn(f"Galapagos {what} upload failed: {message}")
        return False
    bb.plain(f"Galapagos: {message}")
    return True
