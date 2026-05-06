"""
Apex — Module A: The Scavenger
OSINT ingestion via Shodan + Censys.
Discovers public RTSP/ONVIF streams within geospatial bounds.
"""

import asyncio
import ipaddress
import socket
from typing import Optional
from loguru import logger
import shodan
from censys.search import CensysHosts
import cv2

from config import get_settings
from db.spatial_queries import upsert_camera

settings = get_settings()

# ── Private IP Ranges (RFC 1918) — never target these ────────────
_PRIVATE_NETS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
]


def is_private_ip(ip: str) -> bool:
    """Block RFC 1918 and loopback addresses — privacy safeguard."""
    try:
        addr = ipaddress.ip_address(ip)
        return any(addr in net for net in _PRIVATE_NETS)
    except ValueError:
        return True  # treat invalid IPs as private (fail-safe)


# ── RTSP Health Check ─────────────────────────────────────────────
async def check_rtsp_stream(rtsp_url: str, timeout_secs: int = 5) -> bool:
    """
    Validate an RTSP stream is reachable.
    Uses OpenCV VideoCapture in a thread to avoid blocking the event loop.
    Returns True if at least one frame is readable.
    """

    def _probe() -> bool:
        cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
        cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, timeout_secs * 1000)
        cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, timeout_secs * 1000)
        ret, _ = cap.read()
        cap.release()
        return ret

    loop = asyncio.get_event_loop()
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(None, _probe), timeout=timeout_secs + 2
        )
    except (asyncio.TimeoutError, Exception) as e:
        logger.debug(f"RTSP probe failed for {rtsp_url}: {e}")
        return False


async def validate_sample_streams(rtsp_urls: list[str], sample_size: int = 3) -> dict:
    """
    Health-check up to `sample_size` streams.
    Returns dict mapping URL → bool (reachable).
    """
    sample = rtsp_urls[:sample_size]
    logger.info(f"🔍 Health-checking {len(sample)} sample RTSP streams...")
    results = await asyncio.gather(*[check_rtsp_stream(u) for u in sample])
    report = dict(zip(sample, results))
    for url, ok in report.items():
        status = "✅ ALIVE" if ok else "❌ DEAD"
        logger.info(f"  {status}  {url}")
    return report


# ── Shodan Discovery ──────────────────────────────────────────────
class ShodanScavenger:
    """Discovers RTSP cameras via Shodan within a bounding box."""

    def __init__(self):
        if not settings.shodan_api_key:
            raise RuntimeError("SHODAN_API_KEY is not set in .env")
        self.api = shodan.Shodan(settings.shodan_api_key)

    def _build_query(
        self,
        lon_min: float, lat_min: float,
        lon_max: float, lat_max: float,
    ) -> str:
        return (
            f'port:554 "RTSP" '
            f'geo:"{lat_min},{lon_min},{lat_max},{lon_max}"'
        )

    async def discover(
        self,
        lon_min: float, lat_min: float,
        lon_max: float, lat_max: float,
        limit: int = 100,
    ) -> list[dict]:
        query = self._build_query(lon_min, lat_min, lon_max, lat_max)
        logger.info(f"🛰️  Shodan query: {query}")
        discovered = []

        try:
            results = self.api.search(query, limit=limit)
            for match in results.get("matches", []):
                ip = match.get("ip_str", "")
                port = match.get("port", 554)

                if is_private_ip(ip):
                    logger.debug(f"Skipping private IP: {ip}")
                    continue

                loc = match.get("location", {})
                lon = loc.get("longitude")
                lat = loc.get("latitude")

                if lon is None or lat is None:
                    continue

                rtsp_url = f"rtsp://{ip}:{port}/live"
                entry = {
                    "ip": ip, "port": port,
                    "lon": lon, "lat": lat,
                    "rtsp_url": rtsp_url,
                    "source": "shodan",
                    "metadata": {
                        "org": match.get("org"),
                        "isp": match.get("isp"),
                        "country": loc.get("country_name"),
                        "banner": str(match.get("data", ""))[:500],
                    },
                }
                discovered.append(entry)
                logger.debug(f"  Found: {ip}:{port} @ ({lat}, {lon})")

        except shodan.APIError as e:
            logger.error(f"Shodan API error: {e}")

        logger.success(f"✅ Shodan discovered {len(discovered)} cameras")
        return discovered


