from enum import Enum


class JobType(str, Enum):
    """LinkedIn f_JT values. Only these single-letter codes are valid."""

    FULL_TIME = "F"
    PART_TIME = "P"
    CONTRACT = "C"
    TEMPORARY = "T"
    VOLUNTEER = "V"
    INTERNSHIP = "I"

class WorkplaceType(int, Enum):
    """LinkedIn f_WT values. Only these integer codes are valid."""
    ON_SITE = 1
    REMOTE = 2
    HYBRID = 3
class ExperienceLevel(int, Enum):
    """LinkedIn f_E values. Only these integer codes are valid."""
    Internship = 1
    Entry_Level = 2
    Associate = 3
    Mid_Senior_Level = 4
    Director = 5

class DatePosted(int, Enum):
    """LinkedIn f_TPR values. Only these integer codes are valid."""
    Past_24_Hours = 1
    Past_Week = 2
    Past_Month = 3
