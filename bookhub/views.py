import requests
from urllib.parse import urlencode

from django.contrib import messages
from django.shortcuts import render,redirect,get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import Book, Favorite,ReadingListItem,Review


# Api link
API_URL = "https://openlibrary.org/search.json"

HEADERS = { "User-Agent": "BookHub/1.0 (zeyadaboali1138@gmial.com)" }

# how many books show on each search page
BOOKS_PER_PAGE = 20

# the sort options the search page offers (openlibrary sort values)
SORT_CHOICES = {
    "": "Relevance",
    "rating": "Top rated",
    "new": "Newest",
    "old": "Oldest",
}


def get_json(url, params=None):
    # one place for calling openlibrary, returns None when the api fails
    try:
        response = requests.get(
            url,
            params=params,
            headers=HEADERS,
            timeout=10
        )
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as e:
        print("Open Library API error:", e)
        return None


def get_author_names(authors_data):
    # the work json only has author keys, so we fetch the names
    names = []
    for item in authors_data[:3]:
        key = item.get("author", {}).get("key")
        if not key:
            continue
        data = get_json(f"https://openlibrary.org{key}.json")
        if data and data.get("name"):
            names.append(data["name"])
    return names


def get_book_info(book_id):
    # loads a work and prepares everything we need from it
    data = get_json(f"https://openlibrary.org/works/{book_id}.json")
    if not data:
        return None

    data["key"] = f"/works/{book_id}"

    description = data.get("description", "")
    if isinstance(description, dict):
        description = description.get("value", "")

    cover_image_url = ""
    if data.get("covers"):
        cover_image_url = (
            f"https://covers.openlibrary.org/b/id/"
            f"{data['covers'][0]}-L.jpg"
        )

    author_names = get_author_names(data.get("authors", []))

    return {
        "data": data,
        "author_names": author_names,
        "description": description,
        "cover_image_url": cover_image_url,
    }


def save_book(book_id, info):
    # get or create the local row, and backfill rows saved before
    # authors/cover were being stored
    book, created = Book.objects.get_or_create(
        open_library_id=f"/works/{book_id}",
        defaults={
            "title": info["data"].get("title", "Unknown title"),
            "authors": ", ".join(info["author_names"]),
            "description": info["description"],
            "published_date": info["data"].get("first_publish_date", ""),
            "cover_image_url": info["cover_image_url"],
        }
    )

    if not created:
        changed = False
        if not book.authors and info["author_names"]:
            book.authors = ", ".join(info["author_names"])
            changed = True
        if not book.cover_image_url and info["cover_image_url"]:
            book.cover_image_url = info["cover_image_url"]
            changed = True
        if changed:
            book.save()

    return book


def books(request):
    query = request.GET.get('q', "").strip()
    if query:
        search_query = query
    else:
        search_query = "the hobbit"

    sort = request.GET.get('sort', "")
    if sort not in SORT_CHOICES:
        sort = ""

    year_from = request.GET.get('year_from', "").strip()
    year_to = request.GET.get('year_to', "").strip()

    # year filter goes inside the q text, openlibrary reads it from there
    if year_from.isdigit() or year_to.isdigit():
        from_part = year_from if year_from.isdigit() else "*"
        to_part = year_to if year_to.isdigit() else "*"
        search_query += f" first_publish_year:[{from_part} TO {to_part}]"

    try:
        page = int(request.GET.get('page', 1))
    except ValueError:
        page = 1
    if page < 1:
        page = 1

    books = []
    num_found = 0
    api_error = False

    params = {
        "q" : search_query,
        'limit' : BOOKS_PER_PAGE,
        'page' : page,
        'fields' : "key,title,author_name,cover_i,first_publish_year,ratings_average,ratings_count,ebook_access"
    }
    if sort:
        params["sort"] = sort

    data = get_json(API_URL, params=params)
    if data is None:
        api_error = True
    else:
        books = data.get('docs', [])
        num_found = data.get('numFound', 0)

    total_pages = (num_found + BOOKS_PER_PAGE - 1) // BOOKS_PER_PAGE

    # if the page is too far, load the last page instead
    if not api_error and total_pages > 0 and page > total_pages:
        page = total_pages
        params["page"] = page
        data = get_json(API_URL, params=params)
        if data is None:
            api_error = True
            books = []
        else:
            books = data.get('docs', [])

    page_start = max(1, page - 2)
    page_end = min(total_pages, page + 2)
    page_numbers = range(page_start, page_end + 1)

    # the filters as a query string for the pagination links
    base_params = {'q': query, 'sort': sort}
    if year_from:
        base_params['year_from'] = year_from
    if year_to:
        base_params['year_to'] = year_to
    base_query = urlencode(base_params)

    context = {
        'books':books,
        'query': query,
        'api_error': api_error,
        'sort': sort,
        'sort_options': list(SORT_CHOICES.items()),
        'year_from': year_from,
        'year_to': year_to,
        'page': page,
        'total_pages': total_pages,
        'page_numbers': page_numbers,
        'num_found': num_found,
        'base_query': base_query,
    }
    return render(request, 'bookhub/home.html', context)


