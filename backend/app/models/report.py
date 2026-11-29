"""Typed form of the Aiken report. Field names are the wire contract; do not rename."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

TestedStatus = Literal["Working", "Failed", "Not Applicable"]


class AikenComponent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    Category: str
    Manufacturer: str = ""
    Model: str = ""
    Serial: str = ""
    Size: str = ""
    Speed: str = ""
    Info1: str = ""
    Info2: str = ""
    Info3: str = ""
    Tested: TestedStatus = "Not Applicable"
    TestComment: str = ""


class AikenReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    UnitID: str = ""
    LotID: str = ""
    ProductType: Literal["LAPTOP"] = "LAPTOP"
    Manufacturer: str = ""
    Model: str = ""
    PartNumber: str = ""
    SerialNumber: str = ""
    Grade: str = ""
    User: str = ""
    Audited: str
    sprgrddata: list[AikenComponent]
