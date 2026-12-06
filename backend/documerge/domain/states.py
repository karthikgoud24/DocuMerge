from enum import StrEnum


class JobState(StrEnum):
    CREATED = "CREATED"
    VALIDATING = "VALIDATING"
    CONVERTING = "CONVERTING"
    MERGING = "MERGING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    DELETED = "DELETED"

_ALLOWED = {
    JobState.CREATED: {JobState.VALIDATING, JobState.FAILED},
    JobState.VALIDATING: {JobState.CONVERTING, JobState.FAILED},
    JobState.CONVERTING: {JobState.MERGING, JobState.FAILED},
    JobState.MERGING: {JobState.COMPLETED, JobState.FAILED},
    JobState.COMPLETED: {JobState.DELETED},
    JobState.FAILED: {JobState.DELETED},
    JobState.DELETED: set(),
}

def transition(current: JobState, target: JobState) -> JobState:
    if target not in _ALLOWED[current]:
        raise ValueError(f"Invalid job transition: {current} -> {target}")
    return target
