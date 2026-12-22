import asyncio
import ipaddress
import socket
from typing import Any

import aiohttp
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select
from enums.webhook_event import WebhookEvent
from models.sql.user import User
from models.sql.webhook_subscription import WebhookSubscription
from services.database import get_async_session
from utils.get_env import is_private_webhooks_allowed

_NAT64_NETWORK = ipaddress.ip_network("64:ff9b::/96")
_IPV4_COMPATIBLE_NETWORK = ipaddress.ip_network("::/96")


def _is_public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address):
        # IPv6 forms that carry an IPv4 address are judged by that address.
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        elif ip in _NAT64_NETWORK or ip in _IPV4_COMPATIBLE_NETWORK:
            ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip.is_global and not (ip.is_multicast or ip.is_reserved)


def _public_socket_factory(address_info: Any) -> socket.socket:
    # aiohttp calls this with the address it is about to connect to, so DNS
    # names that change after a check and redirects are covered too.
    family, socket_type, protocol, _, socket_address = address_info
    if not _is_public_ip(str(socket_address[0])):
        raise OSError("webhook address is not public")
    return socket.socket(family=family, type=socket_type, proto=protocol)


async def _owners_limited_to_public_addresses(
    sql_session: AsyncSession, subscriptions: list[WebhookSubscription]
) -> set[Any]:
    """Return the owners whose webhooks may not reach the server's own network.

    Admins configure the installation, and rows without an owner come from
    installations without login, so both may use internal addresses.
    """
    owner_ids = {item.owner_id for item in subscriptions if item.owner_id is not None}
    if not owner_ids or is_private_webhooks_allowed():
        return set()
    admin_ids = await sql_session.scalars(
        select(User.id).where(User.id.in_(owner_ids), User.is_superuser.is_(True))
    )
    return owner_ids - set(admin_ids)


class WebhookService:

    @classmethod
    async def send_webhook(cls, event: WebhookEvent, data: dict):
        async for sql_session in get_async_session():
            webhook_subscriptions = await sql_session.scalars(
                select(WebhookSubscription).where(
                    WebhookSubscription.event == event.value
                )
            )
            webhook_subscriptions = list(webhook_subscriptions)
            if not webhook_subscriptions:
                return

            limited_owners = await _owners_limited_to_public_addresses(
                sql_session, webhook_subscriptions
            )
            async_tasks = []
            for webhook_subscription in webhook_subscriptions:
                async_tasks.append(
                    cls.send_request_to_webhook(
                        webhook_subscription,
                        data,
                        public_only=webhook_subscription.owner_id in limited_owners,
                    )
                )

            await asyncio.gather(*async_tasks)

            break

    @classmethod
    async def send_request_to_webhook(
        cls,
        subscription: WebhookSubscription,
        data: dict,
        *,
        public_only: bool = True,
    ):

        headers = {
            "Content-Type": "application/json",
        }
        if subscription.secret:
            headers["Authorization"] = f"Bearer {subscription.secret}"

        try:
            connector = aiohttp.TCPConnector(
                socket_factory=_public_socket_factory if public_only else None
            )
            async with aiohttp.ClientSession(connector=connector) as session:
                async with session.post(
                    subscription.url,
                    json=data,
                    headers=headers,
                ) as _:
                    pass

        except Exception as e:
            print(f"Error sending request to webhook {subscription.id}: {e}")
            pass
