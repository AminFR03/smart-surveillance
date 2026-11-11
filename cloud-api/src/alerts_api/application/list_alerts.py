from alerts_api.domain.alert import EVENT_TYPES, SEVERITIES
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
        if query.event_type is not None and query.event_type not in EVENT_TYPES:
            raise InvalidQuery(f"event_type must be one of {sorted(EVENT_TYPES)}")
        if query.severity is not None and query.severity not in SEVERITIES:
            raise InvalidQuery(f"severity must be one of {sorted(SEVERITIES)}")
        if query.min_score is not None and not 0 <= query.min_score <= 100:
            raise InvalidQuery("min_score must be between 0 and 100")
        if (
            query.detected_from is not None
            and query.detected_to is not None
            and query.detected_from > query.detected_to
        ):
            raise InvalidQuery("from must not be after to")
        return self._repository.search(query)
