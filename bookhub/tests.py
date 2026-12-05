import time
from unittest.mock import patch

import requests
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .models import Book, Favorite, ReadingListItem, Review


WORK_ID = "OL27482W"


def work_data():
    return {
        "title": "The Hobbit",
        "authors": [{"author": {"key": "/authors/OL26320A"}}],
        "description": {"value": "A hobbit goes on an adventure."},
        "first_publish_date": "1937",
        "covers": [12345],
        "subjects": ["Fantasy"],
    }


def search_doc(key="/works/OL99999W", title="Another Book"):
    return {
        "key": key,
        "title": title,
        "author_name": ["Some Author"],
        "cover_i": 555,
        "first_publish_year": 2001,
        "ratings_average": 4.2,
        "ratings_count": 37,
        "ebook_access": "public",
        "ia": ["isbn_9781234567890", "anotherbook0000auth"],
    }


class FakeResponse:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


def key_doc():
    # what the search api answers for q=key:/works/... (the book page uses it)
    doc = search_doc(key=f"/works/{WORK_ID}", title="The Hobbit")
    doc["author_name"] = ["J.R.R. Tolkien"]
    doc["ratings_average"] = 4.296875
    doc["ratings_count"] = 512
    doc["ebook_access"] = "public"
    return doc


def make_fake_get(search=None, ratings=None, fail=False):
    # builds a fake requests.get that answers by url
    def fake_get(url, params=None, headers=None, timeout=None):
        if fail:
            raise requests.ConnectionError("no internet")
        params = params or {}
        if "search.json" in url:
            q = params.get("q", "")
            if q.startswith("key:"):
                return FakeResponse({"numFound": 1, "docs": [key_doc()]})
            if q.startswith("subject:"):
                return FakeResponse({
                    "numFound": 1,
                    "docs": [search_doc("/works/OL99998W", "Similar Book")],
                })
            if params.get("author"):
                return FakeResponse({
                    "numFound": 1,
                    "docs": [search_doc("/works/OL99997W", "Other Book")],
                })
            return FakeResponse(search if search is not None else {"numFound": 0, "docs": []})
        if url.endswith("/ratings.json"):
            return FakeResponse(ratings if ratings is not None else {"summary": {}})
        if "/authors/" in url:
            return FakeResponse({"name": "J.R.R. Tolkien"})
        if "/works/" in url:
            return FakeResponse(work_data())
        raise AssertionError("unexpected url: " + url)
    return fake_get


