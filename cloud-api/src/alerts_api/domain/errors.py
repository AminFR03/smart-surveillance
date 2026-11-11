class DomainError(Exception):
    """Base de toutes les erreurs métier."""


class InvalidAlert(DomainError):
    """Une alerte ne respecte pas les règles du domaine."""


class InvalidQuery(DomainError):
    """Des filtres de recherche incohérents (pagination, intervalle de dates…)."""


class AlertNotFound(DomainError):
    def __init__(self, event_id: object) -> None:
        super().__init__(f"alert {event_id} not found")
        self.event_id = event_id


class KeyframeNotFound(DomainError):
    def __init__(self, event_id: object, index: int) -> None:
        super().__init__(f"alert {event_id} has no keyframe {index}")
        self.event_id = event_id
        self.index = index
