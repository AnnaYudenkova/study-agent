import unittest

import httpx

from study_agent.books import find_book


class BookSearchTest(unittest.TestCase):
    def search(self, handler, title="Алгоритмы"):
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            return find_book(title, client)

    def test_request_and_result(self):
        def handler(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.url.scheme, "https")
            self.assertEqual(request.url.host, "openlibrary.org")
            self.assertEqual(request.url.path, "/search.json")
            self.assertEqual(
                dict(request.url.params),
                {"title": "Алгоритмы", "limit": "1", "fields": "title,author_name"},
            )
            self.assertEqual(request.extensions["timeout"]["read"], 10.0)
            return httpx.Response(
                200, json={"docs": [{"title": "Алгоритмы", "author_name": ["Кормен"]}]}
            )

        self.assertEqual(self.search(handler, " Алгоритмы "), ("Алгоритмы", ["Кормен"]))

    def test_empty_results(self):
        self.assertIsNone(self.search(lambda _: httpx.Response(200, json={"docs": []})))

    def test_invalid_title(self):
        with self.assertRaisesRegex(ValueError, "Введите название"):
            self.search(lambda _: self.fail("Сетевой запрос не ожидался"), "  ")

    def test_timeout(self):
        def handler(request):
            raise httpx.ReadTimeout("timeout", request=request)

        with self.assertRaisesRegex(ValueError, "вовремя"):
            self.search(handler)

    def test_connection_error(self):
        def handler(request):
            raise httpx.ConnectError("offline", request=request)

        with self.assertRaisesRegex(ValueError, "связаться"):
            self.search(handler)

    def test_status_before_json(self):
        with self.assertRaisesRegex(ValueError, "HTTP 503"):
            self.search(lambda _: httpx.Response(503, text="Unavailable"))

    def test_invalid_response(self):
        for content in ("{", "{}", '{"docs": [{}]}', '{"docs": null}'):
            with (
                self.subTest(content=content),
                self.assertRaisesRegex(ValueError, "разобрать ответ"),
            ):
                self.search(lambda _, body=content: httpx.Response(200, text=body))