# ── Censys Discovery ──────────────────────────────────────────────
class CensysScavenger:
    """Discovers RTSP cameras via Censys."""

    def __init__(self):
        if not settings.censys_api_id or not settings.censys_api_secret:
            raise RuntimeError("CENSYS_API_ID / CENSYS_API_SECRET not set in .env")
        self.hosts = CensysHosts(
            api_id=settings.censys_api_id,
            api_secret=settings.censys_api_secret,
        )

    async def discover(
        self,
        lon_min: float, lat_min: float,
        lon_max: float, lat_max: float,
        limit: int = 100,
    ) -> list[dict]:
        query = (
            f"services.port=554 AND services.service_name=`RTSP` AND "
            f"location.coordinates.latitude:[{lat_min} TO {lat_max}] AND "
            f"location.coordinates.longitude:[{lon_min} TO {lon_max}]"
        )
        logger.info(f"🔬 Censys query: {query}")
        discovered = []

        try:
            for host in self.hosts.search(query, per_page=min(limit, 100)):
                ip = host.get("ip", "")
                if is_private_ip(ip):
                    continue

                loc = host.get("location", {}).get("coordinates", {})
                lat = loc.get("latitude")
                lon = loc.get("longitude")
                if lat is None or lon is None:
                    continue

                port = 554
                for svc in host.get("services", []):
                    if svc.get("service_name") == "RTSP":
                        port = svc.get("port", 554)
                        break

                discovered.append({
                    "ip": ip, "port": port,
                    "lon": lon, "lat": lat,
                    "rtsp_url": f"rtsp://{ip}:{port}/live",
                    "source": "censys",
                    "metadata": {
                        "country": host.get("location", {}).get("country"),
                        "asn": host.get("autonomous_system", {}).get("asn"),
                    },
                })
        except Exception as e:
            logger.error(f"Censys API error: {e}")

        logger.success(f"✅ Censys discovered {len(discovered)} cameras")
        return discovered


# ── Orchestrator ──────────────────────────────────────────────────
async def run_scavenger(
    lon_min: float, lat_min: float,
    lon_max: float, lat_max: float,
    health_check: bool = True,
):
    """
    Full Scavenger pipeline:
    1. Discover via Shodan + Censys
    2. Optionally validate 3 sample streams
    3. Upsert all results into PostGIS
    """
    logger.info("🦅 Scavenger starting...")

    # Discover from both sources concurrently
    shodan_s = ShodanScavenger()
    censys_s = CensysScavenger()

    results = await asyncio.gather(
        shodan_s.discover(lon_min, lat_min, lon_max, lat_max),
        censys_s.discover(lon_min, lat_min, lon_max, lat_max),
        return_exceptions=True,
    )

    all_cameras: list[dict] = []
    for r in results:
        if isinstance(r, list):
            all_cameras.extend(r)
        else:
            logger.warning(f"Discovery source error: {r}")

    logger.info(f"📡 Total discovered: {len(all_cameras)} cameras")

    # Optional health-check on 3 samples
    if health_check and all_cameras:
        sample_urls = [c["rtsp_url"] for c in all_cameras[:3]]
        await validate_sample_streams(sample_urls, sample_size=3)

    # Upsert into PostGIS
    inserted = 0
    for cam in all_cameras:
        try:
            await upsert_camera(
                ip=cam["ip"],
                port=cam["port"],
                lon=cam["lon"],
                lat=cam["lat"],
                rtsp_url=cam["rtsp_url"],
                source=cam["source"],
                metadata=cam.get("metadata", {}),
            )
            inserted += 1
        except Exception as e:
            logger.error(f"DB upsert failed for {cam['ip']}: {e}")

    logger.success(f"✅ Scavenger complete. {inserted}/{len(all_cameras)} cameras stored.")
    return all_cameras


if __name__ == "__main__":
    # Quick test: scan a small bbox (example: central London)
    asyncio.run(
        run_scavenger(
            lon_min=-0.15, lat_min=51.49,
            lon_max=-0.08, lat_max=51.53,
        )
    )
