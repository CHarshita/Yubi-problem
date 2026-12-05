import unicodedata


class Detector:
    def __init__(self, model, labels):
        self.model = model
        self.labels = labels

    def scores(self, texts):
        if not texts:
            return []
        normalized = [" ".join(unicodedata.normalize("NFKC", text).casefold().split()) for text in texts]
        return [dict(zip(self.labels, row)) for row in self.model.predict_proba(normalized)]
