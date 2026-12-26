"""Process-local bounded, tenant round-robin chat admission; no DB connections."""

from __future__ import annotations
import asyncio
import os
import time
import uuid
from collections import deque, Counter
from threading import Lock


class AdmissionRejected(Exception):
    pass


class AdmissionController:
    def __init__(
        self,
        concurrent=4,
        waiting=16,
        per_tenant=2,
        tenant_waiting=8,
        queue_seconds=2.0,
    ):
        if not (
            1 <= concurrent <= 64
            and 0 <= waiting <= 1024
            and 1 <= per_tenant <= concurrent
            and 1 <= tenant_waiting <= 1024
            and 0 < queue_seconds <= 30
        ):
            raise ValueError("Invalid chat admission limits")
        self.concurrent, self.waiting, self.per_tenant, self.tenant_waiting = (
            concurrent,
            waiting,
            per_tenant,
            tenant_waiting,
        )
        self.queue_seconds = queue_seconds
        self.lock = Lock()
        self.active = Counter()
        self.queues = {}
        self.rotation = deque()

    @classmethod
    def configured(cls):
        return cls(
            int(os.getenv("CHAT_MAX_CONCURRENT", "4")),
            int(os.getenv("CHAT_MAX_WAITING", "16")),
            int(os.getenv("CHAT_TENANT_MAX_CONCURRENT", "2")),
            int(os.getenv("CHAT_TENANT_MAX_WAITING", "8")),
            float(os.getenv("CHAT_QUEUE_TIMEOUT_SECONDS", "2")),
        )

    def _remove(self, tenant, ticket):
        queue = self.queues.get(tenant)
        if queue and ticket in queue:
            queue.remove(ticket)
        if queue is not None and not queue:
            del self.queues[tenant]
            self.rotation.remove(tenant)

    async def acquire(self, tenant, deadline, cancel, probe=None):
        ticket = uuid.uuid4().hex
        started = time.monotonic()
        with self.lock:
            if (
                not self.rotation
                and sum(self.active.values()) < self.concurrent
                and self.active[tenant] < self.per_tenant
            ):
                self.active[tenant] += 1
                return time.monotonic() - started
            if (
                sum(map(len, self.queues.values())) >= self.waiting
                or len(self.queues.get(tenant, ())) >= self.tenant_waiting
            ):
                raise AdmissionRejected("Chat capacity is full")
            if tenant not in self.queues:
                self.queues[tenant] = deque()
                self.rotation.append(tenant)
            self.queues[tenant].append(ticket)
        try:
            while True:
                if probe and await probe():
                    cancel.set()
                if cancel.is_set() or time.monotonic() >= min(
                    deadline, started + self.queue_seconds
                ):
                    raise AdmissionRejected("Chat queue deadline exceeded")
                with self.lock:
                    eligible = next(
                        (t for t in self.rotation if self.active[t] < self.per_tenant),
                        None,
                    )
                    if (
                        eligible == tenant
                        and self.queues[tenant][0] == ticket
                        and sum(self.active.values()) < self.concurrent
                    ):
                        self._remove(tenant, ticket)
                        if tenant in self.rotation:
                            self.rotation.remove(tenant)
                            self.rotation.append(tenant)
                        self.active[tenant] += 1
                        return time.monotonic() - started
                await asyncio.sleep(0.01)
        finally:
            with self.lock:
                self._remove(tenant, ticket)

    def release(self, tenant):
        with self.lock:
            if self.active[tenant] <= 0:
                raise RuntimeError("Admission ownership mismatch")
            self.active[tenant] -= 1
            if not self.active[tenant]:
                del self.active[tenant]

    def snapshot(self):
        with self.lock:
            return dict(
                active=sum(self.active.values()),
                waiting=sum(map(len, self.queues.values())),
            )


admission = AdmissionController.configured()
