from alerts_api.domain.alert import ALLOWED_LABELS
from alerts_api.domain.errors import InvalidQuery
from alerts_api.domain.ports import AlertPage, AlertQuery, AlertRepository

MAX_PAGE_SIZE = 200


class ListAlerts:
    def __init__(self, repository: AlertRepository) -> None:
        self._repository = repository

    def __call__(self, query: AlertQuery) -> AlertPage:
        if not 1 <= query.limit <= MAX_PAGE_SIZE:
            raise InvalidQuery(f"limit must be between 1 and {MAX_PAGE_SIZE}")
        if query.offset < 0:
            raise InvalidQuery("offset must be non-negative")
        if query.label is not None and query.label not in ALLOWED_LABELS:
            raise InvalidQuery(f"label must be one of {sorted(ALLOWED_LABELS)}")
        if (
            query.detected_from is not None
            and query.detected_to is not None
            and query.detected_from > query.detected_to
        ):
            raise InvalidQuery("from must not be after to")
        return self._repository.search(query)
