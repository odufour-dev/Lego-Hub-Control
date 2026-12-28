"""Fichiers d'une page, trouvés comme le ferait un navigateur."""

import re
from urllib.parse import urljoin

LINKS = re.compile(r'(?:src|href)="(/[^"]+)"')
IMPORTS = re.compile(r'^import .*?"([^"]+)";$', re.MULTILINE)


async def page_files(browser, page: str) -> set[str]:
    """Adresses des fichiers de la page, modules importés compris ; échoue s'il en manque un."""
    found, waiting = set(), LINKS.findall(await (await browser.get(page)).text())
    while waiting:
        path = waiting.pop()
        if path in found:
            continue
        found.add(path)
        answer = await browser.get(path)
        assert answer.status == 200, path
        if path.endswith(".js"):
            waiting += [urljoin(path, name) for name in IMPORTS.findall(await answer.text())]
    return found
