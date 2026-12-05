class UnavailableJudge:
    """Offline default. A reviewer receives unresolved findings."""

    def review(self, rule, transcript):
        return None
