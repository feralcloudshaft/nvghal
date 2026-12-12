# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from typing import List, Literal, Optional
from datetime import datetime
from pydantic import BaseModel, Field, field_validator

class OptionLeg(BaseModel):
    strike: float = Field(..., gt=0, description="Option strike price")
    option_type: Literal["CE", "PE"]
    action: Literal["BUY", "SELL"]
    expiry: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    contracts: int = Field(..., gt=0, description="Lot count")
    lot_size: int = Field(..., gt=0, description="Shares per lot")
    premium: float = Field(..., ge=0, description="Entry premium price")
    implied_vol: Optional[float] = Field(None, ge=0)
    delta: Optional[float] = Field(None, ge=-1.0, le=1.0)

    @field_validator("expiry")
    @classmethod
    def validate_expiry(cls, v: str) -> str:
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Expiry must strictly follow YYYY-MM-DD format")
        return v

class StrategyContract(BaseModel):
    task_id: str
    strategy_name: str
    underlying: str
    spot_price: float = Field(..., gt=0)
    legs: List[OptionLeg] = Field(..., min_length=1)
    max_capital_allocated: float = Field(..., gt=0)
    max_risk_tolerance: float = Field(..., gt=0)
    target_profit_target: float = Field(..., gt=0)
    status: Literal["PROPOSED", "VERIFIED", "REJECTED"] = "PROPOSED"
