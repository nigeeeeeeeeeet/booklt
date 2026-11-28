from django.contrib.staticfiles.storage import ManifestStaticFilesStorage


class RelaxedManifestStaticFilesStorage(ManifestStaticFilesStorage):
    """Статика з хешем у назві файлу (style.3f9c1a.css): після оновлення браузер одразу бере нову версію,
    тому nginx може віддавати її з довгим кешем (immutable). manifest_strict=False — якщо collectstatic
    ще не запускали (наприклад, у тестах), {% static %} просто повертає звичайне ім'я, а не падає."""
    manifest_strict = False
