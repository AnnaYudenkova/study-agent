import json
import unittest
from unittest.mock import patch

import httpx

from study_agent.chat import SYSTEM_PROMPT, StudyChat

ENV = {
    "LLM_BASE_URL": "https://example.test/v1/",
    "LLM_MODEL": "test-model",
    "LLM_API_KEY": "test-key",
}


class ChatTest(unittest.TestCase):
    def test_context_failure_and_clear(self):
        calls = []

        def handler(request):
            self.assertEqual(request.method, "POST")
            self.assertEqual(
                str(request.url), "https://example.test/v1/chat/completions"
            )
            self.assertEqual(request.headers["Authorization"], "Bearer test-key")
            self.assertEqual(request.extensions["timeout"]["read"], 30.0)
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "test-model")
            calls.append(payload["messages"])
            if len(calls) == 2:
                return httpx.Response(503, text="offline")
            return httpx.Response(
                200, json={"choices": [{"message": {"content": " Ответ "}}]}
            )

        system = {"role": "system", "content": SYSTEM_PROMPT}
        first = {"role": "user", "content": "Первый"}
        answer = {"role": "assistant", "content": "Ответ"}
        chat = StudyChat()
        with (
            patch.dict("os.environ", ENV, clear=True),
            httpx.Client(transport=httpx.MockTransport(handler)) as client,
        ):
            self.assertEqual(chat.reply(" Первый ", client), "Ответ")
            with self.assertRaisesRegex(ValueError, "HTTP 503"):
                chat.reply("Неудачный", client)
            chat.reply("Повтори", client)
            chat.clear()
            chat.reply("Новый диалог", client)
        self.assertEqual(
            calls,
            [
                [system, first],
                [system, first, answer, {"role": "user", "content": "Неудачный"}],
                [system, first, answer, {"role": "user", "content": "Повтори"}],
                [system, {"role": "user", "content": "Новый диалог"}],
            ],
        )

    def test_context_keeps_five_recent_pairs(self):
        calls = []

        def handler(request):
            calls.append(json.loads(request.content)["messages"])
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "Да"}}]}
            )

        with (
            patch.dict("os.environ", ENV, clear=True),
            httpx.Client(transport=httpx.MockTransport(handler)) as client,
        ):
            chat = StudyChat()
            for index in range(7):
                chat.reply(str(index), client)
        self.assertEqual(
            [m["content"] for m in calls[-1] if m["role"] == "user"],
            list("123456"),
        )
        self.assertEqual(calls[-1][0]["content"], SYSTEM_PROMPT)
        self.assertEqual(len(calls[-1]), 12)

    def test_invalid_input_and_settings_do_not_request(self):
        cases = [
            (" ", ENV, "Введите вопрос"),
            ("Вопрос", {}, "Задайте"),
            ("Вопрос", dict(ENV, LLM_BASE_URL="http://example.test"), "HTTPS"),
            ("Вопрос", dict(ENV, LLM_BASE_URL="https://host:bad"), "HTTPS"),
        ]
        with httpx.Client(
            transport=httpx.MockTransport(lambda _: self.fail("Запрос не ожидался"))
        ) as client:
            for text, env, error in cases:
                with (
                    self.subTest(error=error),
                    patch.dict("os.environ", env, clear=True),
                    self.assertRaisesRegex(ValueError, error),
                ):
                    StudyChat().reply(text, client)

    def test_network_errors(self):
        def timeout(request):
            raise httpx.ReadTimeout("timeout", request=request)

        def offline(request):
            raise httpx.ConnectError("offline", request=request)

        for handler, error in [(timeout, "вовремя"), (offline, "отправить запрос")]:
            with (
                self.subTest(error=error),
                patch.dict("os.environ", ENV, clear=True),
                httpx.Client(transport=httpx.MockTransport(handler)) as client,
                self.assertRaisesRegex(ValueError, error),
            ):
                StudyChat().reply("Вопрос", client)

    def test_unusable_answers(self):
        for body in (
            "{",
            "{}",
            '{"choices":[]}',
            '{"choices":[{"message":{"content":" "}}]}',
        ):
            with (
                self.subTest(body=body),
                patch.dict("os.environ", ENV, clear=True),
                httpx.Client(
                    transport=httpx.MockTransport(
                        lambda _, text=body: httpx.Response(200, text=text)
                    )
                ) as client,
                self.assertRaisesRegex(ValueError, "не вернул текст"),
            ):
                StudyChat().reply("Вопрос", client)
