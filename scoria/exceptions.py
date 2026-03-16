class ScoriaException(Exception):
    pass


class ScoriaNotConnected(ScoriaException):
    pass


class ScoriaNoNode(ScoriaException):
    pass


class ScoriaEnqueueFailed(ScoriaException):
    pass


class ScoriaConnectionError(ScoriaException):
    pass


class ScoriaTrackLoadError(ScoriaException):
    pass
