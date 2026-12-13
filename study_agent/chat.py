"""Диалог о подготовке к занятиям через Chat Completions."""

import os
from dataclasses import dataclass, field

import httpx

SYSTEM_PROMPT = (
    "Ты помощник по учёбе. Отвечай по-русски, объясняй понятными шагами, "
    "помогай составлять план подготовки и предлагай упражнения для самопроверки."
)
MAX_EXCHANGES = 5


@dataclass
class StudyChat:
    _history: list[dict[str, str]] = field(default_factory=list, init=False)

    def clear(self) -> None:
        self._history.clear()

    def reply(self, text: str, client: httpx.Client) -> str:
        text = text.strip()
        if not text:
            raise ValueError("Введите вопрос для учебного помощника.")
        base_url = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
        model = os.getenv("LLM_MODEL", "").strip()
        key = os.getenv("LLM_API_KEY", "").strip()
        if not all((base_url, model, key)):
            raise ValueError("Задайте LLM_BASE_URL, LLM_MODEL и LLM_API_KEY.")
        try:
            url = httpx.URL(base_url)
        except httpx.InvalidURL:
            raise ValueError("Укажите корректный HTTPS-адрес в LLM_BASE_URL.") from None
        if (
            url.scheme != "https"
            or not url.host
            or url.userinfo
            or url.query
            or url.fragment
        ):
            raise ValueError("Укажите базовый HTTPS-адрес API в LLM_BASE_URL.")

        user_message = {"role": "user", "content": text}
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *self._history,
            user_message,
        ]
        try:
            response = client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "messages": messages},
                timeout=30.0,
            )
            response.raise_for_status()
        except httpx.TimeoutException:
            raise ValueError("Модель не ответила вовремя.") from None
        except httpx.HTTPStatusError as error:
            raise ValueError(
                f"API модели вернул HTTP {error.response.status_code}."
            ) from None
        except httpx.RequestError, UnicodeError:
            raise ValueError("Не удалось отправить запрос к API модели.") from None

        try:
            answer = response.json()["choices"][0]["message"]["content"]
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError
        except ValueError, KeyError, IndexError, TypeError:
            raise ValueError("API модели не вернул текст ответа.") from None
        answer = answer.strip()
        self._history.extend((user_message, {"role": "assistant", "content": answer}))
        self._history = self._history[-2 * MAX_EXCHANGES :]
        return answer
