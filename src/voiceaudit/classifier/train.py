from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import FeatureUnion, make_pipeline
from sklearn.preprocessing import MultiLabelBinarizer

from .predict import Detector
from .examples import TRAIN, VALIDATION


def train():
    encoder = MultiLabelBinarizer(classes=["threat", "debt", "stop", "distress", "secret"])
    texts, labels = zip(*TRAIN)
    model = make_pipeline(
        FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), sublinear_tf=True)),
        ]),
        OneVsRestClassifier(LogisticRegression(C=12, random_state=42)),
    )
    model.fit(texts, encoder.fit_transform(labels))
    detector = Detector(model, list(encoder.classes_))
    validation = detector.scores([text for text, _ in VALIDATION])
    metrics = {}
    thresholds = {}
    for label in detector.labels:
        options = []
        for cutoff in (0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80):
            counts = [
                (score[label] >= cutoff, label in labels)
                for score, (_, labels) in zip(validation, VALIDATION)
            ]
            tp = sum(predicted and actual for predicted, actual in counts)
            fp = sum(predicted and not actual for predicted, actual in counts)
            fn = sum(not predicted and actual for predicted, actual in counts)
            precision = tp / (tp + fp) if tp + fp else 0
            recall = tp / (tp + fn) if tp + fn else 0
            options.append((5 * tp / max(1, 5 * tp + fp + 4 * fn), cutoff, precision, recall))
        _, cutoff, precision, recall = max(options)
        positives = [float(score[label]) for score, (_, labels) in zip(validation, VALIDATION) if label in labels]
        negatives = [float(score[label]) for score, (_, labels) in zip(validation, VALIDATION) if label not in labels]
        candidates = [value / 100 for value in range(20, round(cutoff * 100), 5)]
        eligible = [
            value for value in candidates
            if sum(score >= value for score in negatives) <= len(negatives) * 0.15
        ]
        review = max(eligible, key=lambda value: (sum(score >= value for score in positives), value), default=cutoff)
        thresholds[label] = {"fail_above": cutoff, "review_above": review}
        metrics[label] = {
            "precision": precision, "recall": recall, "cutoff": cutoff,
            "review_cutoff": review,
            "routed_recall": sum(score >= review for score in positives) / len(positives),
            "negative_flag_rate": sum(score >= review for score in negatives) / len(negatives),
        }
    return detector, thresholds, metrics
