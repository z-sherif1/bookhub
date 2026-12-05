import requests
from django.shortcuts import render,redirect,get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import Book, Favorite,ReadingListItem,Review


# Api link
API_URL = "https://openlibrary.org/search.json"

HEADERS = { "User-Agent": "BookHub/1.0 (zeyadaboali1138@gmial.com)" }

def books(request):
    query = request.GET.get('q', "").strip()
    if query:
        search_query = query
    else:
        search_query = "the hobbit"

    books = []

    try:
        response = requests.get(
            API_URL,
            params={
                "q" : search_query,
                'limit' : 10,
                'fields' : "key,title,author_name,cover_i,first_publish_year"
            },
            headers=HEADERS,
            timeout=10
        )
        response.raise_for_status()
        data = response.json()
        books = data.get('docs',[])
    except (requests.RequestException, ValueError):
        books =[]

    context = {
        'books':books,
        'query': query,
        'api_error' : not books
    }
    return render(request, 'bookhub/home.html', context)
        


def get_author_names(book_id):
    # book already saved: use the saved name, no API call
    saved = Book.objects.filter(open_library_id=f"/works/{book_id}").first()
    if saved and saved.authors:
        return saved.authors

    # one short call, if it fails the page still loads without names
    try:
        response = requests.get(
            API_URL,
            params={
                "q": f"key:/works/{book_id}",
                "fields": "author_name",
                "limit": 1
            },
            headers=HEADERS,
            timeout=3
        )
        response.raise_for_status()
        docs = response.json().get("docs", [])
        if docs:
            return ", ".join(docs[0].get("author_name", []))[:255]
    except (requests.RequestException, ValueError):
        pass
    return ""


def book_detail(request, book_id):
    url = f"https://openlibrary.org/works/{book_id}.json"

    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=10
        )
        response.raise_for_status()
        book = response.json()
        book["key"] = f"/works/{book_id}"

    except (requests.RequestException, ValueError) as e:
        print("Book detail API error:", e)
        book = None

    author_names = ""
    if book:
        author_names = get_author_names(book_id)

    return render(
        request,
        "bookhub/book_detail.html",
        {"book": book, "author_names": author_names}
    )


@login_required
def add_favorite(request, book_id):
    url = f"https://openlibrary.org/works/{book_id}.json"

    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=10
        )
        response.raise_for_status()
        data = response.json()

    except (requests.RequestException, ValueError) as e:
        print("Add favorite API error:", e)
        return redirect("book_detail", book_id=book_id)

    description = data.get("description", "")
    if isinstance(description, dict):
        description = description.get("value", "")

    cover_image_url = ""
    if data.get("covers"):
        cover_image_url = (
            f"https://covers.openlibrary.org/b/id/"
            f"{data['covers'][0]}-L.jpg"
        )

    book, created = Book.objects.get_or_create(
        open_library_id=f"/works/{book_id}",
        defaults={
            "title": data.get("title", "Unknown title"),
            "authors": request.POST.get("authors", "").strip()[:255],
            "description": description,
            "published_date": data.get("first_publish_date", ""),
            "cover_image_url": cover_image_url,
        }
    )

    if not book.authors and request.POST.get("authors"):
        book.authors = request.POST.get("authors").strip()[:255]
        book.save()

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
        url = f"https://openlibrary.org/works/{book_id}.json"
        
        try:
            response = requests.get(url, headers=HEADERS, timeout=10)
            response.raise_for_status()
            data = response.json()
        except (requests.RequestException, ValueError):
            return redirect("book_detail", book_id=book_id)

        description = data.get("description", "")
        if isinstance(description, dict):
            description = description.get("value", "")

        cover_image_url = ""
        if data.get("covers"):
            cover_image_url = f"https://covers.openlibrary.org/b/id/{data['covers'][0]}-L.jpg"

        book, created = Book.objects.get_or_create(
            open_library_id=f"/works/{book_id}",
            defaults={
                "title": data.get("title", "Unknown title"),
                "authors": request.POST.get("authors", "").strip()[:255],
                "description": description,
                "published_date": data.get("first_publish_date", ""),
                "cover_image_url": cover_image_url,
            }
        )

        if not book.authors and request.POST.get("authors"):
            book.authors = request.POST.get("authors").strip()[:255]
            book.save()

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
        
        url = f"https://openlibrary.org/works/{book_id}.json"
        
        try:
            response = requests.get(url, headers=HEADERS, timeout=10)
            response.raise_for_status()
            data = response.json()
        except (requests.RequestException, ValueError):
            return redirect("book_detail", book_id=book_id)

        description = data.get("description", "")
        if isinstance(description, dict):
            description = description.get("value", "")

        cover_image_url = ""
        if data.get("covers"):
            cover_image_url = f"https://covers.openlibrary.org/b/id/{data['covers'][0]}-L.jpg"

        book, created = Book.objects.get_or_create(
            open_library_id=f"/works/{book_id}",
            defaults={
                "title": data.get("title", "Unknown title"),
                "authors": request.POST.get("authors", "").strip()[:255],
                "description": description,
                "published_date": data.get("first_publish_date", ""),
                "cover_image_url": cover_image_url,
            }
        )
        
        if not book.authors and request.POST.get("authors"):
            book.authors = request.POST.get("authors").strip()[:255]
            book.save()

        Review.objects.update_or_create(
            user=request.user,
            book=book,
            defaults={"rating": rating, "comment": comment}
        )
    return redirect("book_detail", book_id=book_id)


def book_reviews(request, book_id):
    book_key = f"/works/{book_id}"
    book = Book.objects.filter(open_library_id=book_key).first()

    if book:
        reviews = Review.objects.filter(book=book).order_by('-created_at')
    else:
        # book not saved yet, so there are no reviews. title/authors come from the book page link
        book = Book(
            open_library_id=book_key,
            title=request.GET.get("title", "This book"),
            authors=request.GET.get("authors", "")
        )
        reviews = []
    
    context = {
        'book': book,
        'reviews': reviews,
    }
    return render(request, 'bookhub/book_reviews.html', context)
