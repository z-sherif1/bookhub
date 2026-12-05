from unittest.mock import patch

import requests
from django.contrib.auth.models import User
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


def make_fake_get(search=None, ratings=None, fail=False):
    # builds a fake requests.get that answers by url
    def fake_get(url, params=None, headers=None, timeout=None):
        if fail:
            raise requests.ConnectionError("no internet")
        if "search.json" in url:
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
        self.user = User.objects.create_user(username="zeyad", password="testpass123")

    @patch("bookhub.views.requests.get")
    def test_detail_shows_rating_authors_and_read_link(self, mock_get):
        mock_get.side_effect = make_fake_get(
            search={"numFound": 1, "docs": [search_doc()]},
            ratings={"summary": {"average": 4.296875, "count": 512}},
        )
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
        mock_get.side_effect = make_fake_get()
        book = Book.objects.create(
            open_library_id=f"/works/{WORK_ID}",
            title="The Hobbit",
            authors="",
            cover_image_url="",
        )
        self.client.post(reverse("add_favorite", args=[WORK_ID]))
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
