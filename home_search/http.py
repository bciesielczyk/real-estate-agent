"""Network boundaries. No implicit retries, redirects, provider bodies or keys in errors."""

from contextlib import contextmanager

import httpx


class ProviderError(Exception):
    pass


def request(client: httpx.Client, service: str, method: str, url: str, **kwargs):
    try:
        response = client.request(method, url, **kwargs)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as error:
        raise ProviderError(
            f"{service} zwrócił HTTP {error.response.status_code}. Sprawdź dostęp i limity."
        ) from None
    except (httpx.HTTPError, ValueError):
        raise ProviderError(f"Nie udało się odczytać odpowiedzi z {service}.") from None


@contextmanager
def checked(service):
    """Treat incomplete upstream data as a failure, never a successful action."""
    try:
        yield
    except (TypeError, KeyError, ValueError, IndexError, AttributeError, StopIteration):
        raise ProviderError(f"Nieprawidłowa odpowiedź z {service}.") from None
