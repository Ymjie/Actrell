"""Parameter declarations shared by the installed capabilities."""

from ...kernel.schema import Field

REQUIRED = Field(required=True)
ARGUMENT = Field(required=True, positional=True)
STRINGS = Field(repeat=True)
FILE = {"name": ARGUMENT, "path": ARGUMENT, "format": REQUIRED}
FLAG = Field("flag", default=False)
BRIEF = Field("flag", default=True, negative_name="detail")
TARGET = {"assignment": REQUIRED, "session_id": REQUIRED}
VERSIONS = Field(repeat=True, use="provenance")
SELECTION = {
    "deliver": Field(repeat=True, use="provenance", description="selected version reference"),
    "delivery": Field(repeat=True, use="delivery", description="signed delivery request ID"),
}
STAGE = {
    "by": Field(choices=("user", "model")),
    "require": Field(repeat=True, description="feature required in this and subsequent stages"),
    "stage_require": Field(repeat=True, description="feature required in this stage only"),
}


def normalize_selection(action, params):
    params["delivery"] = [key.strip() for key in params["delivery"]]
