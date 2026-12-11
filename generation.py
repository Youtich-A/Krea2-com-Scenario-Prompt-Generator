"""Track one inference by request ID and interrupt just its upstream socket."""

import http.client
import json
import re
import socket
import threading
import uuid
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPHandler, HTTPSHandler, ProxyHandler, Request, build_opener

from model_gateway import LOOPBACK, MAX_REPLY, NoRedirect


class Cancelled(Exception):
    pass


class Generation:
    def __init__(self, identifier, remote):
        self.id = identifier
        self.remote = remote
        self.lock = threading.Lock()
        self.socket = None
        self.cancelled = False

    def check(self):
        if self.cancelled:
            raise Cancelled

    def cancel(self):
        with self.lock:
            self.cancelled = True
            if self.socket is not None:
                try:
                    self.socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def sender(self, url, headers, payload, timeout=155):
        job = self

        def track(connection):
            connect = connection.connect

            def attach():
                job.check()
                connect()
                with job.lock:
                    job.check()
                    connection.sock.settimeout(timeout)
                    job.socket = connection.sock

            connection.connect = attach
            return connection

        def http_connection(host, **options):
            return track(http.client.HTTPConnection(host, **options))

        def https_connection(host, **options):
            return track(http.client.HTTPSConnection(host, **options))

        class HTTP(HTTPHandler):
            def http_open(self, request):
                return self.do_open(http_connection, request)

        class HTTPS(HTTPSHandler):
            def https_open(self, request):
                return self.do_open(https_connection, request, context=self._context)

        handlers = [HTTP(), HTTPS(), NoRedirect()]
        if urlsplit(url).hostname in LOOPBACK:
            handlers.append(ProxyHandler({}))
        request = Request(url, json.dumps(payload, ensure_ascii=False).encode(), headers=headers, method="POST")
        try:
            try:
                response = build_opener(*handlers).open(request, timeout=8)
            except HTTPError as error:
                response = error
            with response:
                return response.status, response.headers, response.read(MAX_REPLY + 1)
        finally:
            with self.lock:
                self.socket = None
                self.check()


class Generations:
    def __init__(self):
        self.lock = threading.Lock()
        self.active = None

    def start(self, identifier, remote):
        if not identifier:
            identifier = str(uuid.uuid4())
        if not isinstance(identifier, str) or not re.fullmatch(r"[0-9a-f-]{36}", identifier):
            raise ValueError("任务编号无效。")
        with self.lock:
            if self.active is not None:
                return None
            self.active = Generation(identifier, remote)
            return self.active

    def finish(self, job):
        with self.lock:
            if self.active is job:
                self.active = None

    def cancel(self, identifier):
        with self.lock:
            job = self.active
            if job is None or job.id != identifier:
                return False
            job.cancel()
            return True
