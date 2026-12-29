from datetime import date
from decimal import Decimal
from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

CENTS = Decimal("0.01")

Money = Annotated[
    Decimal,
    Field(ge=0, max_digits=14, decimal_places=2),
    AfterValidator(lambda value: value.quantize(CENTS)),
]
PositiveMoney = Annotated[
    Decimal,
    Field(gt=0, max_digits=14, decimal_places=2),
    AfterValidator(lambda value: value.quantize(CENTS)),
]
LongText = Annotated[str, Field(max_length=10000)]
# Sums of days and time zones fail at the ends of Python's calendar, and no real file needs them.
FIRST_DAY, LAST_DAY = date(1900, 1, 1), date(2200, 12, 31)
Day = Annotated[date, Field(ge=FIRST_DAY, le=LAST_DAY)]


class InModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")


class PatchModel(InModel):
    not_null: ClassVar[tuple[str, ...]] = ()

    @model_validator(mode="after")
    def required_fields_not_null(self):
        for field in self.not_null:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class OutModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)
