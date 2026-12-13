"""Поиск учебной литературы в каталоге Open Library."""

import httpx

SEARCH_URL = "https://openlibrary.org/search.json"


def find_book(title: str, client: httpx.Client) -> tuple[str, list[str]] | None:
    title = title.strip()
    if not 1 <= len(title) <= 200:
        raise ValueError("Введите название книги длиной от 1 до 200 символов.")
    try:
        response = client.get(
            SEARCH_URL,
            params={"title": title, "limit": 1, "fields": "title,author_name"},
            timeout=10.0,
        )
        response.raise_for_status()
    except httpx.TimeoutException:
        raise ValueError("Open Library не ответила вовремя.") from None
    except httpx.HTTPStatusError as error:
        raise ValueError(
            f"Open Library вернула HTTP {error.response.status_code}."
        ) from None
    except httpx.RequestError:
        raise ValueError("Не удалось связаться с Open Library.") from None

    try:
        data = response.json()
        books = data["docs"]
        if not isinstance(books, list):
            raise ValueError
        if not books:
            return None
        name = books[0]["title"]
        authors = books[0].get("author_name", [])
        if not isinstance(name, str) or not name.strip():
            raise ValueError
        if not isinstance(authors, list) or any(
            not isinstance(author, str) or not author.strip() for author in authors
        ):
            raise ValueError
    except ValueError, KeyError, TypeError, AttributeError:
        raise ValueError("Не удалось разобрать ответ Open Library.") from None
    return name, authors
