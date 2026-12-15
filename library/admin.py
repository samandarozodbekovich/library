from django.contrib import admin
from django.db.models import Count

from .models import Author, Book, BookCopy, Borrow, Section


@admin.register(Author)
class AuthorAdmin(admin.ModelAdmin):
    search_fields = ("name",)
    list_display = ("name", "book_count")

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_book_count=Count("books"))

    @admin.display(description="Kitoblar", ordering="_book_count")
    def book_count(self, obj):
        return obj._book_count


@admin.register(Section)
class SectionAdmin(admin.ModelAdmin):
    list_display = ("order", "name", "copy_count")
    list_display_links = ("name",)
    ordering = ("order",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_copy_count=Count("copies"))

    @admin.display(description="Nusxalar", ordering="_copy_count")
    def copy_count(self, obj):
        return obj._copy_count


class BookCopyInline(admin.TabularInline):
    model = BookCopy
    extra = 0
    fields = ("row_number", "inventory_number", "section")
    show_change_link = True


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "publication", "year", "language", "total_copies", "available_copies")
    list_filter = ("language", "copies__section", "year")
    search_fields = ("title", "author__name", "search_text", "copies__inventory_number")
    autocomplete_fields = ("author",)
    inlines = (BookCopyInline,)
    list_per_page = 50

    @admin.display(description="Qolgan")
    def available_copies(self, obj):
        return obj.available_copies

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        book = form.instance
        count = book.copies.count()
        if count and count != book.total_copies:
            book.total_copies = count
            book.save(update_fields=["total_copies"])

    def get_search_results(self, request, queryset, search_term):
        # Kirill harflarida katta-kichik harfsiz qidirish uchun search_text dan foydalanamiz
        qs, use_distinct = super().get_search_results(request, queryset, search_term)
        if search_term:
            qs = qs | queryset.filter(search_text__contains=search_term.lower())
            use_distinct = True
        return qs, use_distinct


@admin.register(BookCopy)
class BookCopyAdmin(admin.ModelAdmin):
    list_display = ("inventory_number", "row_number", "book", "section")
    list_filter = ("section",)
    search_fields = ("inventory_number", "book__title")
    autocomplete_fields = ("book",)
    list_select_related = ("book", "book__author", "section")
    list_per_page = 100


@admin.register(Borrow)
class BorrowAdmin(admin.ModelAdmin):
    list_display = ("user", "book", "inventory", "status", "requested_at", "borrowed_at", "due_date", "returned_at", "issued_by", "received_by")
    list_filter = ("status",)
    search_fields = ("user__username", "user__email", "book__title", "copy__inventory_number")
    autocomplete_fields = ("book", "copy")
    raw_id_fields = ("user", "issued_by", "received_by")
    list_select_related = ("user", "book", "issued_by", "received_by", "copy")

    @admin.display(description="Inventar №", ordering="copy__inventory_number")
    def inventory(self, obj):
        return obj.copy.inventory_number if obj.copy else "—"
