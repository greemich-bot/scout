
class ProtocolError(Exception):
    """The server returned an invalid protocol response."""


class ObservationRejectedError(Exception):
    """The server rejected an observation."""

class PayloadError(Exception):
    """A stored observation payload could not be loaded."""