class SearchViewTests(TestCase):

    @patch("bookhub.views.requests.get")
    def test_search_pagination_filters_and_rating(self, mock_get):
        calls = []

        def fake_get(url, params=None, headers=None, timeout=None):
            calls.append(params)
            return FakeResponse({"numFound": 100, "docs": [search_doc()]})

        mock_get.side_effect = fake_get

        response = self.client.get(
            reverse("home"),
            {"q": "hobbit", "page": "2", "sort": "rating", "year_from": "1990"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page"], 2)
        self.assertEqual(response.context["total_pages"], 5)
        self.assertEqual(response.context["num_found"], 100)
        self.assertFalse(response.context["api_error"])

        params = calls[0]
        self.assertEqual(params["page"], 2)
        self.assertEqual(params["limit"], 20)
        self.assertEqual(params["sort"], "rating")
        self.assertIn("first_publish_year:[1990 TO *]", params["q"])
        self.assertIn("ratings_average", params["fields"])

    @patch("bookhub.views.requests.get")
    def test_search_api_error_sets_flag(self, mock_get):
        mock_get.side_effect = make_fake_get(fail=True)
        response = self.client.get(reverse("home"), {"q": "hobbit"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["api_error"])
        self.assertEqual(response.context["books"], [])
        self.assertContains(response, "couldn't reach Open Library")

    @patch("bookhub.views.requests.get")
    def test_search_no_results_is_not_an_api_error(self, mock_get):
        mock_get.side_effect = make_fake_get(search={"numFound": 0, "docs": []})
        response = self.client.get(reverse("home"), {"q": "zzzznothing"})
        self.assertFalse(response.context["api_error"])
        self.assertContains(response, "No books found")


class BookDetailViewTests(TestCase):

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="zeyad", password="testpass123")

    @patch("bookhub.views.requests.get")
    def test_detail_shows_rating_authors_and_read_link(self, mock_get):
        mock_get.side_effect = make_fake_get()
        response = self.client.get(reverse("book_detail", args=[WORK_ID]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["rating_average"], 4.3)
        self.assertEqual(response.context["rating_count"], 512)
        self.assertEqual(response.context["author_names"], ["J.R.R. Tolkien"])
        self.assertEqual(response.context["read_online_label"], "Read online")
        self.assertTrue(response.context["read_online_url"].startswith("https://archive.org/details/"))
        self.assertNotIn("isbn_", response.context["read_online_url"])
        self.assertTrue(len(response.context["similar_books"]) > 0)
        self.assertTrue(len(response.context["more_by_author"]) > 0)

    @patch("bookhub.views.requests.get")
    def test_detail_modal_shows_current_status(self, mock_get):
        mock_get.side_effect = make_fake_get()
        book = Book.objects.create(
            open_library_id=f"/works/{WORK_ID}",
            title="The Hobbit",
            authors="J.R.R. Tolkien",
        )
        ReadingListItem.objects.create(
            user=self.user, book=book, status="READING"
        )
        self.client.login(username="zeyad", password="testpass123")
        response = self.client.get(reverse("book_detail", args=[WORK_ID]))
        self.assertEqual(response.context["current_status"], "READING")
        self.assertContains(response, 'value="READING" selected')

    @patch("bookhub.views.requests.get")
    def test_detail_prefills_existing_review(self, mock_get):
        mock_get.side_effect = make_fake_get()
        book = Book.objects.create(
            open_library_id=f"/works/{WORK_ID}",
            title="The Hobbit",
            authors="J.R.R. Tolkien",
        )
        Review.objects.create(
            user=self.user, book=book, rating=4, comment="great book"
        )
        self.client.login(username="zeyad", password="testpass123")
        response = self.client.get(reverse("book_detail", args=[WORK_ID]))
        self.assertEqual(response.context["user_review"].rating, 4)
        self.assertContains(response, 'value="4"')
        self.assertContains(response, "great book")


class SaveBookTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(username="zeyad", password="testpass123")
        self.client.login(username="zeyad", password="testpass123")

    @patch("bookhub.views.requests.get")
    def test_add_favorite_saves_author_names(self, mock_get):
        mock_get.side_effect = make_fake_get()
        response = self.client.post(reverse("add_favorite", args=[WORK_ID]))
        self.assertEqual(response.status_code, 302)
        book = Book.objects.get(open_library_id=f"/works/{WORK_ID}")
        self.assertEqual(book.authors, "J.R.R. Tolkien")
        self.assertEqual(book.published_date, "1937")
        self.assertTrue(book.cover_image_url.endswith("-L.jpg"))
        self.assertTrue(Favorite.objects.filter(user=self.user, book=book).exists())

    @patch("bookhub.views.requests.get")
    def test_add_favorite_backfills_missing_authors(self, mock_get):
        # a row saved before authors were stored gets them on the next save,
        # from the book data the page posts, without calling openlibrary
        mock_get.side_effect = AssertionError("the save must not call openlibrary")
        book = Book.objects.create(
            open_library_id=f"/works/{WORK_ID}",
            title="The Hobbit",
            authors="",
            cover_image_url="",
        )
        self.client.post(reverse("add_favorite", args=[WORK_ID]), {
            "title": "The Hobbit",
            "authors": "J.R.R. Tolkien",
            "cover_image_url": "https://covers.openlibrary.org/b/id/12345-L.jpg",
        })
        book.refresh_from_db()
        self.assertEqual(book.authors, "J.R.R. Tolkien")
        self.assertTrue(book.cover_image_url)

    @patch("bookhub.views.requests.get")
    def test_update_reading_list_saves_status_and_authors(self, mock_get):
        mock_get.side_effect = make_fake_get()
        self.client.post(reverse("update_reading_list", args=[WORK_ID]), {"status": "READING"})
        item = ReadingListItem.objects.get(user=self.user)
        self.assertEqual(item.status, "READING")
        self.assertEqual(item.book.authors, "J.R.R. Tolkien")

    @patch("bookhub.views.requests.get")
    def test_update_reading_list_rejects_bad_status(self, mock_get):
        mock_get.side_effect = make_fake_get()
        self.client.post(reverse("update_reading_list", args=[WORK_ID]), {"status": "HACKED"})
        item = ReadingListItem.objects.get(user=self.user)
        self.assertEqual(item.status, "WANT_TO_READ")


class ReviewTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(username="zeyad", password="testpass123")
        self.client.login(username="zeyad", password="testpass123")

    @patch("bookhub.views.requests.get")
    def test_add_review_valid_rating(self, mock_get):
        mock_get.side_effect = make_fake_get()
        self.client.post(
            reverse("add_review", args=[WORK_ID]),
            {"rating": "4", "comment": "nice"},
        )
        review = Review.objects.get(user=self.user)
        self.assertEqual(review.rating, 4)
        self.assertEqual(review.book.authors, "J.R.R. Tolkien")

    @patch("bookhub.views.requests.get")
    def test_add_review_rejects_rating_out_of_range(self, mock_get):
        mock_get.side_effect = make_fake_get()
        response = self.client.post(
            reverse("add_review", args=[WORK_ID]),
            {"rating": "9", "comment": "hack"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Review.objects.exists())
        self.assertFalse(Book.objects.exists())

    @patch("bookhub.views.requests.get")
    def test_add_review_rejects_non_number(self, mock_get):
        mock_get.side_effect = make_fake_get()
        self.client.post(
            reverse("add_review", args=[WORK_ID]),
            {"rating": "abc"},
        )
        self.assertFalse(Review.objects.exists())

    @patch("bookhub.views.requests.get")
    def test_reviews_page_works_for_unsaved_book(self, mock_get):
        mock_get.side_effect = make_fake_get()
        response = self.client.get(reverse("book_reviews", args=[WORK_ID]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Reviews for: The Hobbit")
        self.assertContains(response, "No reviews yet")

    @patch("bookhub.views.requests.get")
    def test_reviews_page_shows_reviews(self, mock_get):
        mock_get.side_effect = make_fake_get()
        book = Book.objects.create(
            open_library_id=f"/works/{WORK_ID}",
            title="The Hobbit",
            authors="J.R.R. Tolkien",
        )
        Review.objects.create(user=self.user, book=book, rating=5, comment="top")
        response = self.client.get(reverse("book_reviews", args=[WORK_ID]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "top")
        self.assertContains(response, "Rating: 5/5")

class SaveNeverWaitsOnApiTests(TestCase):
    # the save buttons must not call openlibrary at all. the book page posts
    # the book data with the form, so saving works even when openlibrary is
    # slow or down (it used to hang the site)

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="zeyad", password="testpass123")
        self.client.login(username="zeyad", password="testpass123")

    def book_form_data(self, **extra):
        data = {
            "title": "The Hobbit",
            "authors": "J.R.R. Tolkien",
            "description": "A hobbit goes on an adventure.",
            "published_date": "1937",
            "cover_image_url": "https://covers.openlibrary.org/b/id/12345-L.jpg",
        }
        data.update(extra)
        return data

    @patch("bookhub.views.requests.get")
    def test_reading_list_save_does_not_call_the_api(self, mock_get):
        mock_get.side_effect = AssertionError("the save must not call openlibrary")
        start = time.monotonic()
        response = self.client.post(
            reverse("update_reading_list", args=[WORK_ID]),
            self.book_form_data(status="READING"),
        )
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual(response.status_code, 302)

        item = ReadingListItem.objects.get(user=self.user)
        self.assertEqual(item.status, "READING")
        self.assertEqual(item.book.title, "The Hobbit")
        self.assertEqual(item.book.authors, "J.R.R. Tolkien")
        self.assertEqual(item.book.published_date, "1937")
        self.assertTrue(item.book.cover_image_url.endswith("-L.jpg"))

    @patch("bookhub.views.requests.get")
    def test_favorite_save_does_not_call_the_api(self, mock_get):
        mock_get.side_effect = AssertionError("the save must not call openlibrary")
        start = time.monotonic()
        response = self.client.post(
            reverse("add_favorite", args=[WORK_ID]),
            self.book_form_data(),
        )
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual(response.status_code, 302)

        book = Book.objects.get(open_library_id=f"/works/{WORK_ID}")
        self.assertEqual(book.authors, "J.R.R. Tolkien")
        self.assertTrue(Favorite.objects.filter(user=self.user, book=book).exists())

    @patch("bookhub.views.requests.get")
    def test_review_save_does_not_call_the_api(self, mock_get):
        mock_get.side_effect = AssertionError("the save must not call openlibrary")
        start = time.monotonic()
        response = self.client.post(
            reverse("add_review", args=[WORK_ID]),
            self.book_form_data(rating="4", comment="nice"),
        )
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual(response.status_code, 302)

        review = Review.objects.get(user=self.user)
        self.assertEqual(review.rating, 4)
        self.assertEqual(review.book.authors, "J.R.R. Tolkien")

    @patch("bookhub.views.requests.get")
    def test_save_on_a_saved_book_does_not_call_the_api(self, mock_get):
        book = Book.objects.create(
            open_library_id=f"/works/{WORK_ID}",
            title="The Hobbit",
            authors="",
        )
        mock_get.side_effect = AssertionError("the save must not call openlibrary")
        self.client.post(
            reverse("update_reading_list", args=[WORK_ID]),
            {"status": "READING"},
        )
        self.assertTrue(ReadingListItem.objects.filter(user=self.user, book=book).exists())

    @patch("bookhub.views.requests.get")
    def test_save_without_book_data_asks_the_api_with_a_short_timeout(self, mock_get):
        # an old form or a direct post: openlibrary is asked once, but with
        # our timeout, so it can never hang the request
        mock_get.side_effect = make_fake_get()
        self.client.post(
            reverse("update_reading_list", args=[WORK_ID]),
            {"status": "READING"},
        )
        self.assertTrue(mock_get.called)
        for call in mock_get.call_args_list:
            self.assertTrue(call.kwargs.get("timeout"))
            self.assertLessEqual(call.kwargs["timeout"], 8)


class SlowApiTests(TestCase):
    # a slow or dead openlibrary must make the book page thinner, never hang it

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="zeyad", password="testpass123")
        self.client.login(username="zeyad", password="testpass123")

    @patch("bookhub.views.requests.get")
    def test_book_page_skips_related_books_when_the_api_is_slow(self, mock_get):
        def fake_get(url, params=None, headers=None, timeout=None):
            params = params or {}
            if "search.json" in url and params.get("q", "").startswith("key:"):
                time.sleep(0.05)
                raise requests.ReadTimeout("read timeout")
            if "/works/" in url:
                return FakeResponse(work_data())
            time.sleep(0.05)
            raise requests.ReadTimeout("read timeout")

        mock_get.side_effect = fake_get

        start = time.monotonic()
        response = self.client.get(reverse("book_detail", args=[WORK_ID]))
        elapsed = time.monotonic() - start

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The Hobbit")
        self.assertLess(elapsed, 2)
        self.assertEqual(response.context["similar_books"], [])
        self.assertEqual(response.context["more_by_author"], [])
        self.assertEqual(response.context["rating_average"], None)

        # the failing search call means we never ask for the related books
        queries = [
            (call.kwargs.get("params") or {}).get("q", "")
            for call in mock_get.call_args_list
        ]
        self.assertFalse([q for q in queries if q.startswith("subject:")])

    @patch("bookhub.views.requests.get")
    def test_book_page_is_cached(self, mock_get):
        mock_get.side_effect = make_fake_get()

        self.client.get(reverse("book_detail", args=[WORK_ID]))
        calls_after_first_load = mock_get.call_count
        self.client.get(reverse("book_detail", args=[WORK_ID]))

        self.assertEqual(mock_get.call_count, calls_after_first_load)

    @patch("bookhub.views.requests.get")
    def test_book_page_posts_the_book_data_with_the_forms(self, mock_get):
        mock_get.side_effect = make_fake_get()
        response = self.client.get(reverse("book_detail", args=[WORK_ID]))
        self.assertContains(response, 'name="authors" value="J.R.R. Tolkien"')
        self.assertContains(response, 'name="published_date" value="1937"')
        self.assertContains(response, "A hobbit goes on an adventure.")
