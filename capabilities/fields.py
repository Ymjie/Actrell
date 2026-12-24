"""Parameter declarations shared by the installed capabilities."""

from ..kernel.schema import Field

REQUIRED = Field(required=True)
STRINGS = Field(repeat=True)
FILE = {"name": REQUIRED, "path": REQUIRED, "format": REQUIRED}
FLAG = Field("flag", default=False)
BRIEF = Field("flag", default=True)
TARGET = {"assignment": REQUIRED, "session_id": REQUIRED}
VERSIONS = Field(repeat=True, use="provenance")
SELECTION = {"deliver": VERSIONS, "delivery": Field(repeat=True, use="delivery")}
STAGE = {"by": Field(choices=("user", "model")), "require": STRINGS, "stage_require": STRINGS}


def normalize_selection(action, params):
    params["delivery"] = [key.strip() for key in params["delivery"]]