def book_detail(request, book_id):
    info = get_book_info(book_id)

    book = None
    author_names = []
    rating_average = None
    rating_count = 0
    read_online_url = ""
    read_online_label = ""
    similar_books = []
    more_by_author = []
    current_status = ""
    user_review = None

    if info:
        book = info["data"]
        author_names = info["author_names"]

        # community rating from openlibrary readers
        ratings = get_json(f"https://openlibrary.org/works/{book_id}/ratings.json")
        if ratings:
            summary = ratings.get("summary", {})
            if summary.get("average"):
                rating_average = round(summary["average"], 1)
                rating_count = summary.get("count", 0)

        # the read/borrow info only exists on the search api
        search_data = get_json(
            API_URL,
            params={
                "q": f"key:/works/{book_id}",
                "fields": "ebook_access,ia",
                "limit": 1,
            }
        )
        if search_data and search_data.get("docs"):
            doc = search_data["docs"][0]
            ebook_access = doc.get("ebook_access", "")
            ia_ids = [i for i in doc.get("ia", []) if not i.startswith("isbn_")]
            if ebook_access in ("public", "borrowable") and ia_ids:
                read_online_url = f"https://archive.org/details/{ia_ids[0]}"
                if ebook_access == "public":
                    read_online_label = "Read online"
                else:
                    read_online_label = "Borrow online"

        # similar books using the first subject of the work
        subjects = book.get("subjects", [])
        if subjects:
            similar_data = get_json(
                API_URL,
                params={
                    "q": f'subject:"{subjects[0]}"',
                    "fields": "key,title,author_name,cover_i,first_publish_year",
                    "limit": 7,
                }
            )
            if similar_data:
                similar_books = [
                    b for b in similar_data.get("docs", [])
                    if b.get("key") != book["key"]
                ][:6]

        # more books by the same author
        if author_names:
            author_data = get_json(
                API_URL,
                params={
                    "author": author_names[0],
                    "fields": "key,title,author_name,cover_i,first_publish_year",
                    "limit": 7,
                }
            )
            if author_data:
                more_by_author = [
                    b for b in author_data.get("docs", [])
                    if b.get("key") != book["key"]
                ][:6]

    # the user's saved status so the modal shows it
    if request.user.is_authenticated:
        saved_book = Book.objects.filter(open_library_id=f"/works/{book_id}").first()
        if saved_book:
            item = ReadingListItem.objects.filter(
                user=request.user, book=saved_book
            ).first()
            if item:
                current_status = item.status
            user_review = Review.objects.filter(
                user=request.user, book=saved_book
            ).first()

    context = {
        "book": book,
        "author_names": author_names,
        "rating_average": rating_average,
        "rating_count": rating_count,
        "read_online_url": read_online_url,
        "read_online_label": read_online_label,
        "similar_books": similar_books,
        "more_by_author": more_by_author,
        "current_status": current_status,
        "user_review": user_review,
    }
    return render(request, "bookhub/book_detail.html", context)


@login_required
def add_favorite(request, book_id):
    info = get_book_info(book_id)
    if not info:
        return redirect("book_detail", book_id=book_id)

    book = save_book(book_id, info)

    Favorite.objects.get_or_create(
        user=request.user,
        book=book
    )

    return redirect("book_detail", book_id=book_id)

@login_required
def favorites(request):
    favorite_books = Favorite.objects.filter(user=request.user)
    context = {'favorite_books':favorite_books}
    return render(request , 'bookhub/favorites.html', context)

@login_required
def remove_favorite(request, book_id):
    book_key = f"/works/{book_id}"
    book = get_object_or_404(Book, open_library_id=book_key)
    Favorite.objects.filter(user=request.user, book=book).delete()
    return redirect("favorites")


@login_required
def reading_list_view(request):
    user_items = ReadingListItem.objects.filter(user=request.user)
    context = {'reading_items': user_items}
    return render(request, 'bookhub/reading_list.html', context)

@login_required
def update_reading_list(request, book_id):
    if request.method == "POST":
        status = request.POST.get("status")
        valid_statuses = [choice[0] for choice in ReadingListItem.STATUS_CHOICES]
        if status not in valid_statuses:
            status = "WANT_TO_READ"

        info = get_book_info(book_id)
        if not info:
            return redirect("book_detail", book_id=book_id)

        book = save_book(book_id, info)

        ReadingListItem.objects.update_or_create(
            user=request.user,
            book=book,
            defaults={"status": status}
        )
    return redirect("book_detail", book_id=book_id)


@login_required
def add_review(request, book_id):
    if request.method == "POST":
        rating = request.POST.get("rating")
        comment = request.POST.get("comment", "")

        try:
            rating = int(rating)
            if rating < 1 or rating > 5:
                raise ValueError
        except (TypeError, ValueError):
            messages.error(request, "Rating must be a number between 1 and 5.")
            return redirect("book_detail", book_id=book_id)

        info = get_book_info(book_id)
        if not info:
            return redirect("book_detail", book_id=book_id)

        book = save_book(book_id, info)

        Review.objects.update_or_create(
            user=request.user,
            book=book,
            defaults={"rating": rating, "comment": comment}
        )
    return redirect("book_detail", book_id=book_id)


def book_reviews(request, book_id):
    book_key = f"/works/{book_id}"
    book = Book.objects.filter(open_library_id=book_key).first()
    reviews = []
    book_title = ""

    if book:
        book_title = book.title
        reviews = Review.objects.filter(book=book).order_by('-created_at')
    else:
        # the book was never saved locally, still show the page
        data = get_json(f"https://openlibrary.org/works/{book_id}.json")
        if data:
            book_title = data.get("title", "")
        else:
            book_title = "This book"

    context = {
        'book': book,
        'book_id': book_id,
        'book_title': book_title,
        'reviews': reviews,
    }
    return render(request, 'bookhub/book_reviews.html', context)
