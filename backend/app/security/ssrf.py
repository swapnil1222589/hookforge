"""SSRF validation and DNS-rebinding protection for outgoing webhook deliveries."""

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlparse

BLOCKED_NETWORKS = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),  # CGNAT
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),  # Link-local / cloud metadata
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),
    ipaddress.ip_network("240.0.0.0/4"),
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("::ffff:0:0/96"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("ff00::/8"),
)

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata.goog",
    "169.254.169.254",
}


class SSRFProtectionError(Exception):
    """Raised when a destination URL violates SSRF safety rules."""


@dataclass(frozen=True)
class ValidatedDestination:
    """Validated destination URL pinned to resolved IP address."""

    original_url: str
    scheme: str
    hostname: str
    port: int
    resolved_ip: str
    pinned_url: str


def is_ip_blocked(ip_str: str) -> bool:
    """Return True if IP is private, loopback, link-local, or reserved."""
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return True

    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped:
        ip_obj = ip_obj.ipv4_mapped

    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return True

    return any(ip_obj in net for net in BLOCKED_NETWORKS)


def validate_destination_url(
    url: str,
    *,
    allow_private: bool = False,
    resolve_dns: bool = True,
) -> ValidatedDestination:
    """Validate URL scheme, hostname, and resolved IP addresses against SSRF."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise SSRFProtectionError("Only http and https destination URLs are permitted")

    if not parsed.netloc or not parsed.hostname:
        raise SSRFProtectionError("Destination URL must include a valid hostname")

    if parsed.username or parsed.password:
        raise SSRFProtectionError("Destination URL must not embed credentials")

    hostname = parsed.hostname.lower().rstrip(".")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    if not allow_private and (hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local")):
        raise SSRFProtectionError(f"Blocked destination hostname: {hostname}")

    # Direct IP literal check
    try:
        ip_literal = ipaddress.ip_address(hostname)
        ip_str = str(ip_literal)
        if not allow_private and is_ip_blocked(ip_str):
            raise SSRFProtectionError(f"Blocked destination IP address: {ip_str}")
        host_for_url = f"[{ip_str}]" if ":" in ip_str else ip_str
        pinned_url = parsed._replace(netloc=f"{host_for_url}:{port}").geturl()
        return ValidatedDestination(
            original_url=url,
            scheme=parsed.scheme,
            hostname=hostname,
            port=port,
            resolved_ip=ip_str,
            pinned_url=pinned_url,
        )
    except ValueError:
        pass

    if not resolve_dns:
        return ValidatedDestination(
            original_url=url,
            scheme=parsed.scheme,
            hostname=hostname,
            port=port,
            resolved_ip=hostname,
            pinned_url=url,
        )

    try:
        addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SSRFProtectionError(f"DNS resolution failed for {hostname}") from exc

    resolved_ips: list[str] = []
    for info in addr_infos:
        sockaddr = info[4]
        ip_str = sockaddr[0].split("%")[0]
        if not allow_private and is_ip_blocked(ip_str):
            raise SSRFProtectionError(
                f"Hostname {hostname} resolved to blocked IP address {ip_str}"
            )
        if ip_str not in resolved_ips:
            resolved_ips.append(ip_str)

    if not resolved_ips:
        raise SSRFProtectionError(f"No usable IP addresses resolved for {hostname}")

    chosen_ip = resolved_ips[0]
    host_for_url = f"[{chosen_ip}]" if ":" in chosen_ip else chosen_ip
    pinned_url = parsed._replace(netloc=f"{host_for_url}:{port}").geturl()
    return ValidatedDestination(
        original_url=url,
        scheme=parsed.scheme,
        hostname=hostname,
        port=port,
        resolved_ip=chosen_ip,
        pinned_url=pinned_url,
    )
