from django.urls import path

from . import views

app_name = "library"

urlpatterns = [
    path("", views.book_list, name="book_list"),
    path("books/<int:pk>/", views.book_detail, name="book_detail"),
    path("books/<int:pk>/borrow/", views.borrow_book, name="borrow"),
    path("books/<int:pk>/return/", views.return_book, name="return"),
    path("books/<int:pk>/cancel/", views.cancel_request, name="cancel"),
    path("my-books/", views.my_books, name="my_books"),
    path("librarian/", views.librarian_dashboard, name="librarian"),
    path("librarian/reminders/", views.librarian_send_reminders, name="librarian_reminders"),
    path("librarian/<int:pk>/approve/", views.librarian_approve, name="librarian_approve"),
    path("librarian/<int:pk>/reject/", views.librarian_reject, name="librarian_reject"),
    path("librarian/<int:pk>/return/", views.librarian_confirm_return, name="librarian_return"),
]
