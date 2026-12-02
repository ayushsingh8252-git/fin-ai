"""Shared rate limiter for LLM/compute-calling endpoints — every such route
was previously unbounded, meaning a scripted client loop could run up real
Groq/Gemini/Sarvam/Tavily cost with no ceiling. Keyed by client IP (not by
user) so it also covers the intentionally-public, unauthenticated routes
(query.py's /query, audio.py's /transcribe + /tts, the Students page and the
mock interview) that anonymous visitors can reach.

Client IP: in production every request arrives through policy-nginx, so the
TCP peer is nginx's Docker-network address and a plain get_remote_address
would put every visitor into ONE shared bucket. nginx sets X-Real-IP to the
real client address; it is trusted only when the direct peer is a private
address (i.e. our own proxy on the internal network). A request that reaches
the backend's published port directly from the internet has a public peer
address, so it can't spoof X-Real-IP to dodge its own limit.
"""
import ipaddress

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request


def client_ip(request: Request) -> str:
    peer = get_remote_address(request)
    try:
        trusted_proxy = not ipaddress.ip_address(peer).is_global
    except ValueError:
        trusted_proxy = False
    if trusted_proxy:
        forwarded = (request.headers.get("x-real-ip") or "").strip()
        if forwarded:
            try:
                ipaddress.ip_address(forwarded)
                return forwarded
            except ValueError:
                pass
    return peer


limiter = Limiter(key_func=client_ip)
