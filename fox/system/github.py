"""Релизы программы на GitHub. Без входа, токенов и сведений о ПК.

Описание запроса: https://docs.github.com/en/rest/releases/releases#get-the-latest-release
"""

import json
import ssl
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fox.core.update import UpdateError, check_url, http_error

OWNER, REPOSITORY = "kolia08edr", "FoxPet"
LATEST = f"https://api.github.com/repos/{OWNER}/{REPOSITORY}/releases/latest"
TIMEOUT = 20
CHUNK = 256 * 1024
MAX_ANSWER = 2 * 2**20


class _Redirects(HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, url):
        check_url(url)
        return super().redirect_request(request, file, code, message, headers, url)


class GitHubReleases:
    def __init__(self, opener=None):
        self._opener = opener or build_opener(_Redirects)

    def latest(self):
        """Ответ GitHub о последнем релизе."""
        headers = {
            "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2026-03-10",
        }
        with self._open(LATEST, headers) as answer:
            try:
                return json.loads(self._read(answer, MAX_ANSWER))
            except ValueError as error:
                raise UpdateError("GitHub прислал непонятный ответ. Попробуйте позже.") from error

    def chunks(self, url):
        """Содержимое файла по частям."""
        with self._open(url, {}) as answer:
            while chunk := self._read(answer, CHUNK):
                yield chunk

    def _open(self, url, headers):
        request = Request(check_url(url), headers={"User-Agent": "FoxPet", **headers})
        try:
            return self._opener.open(request, timeout=TIMEOUT)
        except HTTPError as error:
            with error:
                names = {name.lower(): value for name, value in error.headers.items()}
                try:
                    body = error.read(4096).decode("utf-8", "replace")
                except (OSError, HTTPException):
                    body = ""
            raise UpdateError(http_error(error.code, names, body)) from error
        except URLError as error:
            if isinstance(error.reason, ssl.SSLError):
                raise UpdateError("Не удалось установить защищённое соединение с GitHub.") from error
            raise UpdateError("Нет связи с GitHub. Проверьте интернет.") from error
        except (OSError, HTTPException) as error:
            raise UpdateError("Нет связи с GitHub. Проверьте интернет.") from error

    @staticmethod
    def _read(answer, size):
        try:
            return answer.read(size)
        except (OSError, HTTPException) as error:
            raise UpdateError("Загрузка оборвалась. Проверьте интернет и попробуйте снова.") from error
