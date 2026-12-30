
class ProtocolError(Exception):
    """The server returned an invalid protocol response."""


class ObservationRejectedError(Exception):
    """The server rejected an observation."""
