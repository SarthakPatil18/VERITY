"""Application errors with stable API codes."""

from __future__ import annotations


class VerityError(Exception):
    """Base error. `message` is safe to return to an API client."""

    code = "error"
    status_code = 400

    def __init__(self, message: str, report: dict | None = None) -> None:
        self.message = message
        self.report = report
        super().__init__(message)


class NotFoundError(VerityError):
    code = "not_found"
    status_code = 404


class ConflictError(VerityError):
    code = "conflict"
    status_code = 409


class DatasetValidationError(VerityError):
    code = "dataset_invalid"
    status_code = 400


class ModelNotReadyError(VerityError):
    code = "model_not_ready"
    status_code = 409


class PredictionInputError(VerityError):
    code = "prediction_input"
    status_code = 422


class InvestigationStateError(VerityError):
    code = "invalid_investigation_state"
    status_code = 500


class AlertValidationError(VerityError):
    code = "invalid_alert"
    status_code = 422


class CalibrationError(VerityError):
    code = "calibration_failed"
    status_code = 400


class RetrievalFailed(VerityError):
    code = "retrieval_failed"
    status_code = 502


class ExplanationError(VerityError):
    code = "explanation_failed"
    status_code = 502


class ExperimentError(VerityError):
    code = "experiment_failed"
    status_code = 500
